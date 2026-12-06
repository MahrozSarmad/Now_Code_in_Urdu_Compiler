"""Unit and regression tests for Phase 3a: Syntax Analysis (Parser & AST).

Tests:
- AST construction across expressions, declarations, statements, and blocks.
- Operator precedence and associativity verification in AST hierarchy.
- Panic-mode error recovery and multi-error diagnostics.
- Complete parsing of all valid catalog programs.
- Diagnostic verification of all invalid syntax programs.
"""

from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.ast_nodes import (
    ArrayAccess,
    AssignmentStmt,
    BinaryExpr,
    CallExpr,
    CastExpr,
    DoWhileStmt,
    ForStmt,
    FunctionDecl,
    Identifier,
    IfStmt,
    IntLiteral,
    Program,
    SwitchStmt,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from zubaan.parser.errors import SyntaxDiagnostic
from zubaan.parser.recursive_descent import Parser


def parse_source(src: str) -> tuple[Program, list[SyntaxDiagnostic]]:
    lexer = Lexer(src)
    tokens, lex_errors = lexer.tokenize()
    assert not lex_errors, f"Lexical errors in source: {lex_errors}"
    parser = Parser(tokens, source_text=src)
    ast, errors = parser.parse()
    return ast, errors


# ------------------------------------------------------------------------------
# 1. Expression Precedence & Associativity in AST
# ------------------------------------------------------------------------------

def test_ast_multiplication_binds_tighter_than_addition():
    """a + b * c must parse as (+ a (* b c))."""
    src = "zubaan T { kaam shuru() { banao poora x = a + b * c; } }"
    ast, errors = parse_source(src)
    assert not errors
    vdecl = ast.declarations[0].body.statements[0]
    assert isinstance(vdecl, VarDecl)
    expr = vdecl.init
    assert isinstance(expr, BinaryExpr)
    assert expr.op == "+"
    assert isinstance(expr.left, Identifier) and expr.left.name == "a"
    assert isinstance(expr.right, BinaryExpr) and expr.right.op == "*"


def test_ast_subtraction_is_left_associative():
    """a - b - c must parse as (- (- a b) c)."""
    src = "zubaan T { kaam shuru() { banao poora x = a - b - c; } }"
    ast, errors = parse_source(src)
    assert not errors
    vdecl = ast.declarations[0].body.statements[0]
    expr = vdecl.init
    assert isinstance(expr, BinaryExpr)
    assert expr.op == "-"
    assert isinstance(expr.left, BinaryExpr) and expr.left.op == "-"
    assert isinstance(expr.right, Identifier) and expr.right.name == "c"


def test_ast_relational_and_logical_precedence():
    """x > 5 aur y <= 10 must parse as (aur (> x 5) (<= y 10))."""
    src = "zubaan T { kaam shuru() { banao sach cond = x > 5 aur y <= 10; } }"
    ast, errors = parse_source(src)
    assert not errors
    expr = ast.declarations[0].body.statements[0].init
    assert isinstance(expr, BinaryExpr)
    assert expr.op == "aur"
    assert isinstance(expr.left, BinaryExpr) and expr.left.op == ">"
    assert isinstance(expr.right, BinaryExpr) and expr.right.op == "<="


def test_ast_explicit_type_cast():
    """poora(3.14) must parse as CastExpr."""
    src = "zubaan T { kaam shuru() { banao poora x = poora(3.14); } }"
    ast, errors = parse_source(src)
    assert not errors
    expr = ast.declarations[0].body.statements[0].init
    assert isinstance(expr, CastExpr)
    assert expr.target_type == "poora"


# ------------------------------------------------------------------------------
# 2. Control Flow & Constructs
# ------------------------------------------------------------------------------

def test_ast_if_else_if_else():
    src = """
    zubaan T {
        kaam shuru() {
            agar (x > 0) { likho(1); }
            warna agar (x == 0) { likho(0); }
            warna { likho(-1); }
        }
    }
    """
    ast, errors = parse_source(src)
    assert not errors
    if_node = ast.declarations[0].body.statements[0]
    assert isinstance(if_node, IfStmt)
    assert len(if_node.else_ifs) == 1
    assert if_node.else_block is not None


def test_ast_switch_case():
    src = """
    zubaan T {
        kaam shuru() {
            chuno (x) {
                surat 1: likho(1); roko;
                baaqi: likho(0);
            }
        }
    }
    """
    ast, errors = parse_source(src)
    assert not errors
    switch_node = ast.declarations[0].body.statements[0]
    assert isinstance(switch_node, SwitchStmt)
    assert len(switch_node.cases) == 1
    assert switch_node.default_block is not None


def test_ast_loops():
    src = """
    zubaan T {
        kaam shuru() {
            dohrao (banao poora i = 0; i < 10; i = i + 1) { likho(i); }
            jabtak (i > 0) { i = i - 1; }
            karo { i = i + 1; } jabtak (i < 5);
        }
    }
    """
    ast, errors = parse_source(src)
    assert not errors
    stmts = ast.declarations[0].body.statements
    assert isinstance(stmts[0], ForStmt)
    assert isinstance(stmts[1], WhileStmt)
    assert isinstance(stmts[2], DoWhileStmt)


# ------------------------------------------------------------------------------
# 3. Catalog Tests: Valid Programs
# ------------------------------------------------------------------------------

def test_all_five_valid_catalog_programs_parse_cleanly():
    valid_dir = Path(__file__).parent / "valid"
    files = sorted(valid_dir.glob("*.zbn"))
    assert len(files) >= 5
    for f in files:
        src = f.read_text(encoding="utf-8")
        ast, errors = parse_source(src)
        assert not errors, f"Syntax errors in {f.name}: {errors}"
        assert isinstance(ast, Program)
        assert len(ast.declarations) > 0


# ------------------------------------------------------------------------------
# 4. Catalog Tests: Invalid Syntax Programs & Multi-Error Recovery
# ------------------------------------------------------------------------------

def test_all_five_invalid_syntax_programs_caught():
    invalid_dir = Path(__file__).parent / "invalid"
    syn_files = sorted(invalid_dir.glob("syntax_*.zbn"))
    assert len(syn_files) >= 5, f"Expected >= 5 syntax error files, found {len(syn_files)}"
    for f in syn_files:
        src = f.read_text(encoding="utf-8")
        lexer = Lexer(src)
        tokens, _ = lexer.tokenize()
        parser = Parser(tokens, source_text=src)
        ast, errors = parser.parse()
        assert len(errors) > 0, f"Expected syntax errors in {f.name}, but parser passed!"
        for err in errors:
            assert isinstance(err, SyntaxDiagnostic)
            assert err.category == "Syntax"
            assert err.line > 0
            assert err.column > 0


def test_multi_error_recovery_in_single_file():
    """Parser must report multiple syntax errors across different statements."""
    bad_code = """
    zubaan MultiErrors {
        kaam shuru() {
            banao poora a = ;
            banao poora b = 10;
            banao poora c = * 5;
            likho(b);
        }
    }
    """
    ast, errors = parse_source(bad_code)
    # Parser should catch error in 'a = ;' and recover to catch error in 'c = * 5;'
    assert len(errors) >= 2
    assert any("line 4" in str(e).lower() or e.line == 4 for e in errors)
    assert any("line 6" in str(e).lower() or e.line == 6 for e in errors)
