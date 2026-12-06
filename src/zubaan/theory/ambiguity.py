"""Grammar transformations, ambiguity demonstrations, and parser comparisons.

Compiler Construction Concepts:
1. Left-Recursion Elimination:
   Transforms A -> A α | β into A -> β A', A' -> α A' | ε to prevent infinite recursion
   in top-down LL(1) / predictive recursive-descent parsers.
2. Left-Factoring:
   Transforms A -> α β1 | α β2 | γ into A -> α A' | γ, A' -> β1 | β2 to delay decisions
   until sufficient lookahead is available.
3. Comparative Automaton Power:
   Demonstrates a grammar where LR(0) fails but SLR(1) succeeds, and one where
   SLR(1) fails but LALR(1)/CLR(1) succeed.
4. State-Count Analysis:
   Empirically demonstrates |LR(0)| = |SLR(1)| = |LALR(1)| < |CLR(1)|.
"""

from __future__ import annotations
from typing import Dict, List, Set, Tuple

from zubaan.theory.clr import CLRParser
from zubaan.theory.grammar import EPSILON, Grammar, parse_bnf_text
from zubaan.theory.lalr import LALRParser
from zubaan.theory.lr0 import LR0Parser
from zubaan.theory.slr import SLRParser


def eliminate_direct_left_recursion(grammar: Grammar) -> Grammar:
    """Eliminate direct left recursion: A -> A α1 | ... | A αm | β1 | ... | βn.

    Rewrites to:
      A  -> β1 A' | ... | βn A'
      A' -> α1 A' | ... | αm A' | ε
    """
    new_g = Grammar(start_symbol=grammar.start_symbol)
    new_g.terminals = set(grammar.terminals)

    for head in sorted(grammar.non_terminals):
        bodies = grammar.rules_by_head.get(head, [])
        alpha_list: List[Tuple[str, ...]] = []
        beta_list: List[Tuple[str, ...]] = []

        for body in bodies:
            if body and body[0] == head:
                alpha_list.append(body[1:])
            else:
                beta_list.append(body)

        if not alpha_list:
            # No left recursion for this non-terminal
            for b in bodies:
                new_g.add_production(head, b)
        else:
            prime_head = f"{head}'"
            new_g.non_terminals.add(prime_head)

            # If no beta, use epsilon
            effective_betas = beta_list if beta_list else [(EPSILON,)]

            # A -> β A'
            for beta in effective_betas:
                if beta == (EPSILON,):
                    new_g.add_production(head, (prime_head,))
                else:
                    new_g.add_production(head, beta + (prime_head,))

            # A' -> α A' | ε
            for alpha in alpha_list:
                new_g.add_production(prime_head, alpha + (prime_head,))
            new_g.add_production(prime_head, (EPSILON,))

    return new_g


def left_factor(grammar: Grammar) -> Grammar:
    """Perform pairwise left-factoring: A -> α β1 | α β2 | γ => A -> α A' | γ, A' -> β1 | β2."""
    new_g = Grammar(start_symbol=grammar.start_symbol)
    new_g.terminals = set(grammar.terminals)

    for head in sorted(grammar.non_terminals):
        bodies = grammar.rules_by_head.get(head, [])
        if len(bodies) <= 1:
            for b in bodies:
                new_g.add_production(head, b)
            continue

        # Find longest common prefix among bodies
        grouped: Dict[str, List[Tuple[str, ...]]] = {}
        for b in bodies:
            lead = b[0] if b and b != (EPSILON,) else ""
            if lead not in grouped:
                grouped[lead] = []
            grouped[lead].append(b)

        for lead, g_bodies in grouped.items():
            if lead and len(g_bodies) > 1:
                prime_head = f"{head}'"
                new_g.non_terminals.add(prime_head)
                new_g.add_production(head, (lead, prime_head))
                for gb in g_bodies:
                    rem = gb[1:] if len(gb) > 1 else (EPSILON,)
                    new_g.add_production(prime_head, rem)
            else:
                for gb in g_bodies:
                    new_g.add_production(head, gb)

    return new_g


# ------------------------------------------------------------------------------
# Classic Benchmark Grammars for Theory Viva
# ------------------------------------------------------------------------------

# 1. Grammar where LR(0) has Reduce/Reduce conflict, but SLR(1) resolves it completely
# On 'c', LR(0) cannot decide whether to reduce A->c or B->c on all terminals.
# But FOLLOW(A) = {a} and FOLLOW(B) = {b} are disjoint, so SLR(1) resolves it.
GRAMMAR_LR0_CONFLICT_SLR_SOLVES = """
<S> ::= <A> "a"
      | <B> "b"
<A> ::= "c"
<B> ::= "c"
"""

# 2. Classic Dragon Book Example 4.48 where SLR has a Shift/Reduce conflict, but LALR and CLR resolve it
# S -> L = R | R
# L -> * R | id
# R -> L
# In State 2, SLR has a shift/reduce conflict on '=' because '=' is in FOLLOW(R).
# In CLR and LALR, lookahead for R -> L is strictly {$}, so shift on '=' is unambiguous!
GRAMMAR_SLR_CONFLICT_LALR_SOLVES = """
<S> ::= <L> "=" <R>
      | <R>
<L> ::= "*" <R>
      | "id"
<R> ::= <L>
"""

# 3. Standard expression grammar with left recursion
GRAMMAR_EXPRESSION_LEFT_RECURSIVE = """
<E> ::= <E> "+" <T>
      | <T>
<T> ::= <T> "*" <F>
      | <F>
<F> ::= "(" <E> ")"
      | "id"
"""

# 4. Small statement grammar with common prefix (needs left-factoring)
GRAMMAR_STATEMENT_COMMON_PREFIX = """
<S> ::= "agar" "(" <E> ")" <S> "warna" <S>
      | "agar" "(" <E> ")" <S>
      | "likho" "id"
<E> ::= "id"
"""


def compare_parser_state_counts(grammar: Grammar) -> Tuple[int, int, int, int]:
    """Return state counts for (LR0, SLR, LALR, CLR) on the given grammar."""
    lr0 = LR0Parser(grammar)
    slr = SLRParser(grammar)
    clr = CLRParser(grammar)
    lalr = LALRParser(grammar)
    return len(lr0.states), len(slr.states), len(lalr.states), len(clr.states)


def format_state_count_comparison(grammars: List[Tuple[str, Grammar]]) -> str:
    """Format comparative table of state counts across LR(0), SLR, LALR, CLR."""
    headers = ("Grammar", "LR(0) States", "SLR(1) States", "LALR(1) States", "CLR(1) States")
    rows: List[Tuple[str, str, str, str, str]] = []

    for name, g in grammars:
        n_lr0, n_slr, n_lalr, n_clr = compare_parser_state_counts(g)
        rows.append((name, str(n_lr0), str(n_slr), str(n_lalr), str(n_clr)))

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
