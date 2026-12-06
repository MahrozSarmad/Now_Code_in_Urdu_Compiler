"""Canonical LR (CLR(1)) Table Construction.

Compiler Construction Concept:
Canonical LR (CLR(1)) tracks exact 1-token lookaheads inside items: [A -> α • β, a].
By carrying context-specific lookaheads through GOTO and Closure, CLR(1) resolves
subtle conflicts that SLR(1) cannot (such as S -> L = R | R), though it creates
more states due to state splitting on distinct lookaheads.
"""

from __future__ import annotations
from typing import Dict, FrozenSet, List, Set, Tuple

from zubaan.theory.first_follow import END_MARKER, FirstFollow
from zubaan.theory.grammar import Grammar
from zubaan.theory.lr0 import LRConflict
from zubaan.theory.lr_items import (
    LR1Item,
    get_augmented_grammar,
    lr1_closure,
    lr1_goto,
)


class CLRParser:
    """Builds Canonical LR(1) parsing table."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.aug_grammar, self.aug_prod = get_augmented_grammar(grammar)
        self.ff = FirstFollow(self.aug_grammar)

        self.states: List[FrozenSet[LR1Item]] = []
        self.transitions: Dict[Tuple[int, str], int] = {}
        self.action_table: Dict[Tuple[int, str], List[str]] = {}
        self.goto_table: Dict[Tuple[int, str], int] = {}
        self.conflicts: List[LRConflict] = []

        self._build_automaton()
        self._build_table()

    def _build_automaton(self) -> None:
        start_item = LR1Item(head=self.aug_prod.head, body=self.aug_prod.body, dot=0, lookahead=END_MARKER)
        i0 = lr1_closure({start_item}, self.aug_grammar, self.ff)

        self.states.append(i0)
        state_map: Dict[FrozenSet[LR1Item], int] = {i0: 0}

        all_symbols = sorted(self.grammar.terminals | self.grammar.non_terminals)

        i = 0
        while i < len(self.states):
            curr_state = self.states[i]
            for X in all_symbols:
                target = lr1_goto(curr_state, X, self.aug_grammar, self.ff)
                if target:
                    if target not in state_map:
                        idx = len(self.states)
                        state_map[target] = idx
                        self.states.append(target)
                    self.transitions[(i, X)] = state_map[target]
            i += 1

    def _build_table(self) -> None:
        for i, state in enumerate(self.states):
            # 1. Shifts
            for a in self.grammar.terminals:
                if (i, a) in self.transitions:
                    j = self.transitions[(i, a)]
                    self._add_action(i, a, f"s{j}")

            # 2. Reductions using exact item lookahead
            for item in state:
                if item.is_reduction:
                    if item.head == self.aug_prod.head and item.lookahead == END_MARKER:
                        self._add_action(i, END_MARKER, "acc")
                    else:
                        prod_idx = self._find_prod_index(item.head, item.body)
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

    def _find_prod_index(self, head: str, body: Tuple[str, ...]) -> int:
        for idx, p in enumerate(self.grammar.productions):
            if p.head == head and p.body == body:
                return idx
        return 0

    def is_clr1(self) -> bool:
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
