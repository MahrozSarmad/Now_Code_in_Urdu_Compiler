"""Unit and verification tests for Phase 3b: Parsing Theory Engine.

Tests:
- FIRST and FOLLOW set mathematical correctness.
- LL(1) conflict detection and automatic left-recursion elimination.
- Table-driven LL(1) stack parse execution and trace.
- LR(0) automaton construction and conflict detection.
- SLR(1) resolution of LR(0) conflicts.
- LALR(1) and CLR(1) resolution of SLR(1) conflicts.
- State-count relationship: |LR(0)| = |SLR(1)| = |LALR(1)| <= |CLR(1)|.
- Operator-precedence relation matrix and parsing trace.
"""

import pytest

from zubaan.theory.ambiguity import (
    GRAMMAR_EXPRESSION_LEFT_RECURSIVE,
    GRAMMAR_LR0_CONFLICT_SLR_SOLVES,
    GRAMMAR_SLR_CONFLICT_LALR_SOLVES,
    GRAMMAR_STATEMENT_COMMON_PREFIX,
    compare_parser_state_counts,
    eliminate_direct_left_recursion,
    left_factor,
)
from zubaan.theory.clr import CLRParser
from zubaan.theory.first_follow import END_MARKER, FirstFollow
from zubaan.theory.grammar import EPSILON, parse_bnf_text
from zubaan.theory.lalr import LALRParser
from zubaan.theory.ll1 import LL1Parser
from zubaan.theory.lr0 import LR0Parser
from zubaan.theory.operator_precedence import OperatorPrecedenceParser
from zubaan.theory.shift_reduce import ShiftReduceParser
from zubaan.theory.slr import SLRParser


# ------------------------------------------------------------------------------
# 1. FIRST and FOLLOW Sets
# ------------------------------------------------------------------------------

def test_first_and_follow_expression_grammar():
    grammar = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)
    ff = FirstFollow(grammar)

    # In E -> E + T | T, T -> T * F | F, F -> ( E ) | id
    assert ff.first["<F>"] == {'"("', '"id"'}
    assert ff.first["<T>"] == {'"("', '"id"'}
    assert ff.first["<E>"] == {'"("', '"id"'}

    assert END_MARKER in ff.follow["<E>"]
    assert '"+"' in ff.follow["<E>"]
    assert '")"' in ff.follow["<E>"]


def test_first_and_follow_with_epsilon():
    bnf = """
    <S> ::= <A> "b"
    <A> ::= "a"
          | /* empty */
    """
    g = parse_bnf_text(bnf)
    ff = FirstFollow(g)
    assert EPSILON in ff.first["<A>"]
    assert '"a"' in ff.first["<A>"]
    assert '"b"' in ff.first["<S>"]
    assert '"b"' in ff.follow["<A>"]


# ------------------------------------------------------------------------------
# 2. Left-Recursion & Left-Factoring Transformations
# ------------------------------------------------------------------------------

def test_left_recursion_elimination():
    g = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)
    elim_g = eliminate_direct_left_recursion(g)

    # After elimination, original non-terminals should have no direct left recursion
    for prod in elim_g.productions:
        if prod.body:
            assert prod.head != prod.body[0], f"Direct left-recursion remains in: {prod}"

    # LL(1) on rewritten grammar should have 0 conflicts
    ll1 = LL1Parser(elim_g)
    assert ll1.is_ll1(), f"Rewritten grammar should be LL(1), but had conflicts: {ll1.conflicts}"


def test_left_factoring_statement_grammar():
    g = parse_bnf_text(GRAMMAR_STATEMENT_COMMON_PREFIX)
    factored_g = left_factor(g)
    # Check that common prefix has been factored
    s_bodies = factored_g.rules_by_head.get("<S>", [])
    agar_bodies = [b for b in s_bodies if b and b[0] == '"agar"']
    assert len(agar_bodies) == 1, "Left-factoring should combine identical 'agar' prefixes"


# ------------------------------------------------------------------------------
# 3. LL(1) Table & Parse Trace
# ------------------------------------------------------------------------------

def test_ll1_table_driven_parse_success():
    g = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)
    elim_g = eliminate_direct_left_recursion(g)
    ll1 = LL1Parser(elim_g)

    tokens = ['"id"', '"+"', '"id"', '"*"', '"id"']
    ok, trace = ll1.parse(tokens)
    assert ok is True
    assert len(trace) > 10
    assert trace[-1][3] == "Accept"


def test_ll1_table_driven_parse_error():
    g = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)
    elim_g = eliminate_direct_left_recursion(g)
    ll1 = LL1Parser(elim_g)

    # Invalid input: two pluses in a row
    tokens = ['"id"', '"+"', '"+"']
    ok, trace = ll1.parse(tokens)
    assert ok is False


# ------------------------------------------------------------------------------
# 4. LR(0) Conflicts vs SLR(1) Resolution
# ------------------------------------------------------------------------------

def test_lr0_conflict_resolved_by_slr1():
    """Verify that GRAMMAR_LR0_CONFLICT_SLR_SOLVES has an LR(0) conflict, but SLR(1) resolves it."""
    g = parse_bnf_text(GRAMMAR_LR0_CONFLICT_SLR_SOLVES)

    lr0 = LR0Parser(g)
    assert not lr0.is_lr0(), "Grammar must fail LR(0) due to Reduce/Reduce conflict"
    assert any(c.conflict_type == "Reduce/Reduce" for c in lr0.conflicts)

    slr = SLRParser(g)
    assert slr.is_slr1(), f"SLR(1) must resolve the conflict, but had: {slr.conflicts}"


# ------------------------------------------------------------------------------
# 5. SLR(1) Conflicts vs LALR(1) & CLR(1) Resolution
# ------------------------------------------------------------------------------

def test_slr_conflict_resolved_by_lalr_and_clr():
    """Verify classic Dragon Book Example 4.48 where SLR has S/R conflict on '=', but LALR and CLR pass."""
    g = parse_bnf_text(GRAMMAR_SLR_CONFLICT_LALR_SOLVES)

    slr = SLRParser(g)
    assert not slr.is_slr1(), "Grammar must fail SLR(1) due to S/R conflict on '='"
    assert any(c.conflict_type == "Shift/Reduce" and c.symbol == '"="' for c in slr.conflicts)

    clr = CLRParser(g)
    assert clr.is_clr1(), f"CLR(1) must have 0 conflicts, got: {clr.conflicts}"

    lalr = LALRParser(g)
    assert lalr.is_lalr1(), f"LALR(1) must have 0 conflicts, got: {lalr.conflicts}"


# ------------------------------------------------------------------------------
# 6. Comparative State Counts
# ------------------------------------------------------------------------------

def test_state_count_relationships():
    """Empirically test |LR0| == |SLR1| == |LALR1| <= |CLR1| across benchmark grammars."""
    benchmarks = [
        parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE),
        parse_bnf_text(GRAMMAR_LR0_CONFLICT_SLR_SOLVES),
        parse_bnf_text(GRAMMAR_SLR_CONFLICT_LALR_SOLVES),
    ]

    for g in benchmarks:
        n_lr0, n_slr, n_lalr, n_clr = compare_parser_state_counts(g)
        assert n_lr0 == n_slr == n_lalr, f"State count mismatch: LR0={n_lr0}, SLR={n_slr}, LALR={n_lalr}"
        assert n_clr >= n_lalr, f"CLR states ({n_clr}) must be >= LALR states ({n_lalr})"


# ------------------------------------------------------------------------------
# 7. Operator-Precedence Parsing
# ------------------------------------------------------------------------------

def test_operator_precedence_parsing_trace():
    op = OperatorPrecedenceParser()
    tokens = ["id", "+", "id", "*", "id"]
    ok, trace = op.parse(tokens)
    assert ok is True
    assert len(trace) >= 10
    assert trace[-1][3] == "Accept"


def test_operator_precedence_detects_error():
    op = OperatorPrecedenceParser()
    # Consecutive operands without operator: id id has no precedence relation
    tokens = ["id", "id"]
    ok, trace = op.parse(tokens)
    assert ok is False
    assert any("Error" in t[3] for t in trace)


# ------------------------------------------------------------------------------
# 8. Shift-Reduce Parser Trace Execution
# ------------------------------------------------------------------------------

def test_shift_reduce_parser_on_slr():
    g = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)
    slr = SLRParser(g)
    sr = ShiftReduceParser(g, slr.action_table, slr.goto_table)

    tokens = ['"id"', '"+"', '"id"', '"*"', '"id"']
    ok, trace = sr.parse(tokens)
    assert ok is True
    assert len(trace) == 14
    assert trace[-1][3] == "Accept"
