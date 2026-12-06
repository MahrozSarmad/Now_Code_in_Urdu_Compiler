"""Comprehensive tests for Phase 2: Lexical Analysis.

Covers:
- Token recognition for all keywords, literals, operators, and delimiters.
- Table-driven DFA simulation and Mermaid rendering.
- Two-buffer streaming with small buffer boundaries.
- Precise line and column coordinate tracking.
- All lexical error categories with diagnostic pointers.
- Tokenization of all 5 valid catalog programs and 6 invalid lexical programs.
"""

from pathlib import Path
import pytest

from zubaan.lexer.dfa import (
    build_char_dfa,
    build_comment_dfa,
    build_identifier_dfa,
    build_number_dfa,
    build_operator_dfa,
    build_string_dfa,
)
from zubaan.lexer.errors import (
    IdentifierTooLongError,
    IllegalCharacterError,
    LexicalError,
    MalformedNumberError,
    UnterminatedBlockCommentError,
    UnterminatedCharError,
    UnterminatedStringError,
)
from zubaan.lexer.lexer import (
    DEFAULT_BUFFER_SIZE,
    Lexer,
    TwoBufferStream,
    format_tokens_table,
)
from zubaan.lexer.tokens import KEYWORDS, Token, TokenType


# ------------------------------------------------------------------------------
# 1. Keywords & Reserved Words
# ------------------------------------------------------------------------------

def test_all_reserved_keywords_recognized():
    """Verify that every Roman-Urdu keyword is tokenized to its keyword TokenType, never IDENTIFIER."""
    for kw, expected_type in KEYWORDS.items():
        lexer = Lexer(kw)
        tokens, errors = lexer.tokenize()
        assert not errors, f"Unexpected error on keyword '{kw}': {errors}"
        assert len(tokens) == 2  # keyword + EOF
        assert tokens[0].type == expected_type
        assert tokens[0].lexeme == kw
        assert tokens[0].type != TokenType.IDENTIFIER


def test_identifiers_vs_keywords():
    """Identifiers starting with or containing keyword substrings are handled correctly."""
    source = "banao_poora agar_karo agar123 _agar"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    # All 4 are identifiers, not keywords
    expected = ["banao_poora", "agar_karo", "agar123", "_agar"]
    for i, name in enumerate(expected):
        assert tokens[i].type == TokenType.IDENTIFIER
        assert tokens[i].lexeme == name


# ------------------------------------------------------------------------------
# 2. Literals: Integers, Floats, Strings, Chars, Booleans
# ------------------------------------------------------------------------------

def test_integer_and_float_literals():
    source = "0 42 1000 3.14159 0.05 100.0"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors

    assert tokens[0].type == TokenType.INT_LITERAL and tokens[0].literal == 0
    assert tokens[1].type == TokenType.INT_LITERAL and tokens[1].literal == 42
    assert tokens[2].type == TokenType.INT_LITERAL and tokens[2].literal == 1000
    assert tokens[3].type == TokenType.FLOAT_LITERAL and tokens[3].literal == pytest.approx(3.14159)
    assert tokens[4].type == TokenType.FLOAT_LITERAL and tokens[4].literal == pytest.approx(0.05)
    assert tokens[5].type == TokenType.FLOAT_LITERAL and tokens[5].literal == pytest.approx(100.0)


def test_string_literals_with_escapes():
    source = r'"hello world" "hello\nworld\t!" "with \"quotes\""'
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    assert tokens[0].type == TokenType.STRING_LITERAL and tokens[0].literal == "hello world"
    assert tokens[1].type == TokenType.STRING_LITERAL and tokens[1].literal == "hello\nworld\t!"
    assert tokens[2].type == TokenType.STRING_LITERAL and tokens[2].literal == 'with "quotes"'


def test_char_literals_with_escapes():
    source = r"'a' 'Z' '\n' '\t' '\'' '\\'"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    expected_chars = ["a", "Z", "\n", "\t", "'", "\\"]
    for i, ch in enumerate(expected_chars):
        assert tokens[i].type == TokenType.CHAR_LITERAL
        assert tokens[i].literal == ch


def test_boolean_literals():
    source = "sahi ghalat"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    assert tokens[0].type == TokenType.SAHI and tokens[0].literal is True
    assert tokens[1].type == TokenType.GHALAT and tokens[1].literal is False


# ------------------------------------------------------------------------------
# 3. Operators & Delimiters
# ------------------------------------------------------------------------------

def test_operators_maximal_munch():
    """Verify maximal munch on compound operators vs single-char operators."""
    source = "+ += - -= -> * *= / /= = == != < <= > >= %"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors

    expected_types = [
        TokenType.PLUS, TokenType.PLUS_ASSIGN,
        TokenType.MINUS, TokenType.MINUS_ASSIGN, TokenType.ARROW,
        TokenType.STAR, TokenType.STAR_ASSIGN,
        TokenType.SLASH, TokenType.SLASH_ASSIGN,
        TokenType.ASSIGN, TokenType.EQ_EQ,
        TokenType.NOT_EQ,
        TokenType.LESS, TokenType.LESS_EQ,
        TokenType.GREATER, TokenType.GREATER_EQ,
        TokenType.PERCENT,
        TokenType.EOF,
    ]
    actual_types = [t.type for t in tokens]
    assert actual_types == expected_types


def test_delimiters():
    source = "( ) { } [ ] ; : ,"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    expected = [
        TokenType.LPAREN, TokenType.RPAREN,
        TokenType.LBRACE, TokenType.RBRACE,
        TokenType.LBRACKET, TokenType.RBRACKET,
        TokenType.SEMICOLON, TokenType.COLON, TokenType.COMMA,
        TokenType.EOF,
    ]
    assert [t.type for t in tokens] == expected


# ------------------------------------------------------------------------------
# 4. Comments & Whitespace
# ------------------------------------------------------------------------------

def test_comments_ignored():
    source = """
    # Line comment here
    banao poora x = 10; # trailing comment
    #* Block comment
       spanning multiple lines *#
    banao poora y = 20;
    """
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors
    # Should only contain banao poora x = 10 ; banao poora y = 20 ; EOF
    lexemes = [t.lexeme for t in tokens if t.type != TokenType.EOF]
    assert lexemes == ["banao", "poora", "x", "=", "10", ";", "banao", "poora", "y", "=", "20", ";"]


# ------------------------------------------------------------------------------
# 5. Two-Buffer Streaming Scheme
# ------------------------------------------------------------------------------

def test_two_buffer_stream_boundary_crossing():
    """Test buffer refills with tiny buffer sizes (8 chars) across boundaries."""
    source = "banao poora counter = 12345;"
    # Buffer size 8 forces multiple boundary crossings and buffer swaps
    lexer = Lexer(source, buffer_size=8)
    tokens, errors = lexer.tokenize()
    assert not errors
    lexemes = [t.lexeme for t in tokens if t.type != TokenType.EOF]
    assert lexemes == ["banao", "poora", "counter", "=", "12345", ";"]


# ------------------------------------------------------------------------------
# 6. Source Coordinates Tracking
# ------------------------------------------------------------------------------

def test_line_column_tracking():
    source = "first\nsecond third\n    fourth"
    lexer = Lexer(source)
    tokens, errors = lexer.tokenize()
    assert not errors

    assert tokens[0].lexeme == "first"
    assert tokens[0].line == 1 and tokens[0].column == 1

    assert tokens[1].lexeme == "second"
    assert tokens[1].line == 2 and tokens[1].column == 1

    assert tokens[2].lexeme == "third"
    assert tokens[2].line == 2 and tokens[2].column == 8

    assert tokens[3].lexeme == "fourth"
    assert tokens[3].line == 3 and tokens[3].column == 5


# ------------------------------------------------------------------------------
# 7. Table-Driven DFAs & Mermaid Rendering
# ------------------------------------------------------------------------------

def test_dfas_and_mermaid_generation():
    dfas = [
        build_identifier_dfa(),
        build_number_dfa(),
        build_string_dfa(),
        build_char_dfa(),
        build_operator_dfa(),
        build_comment_dfa(),
    ]
    for dfa in dfas:
        assert len(dffa_states := dfa.accepting_states) > 0
        assert len(dfa.transitions) > 0
        mermaid = dfa.to_mermaid()
        assert "stateDiagram-v2" in mermaid
        assert f"DFA - {dfa.name}" in mermaid


# ------------------------------------------------------------------------------
# 8. Lexical Errors & Panic-Mode Diagnostics
# ------------------------------------------------------------------------------

def test_error_illegal_character():
    lexer = Lexer("banao poora $val = 10; @tax = 5;")
    tokens, errors = lexer.tokenize()
    assert len(errors) == 2
    assert isinstance(errors[0], IllegalCharacterError)
    assert errors[0].lexeme == "$"
    assert errors[0].line == 1 and errors[0].column == 13
    assert isinstance(errors[1], IllegalCharacterError)
    assert errors[1].lexeme == "@"


def test_error_unterminated_string():
    lexer = Lexer('banao lafz s = "unclosed string\n;')
    tokens, errors = lexer.tokenize()
    assert len(errors) == 1
    assert isinstance(errors[0], UnterminatedStringError)
    assert errors[0].line == 1 and errors[0].column == 16


def test_error_unterminated_char():
    lexer = Lexer("banao harf c = 'z;\n")
    tokens, errors = lexer.tokenize()
    assert len(errors) == 1
    assert isinstance(errors[0], UnterminatedCharError)


def test_error_unterminated_block_comment():
    lexer = Lexer("#* unclosed block comment at EOF")
    tokens, errors = lexer.tokenize()
    assert len(errors) == 1
    assert isinstance(errors[0], UnterminatedBlockCommentError)


def test_error_malformed_number():
    lexer = Lexer("12.34.56 99.")
    tokens, errors = lexer.tokenize()
    assert len(errors) == 2
    assert isinstance(errors[0], MalformedNumberError)
    assert isinstance(errors[1], MalformedNumberError)


def test_error_identifier_too_long():
    long_id = "x" * 150
    lexer = Lexer(f"banao poora {long_id} = 5;", max_id_length=128)
    tokens, errors = lexer.tokenize()
    assert len(errors) == 1
    assert isinstance(errors[0], IdentifierTooLongError)


# ------------------------------------------------------------------------------
# 9. Catalog Tests: All 5 Valid Programs Lex Cleanly
# ------------------------------------------------------------------------------

def test_five_valid_catalog_programs_lex():
    valid_dir = Path(__file__).parent / "valid"
    files = sorted(valid_dir.glob("*.zbn"))
    assert len(files) >= 5
    for file_path in files:
        src = file_path.read_text(encoding="utf-8")
        lexer = Lexer(src)
        tokens, errors = lexer.tokenize()
        assert not errors, f"Failed on {file_path.name}: {errors}"
        assert len(tokens) > 5
        assert tokens[-1].type == TokenType.EOF


# ------------------------------------------------------------------------------
# 10. Catalog Tests: All 6 Invalid Lexical Programs Caught
# ------------------------------------------------------------------------------

def test_six_invalid_lexical_catalog_programs_caught():
    invalid_dir = Path(__file__).parent / "invalid"
    lex_files = sorted(invalid_dir.glob("lexical_*.zbn"))
    assert len(lex_files) >= 5, f"Found only {len(lex_files)} lexical invalid files"
    for file_path in lex_files:
        src = file_path.read_text(encoding="utf-8")
        lexer = Lexer(src)
        tokens, errors = lexer.tokenize()
        assert len(errors) > 0, f"Expected lexical errors in {file_path.name}, but passed!"
        for err in errors:
            assert isinstance(err, LexicalError)
            assert err.line > 0
            assert err.column > 0
            assert err.category == "Lexical"


# ------------------------------------------------------------------------------
# 11. Table Formatting Verification
# ------------------------------------------------------------------------------

def test_tokens_table_formatting():
    lexer = Lexer("kaam shuru() { wapis 0; }")
    tokens, _ = lexer.tokenize()
    table_str = format_tokens_table(tokens)
    assert "Token Type" in table_str
    assert "KAAM" in table_str
    assert "INT_LITERAL" in table_str
