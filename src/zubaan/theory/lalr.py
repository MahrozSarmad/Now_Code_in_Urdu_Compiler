"""Look-Ahead LR (LALR(1)) Table Construction.

Compiler Construction Concept:
LALR(1) merges states in the Canonical LR(1) automaton that have identical "cores"
(the same LR(0) items, ignoring lookahead terminals).
This reduces the state space from the large CLR(1) size back down to the compact
LR(0)/SLR(1) state count, while retaining the lookahead precision needed to parse
almost all practical programming language grammars without LR(0) or SLR conflicts.
"""

from __future__ import annotations
from typing import Dict, FrozenSet, List, Set, Tuple

from zubaan.theory.first_follow import END_MARKER
from zubaan.theory.grammar import Grammar
from zubaan.theory.clr import CLRParser
from zubaan.theory.lr0 import LRConflict
from zubaan.theory.lr_items import LR0Item, LR1Item


class LALRParser:
    """Builds LALR(1) parsing table by core-merging CLR(1) states."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.clr = CLRParser(grammar)

        self.states: List[FrozenSet[LR1Item]] = []
        self.transitions: Dict[Tuple[int, str], int] = {}
        self.action_table: Dict[Tuple[int, str], List[str]] = {}
        self.goto_table: Dict[Tuple[int, str], int] = {}
        self.conflicts: List[LRConflict] = []

        self._merge_states()
        self._build_table()

    def _merge_states(self) -> None:
        # Group CLR states by core
        core_groups: Dict[FrozenSet[LR0Item], List[int]] = {}
        for clr_idx, state in enumerate(self.clr.states):
            core = frozenset(item.core for item in state)
            if core not in core_groups:
                core_groups[core] = []
            core_groups[core].append(clr_idx)

        # Create merged LALR states
        clr_to_lalr: Dict[int, int] = {}
        for core, clr_indices in core_groups.items():
            lalr_idx = len(self.states)
            for clr_idx in clr_indices:
                clr_to_lalr[clr_idx] = lalr_idx

            # Merge items: combine lookaheads for identical cores
            merged_items: Dict[LR0Item, Set[str]] = {}
            for clr_idx in clr_indices:
                for item in self.clr.states[clr_idx]:
                    if item.core not in merged_items:
                        merged_items[item.core] = set()
                    merged_items[item.core].add(item.lookahead)

            lalr_state = frozenset(
                LR1Item(head=core_item.head, body=core_item.body, dot=core_item.dot, lookahead=la)
                for core_item, las in merged_items.items()
                for la in las
            )
            self.states.append(lalr_state)

        # Remap transitions
        for (clr_u, sym), clr_v in self.clr.transitions.items():
            lalr_u = clr_to_lalr[clr_u]
            lalr_v = clr_to_lalr[clr_v]
            self.transitions[(lalr_u, sym)] = lalr_v

    def _build_table(self) -> None:
        for i, state in enumerate(self.states):
            # 1. Shifts
            for a in self.grammar.terminals:
                if (i, a) in self.transitions:
                    j = self.transitions[(i, a)]
                    self._add_action(i, a, f"s{j}")

            # 2. Reductions using merged item lookaheads
            for item in state:
                if item.is_reduction:
                    if item.head == self.clr.aug_prod.head and item.lookahead == END_MARKER:
                        self._add_action(i, END_MARKER, "acc")
                    else:
                        prod_idx = self.clr._find_prod_index(item.head, item.body)
                        self._add_action(i, item.lookahead, f"r{prod_idx}")

            # 3. GOTO table
            for A in self.grammar.non_terminals:
                if (i, A) in self.transitions:
                    self.goto_table[(i, A)] = self.transitions[(i, A)]

        # Conflict check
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

    def is_lalr1(self) -> bool:
        return len(self.conflicts) == 0

    def format_table(self) -> str:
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
