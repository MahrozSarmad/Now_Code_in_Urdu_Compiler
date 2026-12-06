"""Tests for Phase 1: Specification and Grammar.

Validates the formal BNF grammar specification against compiler construction
theory requirements: completeness, absence of undefined non-terminals,
proper start symbol definition, expression stratification, and error handling.
"""

from pathlib import Path
import pytest
from zubaan.theory.grammar import Grammar, parse_bnf_file, parse_bnf_text


ZUBAAN_LEXICAL_TERMINALS = {
    "<identifier>",
    "<int_literal>",
    "<float_literal>",
    "<char_literal>",
    "<string_literal>",
}

EXPECTED_KEYWORDS = [
    "zubaan", "banao", "kaam", "wapis", "khali",
    "poora", "asharia", "harf", "lafz", "sach",
    "sahi", "ghalat",
    "agar", "warna", "chuno", "surat", "baaqi", "roko",
    "dohrao", "jabtak", "karo",
    "likho", "pucho",
    "aur", "ya", "ulta",
]


@pytest.fixture
def bnf_path() -> Path:
    p = Path(__file__).parent.parent / "grammar.bnf"
    assert p.exists(), f"grammar.bnf not found at {p}"
    return p


@pytest.fixture
def grammar(bnf_path: Path) -> Grammar:
    return parse_bnf_file(bnf_path)


def test_grammar_start_symbol(grammar: Grammar):
    """Start symbol must be <program>."""
    assert grammar.start_symbol == "<program>"
    assert "<program>" in grammar.non_terminals


def test_grammar_validation_no_undefined_symbols(grammar: Grammar):
    """Every symbol in any production must be defined or a known terminal."""
    errors = grammar.validate(ZUBAAN_LEXICAL_TERMINALS)
    assert not errors, f"Grammar validation failed with errors:\n" + "\n".join(errors)


def test_grammar_contains_all_keywords(grammar: Grammar):
    """Every Roman-Urdu keyword specified for Zubaan must appear as a terminal."""
    grammar_terminals = grammar.terminals
    for kw in EXPECTED_KEYWORDS:
        quoted = f'"{kw}"'
        assert quoted in grammar_terminals, f"Keyword {quoted} missing from grammar terminals."


def test_expression_stratification_order(grammar: Grammar):
    """Expressions must be stratified into distinct precedence levels to eliminate ambiguity."""
    expected_ladder = [
        "<expr>",
        "<logical_or_expr>",
        "<logical_and_expr>",
        "<equality_expr>",
        "<relational_expr>",
        "<additive_expr>",
        "<multiplicative_expr>",
        "<unary_expr>",
        "<postfix_expr>",
        "<primary_expr>",
    ]
    for non_terminal in expected_ladder:
        assert non_terminal in grammar.non_terminals, f"Missing stratified precedence level: {non_terminal}"


def test_mandatory_braces_enforced(grammar: Grammar):
    """If-statements and loop statements must require <block>, preventing dangling-else."""
    # Check <if_stmt> productions
    if_prods = grammar.rules_by_head.get("<if_stmt>", [])
    assert len(if_prods) > 0
    for prod in if_prods:
        assert "<block>" in prod, "if_stmt must directly mandate <block>"

    # Check loop statements
    for loop_head in ["<for_stmt>", "<while_stmt>", "<do_while_stmt>"]:
        prods = grammar.rules_by_head.get(loop_head, [])
        assert len(prods) > 0
        for prod in prods:
            assert "<block>" in prod, f"{loop_head} must mandate <block>"


# ------------------------------------------------------------------------------
# Test suite for grammar validation error detection
# ------------------------------------------------------------------------------

def test_validator_detects_undefined_symbol():
    """Grammar with undefined non-terminal must be reported."""
    bad_bnf = """
    <start> ::= "foo" <undefined_symbol>
    """
    g = parse_bnf_text(bad_bnf)
    errors = g.validate()
    assert len(errors) == 1
    assert "undefined_symbol" in errors[0]


def test_validator_detects_missing_start_symbol():
    """Grammar where start symbol is not in non_terminals must be detected."""
    g = Grammar(start_symbol="<ghost>")
    errors = g.validate()
    assert any("ghost" in e for e in errors)


def test_parser_empty_bnf_raises():
    """Empty BNF text must raise ValueError."""
    with pytest.raises(ValueError, match="No BNF productions"):
        parse_bnf_text("# only comments here\n")


def test_validator_detects_multiple_undefined_symbols():
    """Multiple undefined symbols must all be gathered in diagnostics."""
    bad_bnf = """
    <start> ::= <foo> "+" <bar>
    <foo> ::= "x"
    """
    g = parse_bnf_text(bad_bnf)
    errors = g.validate()
    assert len(errors) == 1
    assert "bar" in errors[0]


def test_validator_accepts_clean_subgrammar():
    """A clean miniature expression grammar must validate with zero errors."""
    mini_bnf = """
    <expr> ::= <term> "+" <expr>
             | <term>
    <term> ::= "id"
    """
    g = parse_bnf_text(mini_bnf)
    errors = g.validate()
    assert not errors


# ------------------------------------------------------------------------------
# Test suite for Valid & Invalid Programs Catalog
# ------------------------------------------------------------------------------

def test_five_valid_programs_exist():
    """Ensure at least 5 valid programs are present in tests/valid."""
    valid_dir = Path(__file__).parent / "valid"
    valid_files = list(valid_dir.glob("*.zbn"))
    assert len(valid_files) >= 5, f"Expected >= 5 valid test files, found {len(valid_files)}"
    for f in valid_files:
        assert f.stat().st_size > 0


def test_five_invalid_programs_exist():
    """Ensure at least 5 invalid programs are present in tests/invalid."""
    invalid_dir = Path(__file__).parent / "invalid"
    invalid_files = list(invalid_dir.glob("*.zbn"))
    assert len(invalid_files) >= 5, f"Expected >= 5 invalid test files, found {len(invalid_files)}"
    for f in invalid_files:
        assert f.stat().st_size > 0
