"""Operator-Precedence Parsing and Precedence Relation Matrix.

Compiler Construction Concept:
An operator-precedence parser is a simple bottom-up shift-reduce parser for
operator grammars (grammars with no ε-productions and no two consecutive non-terminals).
It is guided by three disjoint precedence relations:
  a ⋖ b : a yields precedence to b (shift)
  a ≐ b : a and b have equal precedence
  a ⋗ b : a takes precedence over b (reduce)
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple


REL_LESS = "⋖"
REL_EQUAL = "≐"
REL_GREATER = "⋗"


class OperatorPrecedenceParser:
    """Builds operator precedence table and executes shift-reduce parsing traces."""

    def __init__(self):
        self.terminals = ["+", "-", "*", "/", "id", "(", ")", "$"]
        self.table: Dict[Tuple[str, str], str] = {}
        self._build_standard_arithmetic_table()

    def _build_standard_arithmetic_table(self) -> None:
        """Precedence matrix for standard arithmetic expressions (+, -, *, /, id, (, ), $)."""
        # (row, col): row is top of stack, col is lookahead
        precedence_rules = {
            # + and -
            ("+", "+"): REL_GREATER, ("+", "-"): REL_GREATER,
            ("+", "*"): REL_LESS,    ("+", "/"): REL_LESS,
            ("+", "id"): REL_LESS,   ("+", "("): REL_LESS,
            ("+", ")"): REL_GREATER, ("+", "$"): REL_GREATER,

            ("-", "+"): REL_GREATER, ("-", "-"): REL_GREATER,
            ("-", "*"): REL_LESS,    ("-", "/"): REL_LESS,
            ("-", "id"): REL_LESS,   ("-", "("): REL_LESS,
            ("-", ")"): REL_GREATER, ("-", "$"): REL_GREATER,

            # * and /
            ("*", "+"): REL_GREATER, ("*", "-"): REL_GREATER,
            ("*", "*"): REL_GREATER, ("*", "/"): REL_GREATER,
            ("*", "id"): REL_LESS,   ("*", "("): REL_LESS,
            ("*", ")"): REL_GREATER, ("*", "$"): REL_GREATER,

            ("/", "+"): REL_GREATER, ("/", "-"): REL_GREATER,
            ("/", "*"): REL_GREATER, ("/", "/"): REL_GREATER,
            ("/", "id"): REL_LESS,   ("/", "("): REL_LESS,
            ("/", ")"): REL_GREATER, ("/", "$"): REL_GREATER,

            # id
            ("id", "+"): REL_GREATER, ("id", "-"): REL_GREATER,
            ("id", "*"): REL_GREATER, ("id", "/"): REL_GREATER,
            ("id", ")"): REL_GREATER, ("id", "$"): REL_GREATER,

            # (
            ("(", "+"): REL_LESS,    ("(", "-"): REL_LESS,
            ("(", "*"): REL_LESS,    ("(", "/"): REL_LESS,
            ("(", "id"): REL_LESS,   ("(", "("): REL_LESS,
            ("(", ")"): REL_EQUAL,

            # )
            (")", "+"): REL_GREATER, (")", "-"): REL_GREATER,
            (")", "*"): REL_GREATER, (")", "/"): REL_GREATER,
            (")", ")"): REL_GREATER, (")", "$"): REL_GREATER,

            # $
            ("$", "+"): REL_LESS,    ("$", "-"): REL_LESS,
            ("$", "*"): REL_LESS,    ("$", "/"): REL_LESS,
            ("$", "id"): REL_LESS,   ("$", "("): REL_LESS,
        }
        self.table = precedence_rules

    def get_relation(self, a: str, b: str) -> Optional[str]:
        return self.table.get((a, b))

    def format_table(self) -> str:
        headers = ["Op"] + self.terminals
        rows: List[List[str]] = []

        for a in self.terminals:
            row = [a]
            for b in self.terminals:
                rel = self.table.get((a, b), " ")
                row.append(rel)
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
        """Execute step-by-step operator precedence parsing trace."""
        tokens = list(input_tokens)
        if not tokens or tokens[-1] != "$":
            tokens.append("$")

        stack: List[str] = ["$"]
        ip = 0
        step = 1
        trace: List[Tuple[int, str, str, str]] = []

        while True:
            # Find the top terminal on stack
            top_term = None
            for sym in reversed(stack):
                if sym in self.terminals:
                    top_term = sym
                    break

            if top_term is None:
                trace.append((step, " ".join(stack), " ".join(tokens[ip:]), "Error: No terminal on stack"))
                return False, trace

            lookahead = tokens[ip]

            if top_term == "$" and lookahead == "$":
                trace.append((step, " ".join(stack), " ".join(tokens[ip:]), "Accept"))
                return True, trace

            rel = self.get_relation(top_term, lookahead)
            stack_str = " ".join(stack)
            input_str = " ".join(tokens[ip:])

            if rel in (REL_LESS, REL_EQUAL):
                # Shift
                action_str = f"Shift '{lookahead}' (due to {top_term} {rel} {lookahead})"
                trace.append((step, stack_str, input_str, action_str))
                stack.append(lookahead)
                ip += 1
                step += 1
            elif rel == REL_GREATER:
                # Reduce handle
                # Pop back to the terminal that has ⋖ with preceding terminal
                action_str = f"Reduce handle (due to {top_term} {rel} {lookahead})"
                trace.append((step, stack_str, input_str, action_str))

                # Simple handle reduction for demo
                popped = []
                while len(stack) > 1:
                    sym = stack.pop()
                    popped.append(sym)
                    if sym in self.terminals and sym != "E":
                        break
                stack.append("E")  # Placeholder non-terminal
                step += 1
            else:
                trace.append((step, stack_str, input_str, f"Error: No relation between '{top_term}' and '{lookahead}'"))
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
