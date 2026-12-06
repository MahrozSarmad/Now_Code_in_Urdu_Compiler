"""Computation of FIRST and FOLLOW sets for Context-Free Grammars.

Compiler Construction Concept:
- FIRST(α) is the set of terminals that can appear as the first symbol of a string
  derived from α. If α can derive ε, then ε ∈ FIRST(α).
- FOLLOW(A) is the set of terminals (and $) that can appear immediately to the right
  of non-terminal A in any sentential form derived from the start symbol.
These sets form the foundation for LL(1) and LR/SLR/LALR parser construction.
"""

from __future__ import annotations
from typing import Dict, List, Set, Tuple
from zubaan.theory.grammar import EPSILON, Grammar


END_MARKER = "$"


class FirstFollow:
    """Computes and formats FIRST and FOLLOW sets using fixed-point iteration."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.first: Dict[str, Set[str]] = {}
        self.follow: Dict[str, Set[str]] = {}
        self._compute_first()
        self._compute_follow()

    # --------------------------------------------------------------------------
    # FIRST Set Computation
    # --------------------------------------------------------------------------

    def _compute_first(self) -> None:
        # Initialize FIRST sets
        for term in self.grammar.terminals:
            self.first[term] = {term}
        self.first[EPSILON] = {EPSILON}

        for nt in self.grammar.non_terminals:
            self.first[nt] = set()

        # Fixed-point iteration
        changed = True
        while changed:
            changed = False
            for prod in self.grammar.productions:
                head = prod.head
                body = prod.body

                if not body or body == (EPSILON,):
                    if EPSILON not in self.first[head]:
                        self.first[head].add(EPSILON)
                        changed = True
                    continue

                # For body X1 X2 ... Xk
                all_derive_epsilon = True
                for sym in body:
                    # In case symbol is unknown, treat as terminal
                    sym_first = self.first.get(sym, {sym})
                    # Add all non-epsilon symbols from FIRST(sym) to FIRST(head)
                    non_eps = sym_first - {EPSILON}
                    if not non_eps.issubset(self.first[head]):
                        self.first[head].update(non_eps)
                        changed = True

                    if EPSILON not in sym_first:
                        all_derive_epsilon = False
                        break

                if all_derive_epsilon:
                    if EPSILON not in self.first[head]:
                        self.first[head].add(EPSILON)
                        changed = True

    def first_of_sequence(self, symbols: Tuple[str, ...]) -> Set[str]:
        """Compute FIRST of a sequence of grammar symbols α = X1 X2 ... Xk."""
        if not symbols:
            return {EPSILON}

        result: Set[str] = set()
        all_derive_epsilon = True

        for sym in symbols:
            sym_first = self.first.get(sym, {sym})
            result.update(sym_first - {EPSILON})
            if EPSILON not in sym_first:
                all_derive_epsilon = False
                break

        if all_derive_epsilon:
            result.add(EPSILON)

        return result

    # --------------------------------------------------------------------------
    # FOLLOW Set Computation
    # --------------------------------------------------------------------------

    def _compute_follow(self) -> None:
        for nt in self.grammar.non_terminals:
            self.follow[nt] = set()

        # Rule 1: $ is in FOLLOW(start_symbol)
        self.follow[self.grammar.start_symbol].add(END_MARKER)

        # Fixed-point iteration
        changed = True
        while changed:
            changed = False
            for prod in self.grammar.productions:
                head = prod.head
                body = prod.body
                n = len(body)

                for i, B in enumerate(body):
                    if B not in self.grammar.non_terminals:
                        continue

                    # Rule 2: If A -> α B β, everything in FIRST(β) (except ε) is in FOLLOW(B)
                    beta = body[i + 1 :]
                    first_beta = self.first_of_sequence(beta)

                    non_eps = first_beta - {EPSILON}
                    if not non_eps.issubset(self.follow[B]):
                        self.follow[B].update(non_eps)
                        changed = True

                    # Rule 3: If A -> α B or A -> α B β where FIRST(β) contains ε,
                    # everything in FOLLOW(A) is in FOLLOW(B)
                    if EPSILON in first_beta or not beta:
                        if not self.follow[head].issubset(self.follow[B]):
                            self.follow[B].update(self.follow[head])
                            changed = True

    def format_table(self) -> str:
        """Format FIRST and FOLLOW sets as a readable aligned ASCII table."""
        headers = ("Non-Terminal", "FIRST Set", "FOLLOW Set")
        rows: List[Tuple[str, str, str]] = []

        for nt in sorted(self.grammar.non_terminals):
            first_set_str = "{" + ", ".join(sorted(self.first[nt])) + "}"
            follow_set_str = "{" + ", ".join(sorted(self.follow[nt])) + "}"
            rows.append((nt, first_set_str, follow_set_str))

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                col_w[i] = max(col_w[i], len(cell))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        header_line = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        res = [sep, header_line, sep]
        for r in rows:
            res.append("| " + " | ".join(c.ljust(col_w[i]) for i, c in enumerate(r)) + " |")
        res.append(sep)
        return "\n".join(res)
