"""LR(0) Automaton and Parsing Table Construction.

Compiler Construction Concept:
The LR(0) parsing table is constructed from the canonical collection of LR(0) items.
Reductions are placed in ALL terminal columns upon reaching [A -> α •].
If any state has both a shift and a reduce action, a Shift/Reduce (S/R) conflict exists.
If any state has multiple reductions, a Reduce/Reduce (R/R) conflict exists.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from zubaan.theory.first_follow import END_MARKER
from zubaan.theory.grammar import Grammar, Production
from zubaan.theory.lr_items import (
    LR0Item,
    get_augmented_grammar,
    lr0_closure,
    lr0_goto,
)


@dataclass
class LRConflict:
    state: int
    symbol: str
    conflict_type: str  # "Shift/Reduce" or "Reduce/Reduce"
    actions: List[str]

    def __str__(self) -> str:
        acts = " vs ".join(self.actions)
        return f"{self.conflict_type} conflict in State {self.state} on '{self.symbol}': {acts}"


class LR0Parser:
    """Builds canonical LR(0) item sets, automaton, and parsing table."""

    def __init__(self, grammar: Grammar):
        self.grammar = grammar
        self.aug_grammar, self.aug_prod = get_augmented_grammar(grammar)

        self.states: List[FrozenSet[LR0Item]] = []
        self.transitions: Dict[Tuple[int, str], int] = {}
        self.action_table: Dict[Tuple[int, str], List[str]] = {}
        self.goto_table: Dict[Tuple[int, str], int] = {}
        self.conflicts: List[LRConflict] = []

        self._build_automaton()
        self._build_table()

    def _build_automaton(self) -> None:
        start_item = LR0Item(head=self.aug_prod.head, body=self.aug_prod.body, dot=0)
        i0 = lr0_closure({start_item}, self.aug_grammar)

        self.states.append(i0)
        state_map: Dict[FrozenSet[LR0Item], int] = {i0: 0}

        all_symbols = sorted(self.grammar.terminals | self.grammar.non_terminals)

        i = 0
        while i < len(self.states):
            curr_state = self.states[i]
            for X in all_symbols:
                target = lr0_goto(curr_state, X, self.aug_grammar)
                if target:
                    if target not in state_map:
                        idx = len(self.states)
                        state_map[target] = idx
                        self.states.append(target)
                    target_idx = state_map[target]
                    self.transitions[(i, X)] = target_idx
            i += 1

    def _build_table(self) -> None:
        all_terms = sorted(self.grammar.terminals | {END_MARKER})

        for i, state in enumerate(self.states):
            # 1. Shifts and Delimiters
            for a in self.grammar.terminals:
                if (i, a) in self.transitions:
                    j = self.transitions[(i, a)]
                    self._add_action(i, a, f"s{j}")

            # 2. Reductions (on ALL terminals in LR(0))
            for item in state:
                if item.is_reduction:
                    if item.head == self.aug_prod.head:
                        # Accept
                        self._add_action(i, END_MARKER, "acc")
                    else:
                        prod_idx = self._find_prod_index(item.head, item.body)
                        for a in all_terms:
                            self._add_action(i, a, f"r{prod_idx}")

            # 3. GOTO table for non-terminals
            for A in self.grammar.non_terminals:
                if (i, A) in self.transitions:
                    self.goto_table[(i, A)] = self.transitions[(i, A)]

        # Detect conflicts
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

    def is_lr0(self) -> bool:
        return len(self.conflicts) == 0

    def to_mermaid(self) -> str:
        """Render the LR(0) automaton as a Mermaid state diagram."""
        lines = [
            "---",
            "title: LR(0) Characteristic Automaton",
            "---",
            "stateDiagram-v2",
            "    [*] --> I0",
        ]

        # Draw states with their kernel items
        for i, state in enumerate(self.states):
            items_preview = "\\n".join(str(item) for item in sorted(state, key=lambda x: (x.head, x.dot))[:4])
            lines.append(f'    I{i}: State {i}\\n{items_preview}')

        # Draw transitions
        for (u, sym), v in sorted(self.transitions.items()):
            label = sym.replace('"', '\\"').replace("[", "\\[").replace("]", "\\]")
            lines.append(f"    I{u} --> I{v}: {label}")

        return "\n".join(lines)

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
            res.append("| " + " | ".join(cell.ljust(col_w[c_i]) for c_i, cell in enumerate(row)) + " |")
        res.append(sep)
        return "\n".join(res)
