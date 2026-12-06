"""LR Item definitions and Automaton algorithms for LR(0) and LR(1).

Compiler Construction Concepts:
- An LR(0) item is a production with a dot marker: [A -> α · β].
- An LR(1) item pairs an LR(0) item with a lookahead terminal: [A -> α · β, a].
- Closure(I) expands all items whose dot precedes a non-terminal.
- GOTO(I, X) computes the transition from item set I on grammar symbol X.
- The collection of sets of items forms the states of the LR characteristic finite-state automaton.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from zubaan.theory.first_follow import END_MARKER, FirstFollow
from zubaan.theory.grammar import EPSILON, Grammar, Production


DOT = "•"


@dataclass(frozen=True)
class LR0Item:
    """Represents an LR(0) item: [A -> α • β]."""
    head: str
    body: Tuple[str, ...]
    dot: int

    @property
    def next_symbol(self) -> Optional[str]:
        if self.dot < len(self.body):
            sym = self.body[self.dot]
            return None if sym == EPSILON else sym
        return None

    @property
    def is_reduction(self) -> bool:
        if not self.body or self.body == (EPSILON,):
            return True
        return self.dot >= len(self.body)

    def advance(self) -> LR0Item:
        return LR0Item(head=self.head, body=self.body, dot=self.dot + 1)

    def __repr__(self) -> str:
        body_list = list(self.body) if self.body and self.body != (EPSILON,) else []
        body_with_dot = body_list[: self.dot] + [DOT] + body_list[self.dot :]
        return f"[{self.head} -> {' '.join(body_with_dot)}]"


@dataclass(frozen=True)
class LR1Item:
    """Represents an LR(1) item: [A -> α • β, a]."""
    head: str
    body: Tuple[str, ...]
    dot: int
    lookahead: str

    @property
    def core(self) -> LR0Item:
        return LR0Item(head=self.head, body=self.body, dot=self.dot)

    @property
    def next_symbol(self) -> Optional[str]:
        if self.dot < len(self.body):
            sym = self.body[self.dot]
            return None if sym == EPSILON else sym
        return None

    @property
    def is_reduction(self) -> bool:
        if not self.body or self.body == (EPSILON,):
            return True
        return self.dot >= len(self.body)

    def advance(self) -> LR1Item:
        return LR1Item(head=self.head, body=self.body, dot=self.dot + 1, lookahead=self.lookahead)

    def __repr__(self) -> str:
        body_list = list(self.body) if self.body and self.body != (EPSILON,) else []
        body_with_dot = body_list[: self.dot] + [DOT] + body_list[self.dot :]
        return f"[{self.head} -> {' '.join(body_with_dot)}, {self.lookahead}]"


def get_augmented_grammar(grammar: Grammar) -> Tuple[Grammar, Production]:
    """Return an augmented grammar with start production S' -> S."""
    aug_start = f"{grammar.start_symbol}'"
    aug = Grammar(start_symbol=aug_start)
    aug.non_terminals = set(grammar.non_terminals) | {aug_start}
    aug.terminals = set(grammar.terminals)
    aug_prod = Production(head=aug_start, body=(grammar.start_symbol,))
    aug.productions = [aug_prod] + list(grammar.productions)
    for p in aug.productions:
        if p.head not in aug.rules_by_head:
            aug.rules_by_head[p.head] = []
        aug.rules_by_head[p.head].append(p.body)
    return aug, aug_prod


def lr0_closure(items: Set[LR0Item], grammar: Grammar) -> FrozenSet[LR0Item]:
    """Compute the LR(0) closure of an item set."""
    closure = set(items)
    changed = True

    while changed:
        changed = False
        new_items: Set[LR0Item] = set()
        for item in closure:
            B = item.next_symbol
            if B and B in grammar.non_terminals:
                for prod_body in grammar.rules_by_head.get(B, []):
                    # Handle epsilon production: dot at 0
                    candidate = LR0Item(head=B, body=prod_body, dot=0)
                    if candidate not in closure:
                        new_items.add(candidate)
                        changed = True
        closure.update(new_items)

    return frozenset(closure)


def lr0_goto(items: FrozenSet[LR0Item], symbol: str, grammar: Grammar) -> FrozenSet[LR0Item]:
    """Compute GOTO(items, symbol) for LR(0)."""
    moved: Set[LR0Item] = set()
    for item in items:
        if item.next_symbol == symbol:
            moved.add(item.advance())
    return lr0_closure(moved, grammar)


def lr1_closure(items: Set[LR1Item], grammar: Grammar, ff: FirstFollow) -> FrozenSet[LR1Item]:
    """Compute the LR(1) closure of an item set."""
    closure = set(items)
    changed = True

    while changed:
        changed = False
        new_items: Set[LR1Item] = set()
        for item in closure:
            B = item.next_symbol
            if B and B in grammar.non_terminals:
                # beta = remainder after B
                beta = item.body[item.dot + 1 :]
                # lookaheads = FIRST(beta a)
                lookaheads = ff.first_of_sequence(beta + (item.lookahead,))
                for prod_body in grammar.rules_by_head.get(B, []):
                    for b in lookaheads - {EPSILON}:
                        cand = LR1Item(head=B, body=prod_body, dot=0, lookahead=b)
                        if cand not in closure:
                            new_items.add(cand)
                            changed = True
        closure.update(new_items)

    return frozenset(closure)


def lr1_goto(items: FrozenSet[LR1Item], symbol: str, grammar: Grammar, ff: FirstFollow) -> FrozenSet[LR1Item]:
    """Compute GOTO(items, symbol) for LR(1)."""
    moved: Set[LR1Item] = set()
    for item in items:
        if item.next_symbol == symbol:
            moved.add(item.advance())
    return lr1_closure(moved, grammar, ff)
