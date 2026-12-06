"""Simple LR (SLR(1)) Table Construction.

Compiler Construction Concept:
SLR(1) uses the exact same states and transitions as the LR(0) automaton,
but resolves reductions selectively using FOLLOW sets:
Reductions A -> α are placed in ACTION[i, a] ONLY for a ∈ FOLLOW(A).
This eliminates LR(0) shift/reduce conflicts whenever the shifted symbol
does not appear in FOLLOW(A).
"""

from __future__ import annotations
from typing import Dict, FrozenSet, List, Set, Tuple

from zubaan.theory.first_follow import END_MARKER, FirstFollow
from zubaan.theory.grammar import Grammar
from zubaan.theory.lr0 import LR0Parser, LRConflict
from zubaan.theory.lr_items import LR0Item


class SLRParser:
    """Builds SLR(1) parsing table using LR(0) automaton and FOLLOW sets."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.lr0 = LR0Parser(grammar)
        self.ff = FirstFollow(grammar)

        self.states = self.lr0.states
        self.transitions = self.lr0.transitions
        self.goto_table = self.lr0.goto_table

        self.action_table: Dict[Tuple[int, str], List[str]] = {}
        self.conflicts: List[LRConflict] = []

        self._build_table()

    def _build_table(self) -> None:
        for i, state in enumerate(self.states):
            # 1. Shifts
            for a in self.grammar.terminals:
                if (i, a) in self.transitions:
                    j = self.transitions[(i, a)]
                    self._add_action(i, a, f"s{j}")

            # 2. Reductions ONLY for a in FOLLOW(A)
            for item in state:
                if item.is_reduction:
                    if item.head == self.lr0.aug_prod.head:
                        self._add_action(i, END_MARKER, "acc")
                    else:
                        prod_idx = self.lr0._find_prod_index(item.head, item.body)
                        for a in self.ff.follow[item.head]:
                            self._add_action(i, a, f"r{prod_idx}")

        # Check for conflicts
        for (st, sym), acts in self.action_table.items():
            if len(acts) > 1:
                has_shift = any(a.startswith("s") for a in acts)
                has_reduce = any(a.startswith("r") for a in acts)
                c_type = "Shift/Reduce" if (has_shift and has_reduce) else "Reduce/Reduce"
                self.conflicts.append(LRConflict(state=st, symbol=sym, conflict_type=c_type, actions=acts))

    def _add_action(self, state: int, sym: str, action: str) -> None:
        key = (state, sym)
        if key not in self.action_table:
            self.action_table[key] = []
        if action not in self.action_table[key]:
            self.action_table[key].append(action)

    def is_slr1(self) -> bool:
        return len(self.conflicts) == 0

    def format_table(self) -> str:
        """Render ACTION and GOTO tables as an ASCII matrix."""
        terms = sorted(self.grammar.terminals | {END_MARKER})
        non_terms = sorted(self.grammar.non_terminals)

        headers = ["State"] + [f"A[{t}]" for t in terms] + [f"G[{nt}]" for nt in non_terms]
        rows: List[List[str]] = []

        for i in range(len(self.states)):
            row = [str(i)]
            for t in terms:
                acts = self.action_table.get((i, t), [])
                row.append("/".join(acts) if acts else "-")
            for nt in non_terms:
                gt = self.goto_table.get((i, nt))
                row.append(str(gt) if gt is not None else "-")
            rows.append(row)

        col_w = [len(h) for h in headers]
        for row in rows:
            for c_i, cell in enumerate(row):
                col_w[c_i] = max(col_w[c_i], len(cell))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        header_str = "| " + " | ".join(h.ljust(col_w[c_i]) for c_i, h in enumerate(headers)) + " |"

        res = [sep, header_str, sep]
        for row in rows:
            res.append("| " + " | ".join(cell.ljust(col_w[c_i]) for i, cell in enumerate(row)) + " |")
        res.append(sep)
        return "\n".join(res)
