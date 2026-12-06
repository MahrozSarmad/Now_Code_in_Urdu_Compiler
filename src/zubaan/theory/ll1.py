"""LL(1) Table Construction and Table-Driven Predictive Parser.

Compiler Construction Concept:
An LL(1) parser is a top-down, non-recursive parser driven by a parsing table M[A, a]
and an explicit pushdown stack. It reads tokens from Left to right, constructs a
Leftmost derivation, with 1 token of lookahead.
If any table cell M[A, a] contains multiple productions, the grammar has an LL(1) conflict.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from zubaan.theory.first_follow import END_MARKER, FirstFollow
from zubaan.theory.grammar import EPSILON, Grammar, Production


@dataclass
class LL1Conflict:
    non_terminal: str
    terminal: str
    productions: List[Production]

    def __str__(self) -> str:
        prods_str = " VS ".join(str(p) for p in self.productions)
        return f"LL(1) Conflict at M[{self.non_terminal}, {self.terminal}]: {prods_str}"


class LL1Parser:
    """Constructs LL(1) parsing table and executes stack-driven predictive parses."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.ff = FirstFollow(grammar)
        self.table: Dict[Tuple[str, str], List[Production]] = {}
        self.conflicts: List[LL1Conflict] = []
        self._build_table()

    def _build_table(self) -> None:
        terminals = sorted(self.grammar.terminals | {END_MARKER})

        for prod in self.grammar.productions:
            head = prod.head
            body = prod.body
            first_body = self.ff.first_of_sequence(body)

            # Rule 1: For each terminal a in FIRST(body), add A -> body to M[A, a]
            for a in first_body - {EPSILON}:
                key = (head, a)
                if key not in self.table:
                    self.table[key] = []
                self.table[key].append(prod)

            # Rule 2: If ε is in FIRST(body), for each b in FOLLOW(head), add A -> body to M[A, b]
            if EPSILON in first_body:
                for b in self.ff.follow[head]:
                    key = (head, b)
                    if key not in self.table:
                        self.table[key] = []
                    # Avoid duplicate production in same cell
                    if prod not in self.table[key]:
                        self.table[key].append(prod)

        # Detect conflicts
        for (nt, term), prods in self.table.items():
            if len(prods) > 1:
                self.conflicts.append(LL1Conflict(non_terminal=nt, terminal=term, productions=prods))

    def is_ll1(self) -> bool:
        return len(self.conflicts) == 0

    def format_table(self) -> str:
        """Render LL(1) parsing table as an aligned ASCII matrix."""
        terms = sorted(self.grammar.terminals | {END_MARKER})
        non_terms = sorted(self.grammar.non_terminals)

        headers = ["Non-Terminal"] + [t for t in terms if t != EPSILON]
        rows: List[List[str]] = []

        for nt in non_terms:
            row = [nt]
            for t in terms:
                if t == EPSILON:
                    continue
                prods = self.table.get((nt, t), [])
                if not prods:
                    row.append("-")
                elif len(prods) == 1:
                    row.append(" ".join(prods[0].body) if prods[0].body else EPSILON)
                else:
                    # Conflict!
                    row.append("CONFLICT: " + " / ".join(" ".join(p.body) for p in prods))
            rows.append(row)

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                col_w[i] = max(col_w[i], len(cell))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        header_str = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        res = [sep, header_str, sep]
        for row in rows:
            res.append("| " + " | ".join(cell.ljust(col_w[i]) for i, cell in enumerate(row)) + " |")
        res.append(sep)
        return "\n".join(res)

    def parse(self, input_tokens: List[str]) -> Tuple[bool, List[Tuple[int, str, str, str]]]:
        """Execute step-by-step table-driven LL(1) parse trace.

        Returns (success: bool, trace: List[(step, stack, input, action)]).
        """
        # Append $ if not present
        tokens = list(input_tokens)
        if not tokens or tokens[-1] != END_MARKER:
            tokens.append(END_MARKER)

        stack: List[str] = [END_MARKER, self.grammar.start_symbol]
        ip = 0
        step = 1
        trace: List[Tuple[int, str, str, str]] = []

        while stack:
            top = stack[-1]
            curr_input = tokens[ip]
            stack_str = " ".join(stack)
            input_str = " ".join(tokens[ip:])

            if top == curr_input:
                if top == END_MARKER:
                    trace.append((step, stack_str, input_str, "Accept"))
                    return True, trace
                trace.append((step, stack_str, input_str, f"Match '{top}'"))
                stack.pop()
                ip += 1
                step += 1
            elif top in self.grammar.terminals:
                trace.append((step, stack_str, input_str, f"Error: Terminal mismatch (expected '{top}', got '{curr_input}')"))
                return False, trace
            elif top in self.grammar.non_terminals:
                prods = self.table.get((top, curr_input), [])
                if not prods:
                    trace.append((step, stack_str, input_str, f"Error: No rule M[{top}, {curr_input}]"))
                    return False, trace
                if len(prods) > 1:
                    trace.append((step, stack_str, input_str, f"Error: Conflict M[{top}, {curr_input}]"))
                    return False, trace

                prod = prods[0]
                action_str = f"Output {prod}"
                trace.append((step, stack_str, input_str, action_str))
                stack.pop()
                # Push body in reverse order (except epsilon)
                if prod.body and prod.body != (EPSILON,):
                    for sym in reversed(prod.body):
                        stack.append(sym)
                step += 1
            else:
                trace.append((step, stack_str, input_str, f"Error: Unknown symbol '{top}'"))
                return False, trace

        return False, trace

    def format_trace(self, trace: List[Tuple[int, str, str, str]]) -> str:
        headers = ("Step", "Stack", "Input", "Action")
        rows = [(str(s), st, inp, act) for s, st, inp, act in trace]

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                col_w[i] = max(col_w[i], len(cell))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        header_str = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        res = [sep, header_str, sep]
        for row in rows:
            res.append("| " + " | ".join(cell.ljust(col_w[i]) for i, cell in enumerate(row)) + " |")
        res.append(sep)
        return "\n".join(res)
