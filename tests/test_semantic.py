"""Unit and integration tests for Phase 4: Semantic Analysis & Type Checking.

Tests:
- Scoped symbol table resolution (nesting, shadowing, level tracking).
- Function overloading by parameter types and call resolution.
- Static type checking: implicit widening (poora -> asharia), explicit casts, operator rules.
- Static detection of all required semantic error categories:
  - undeclared identifiers
  - redeclared identifiers in the same scope
  - type mismatches in assignment/initialization
  - bad array index types and static bounds violations
  - break ('roko') outside loop or switch
  - duplicate 'surat' case labels in switch
  - calling non-function identifiers
  - void function returning value / non-void function missing return
- Expression DAG construction with Common Subexpression Elimination (CSE).
- S-attributed bottom-up expression evaluation and L-attributed type propagation.
- Complete semantic validation of all valid and invalid catalog programs.
"""

from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.ast_nodes import BinaryExpr, Identifier, Program
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.dag import ExpressionDAG
from zubaan.semantic.sdd import LAttributedTypePropagator, SAttributedEvaluator
from zubaan.semantic.symbol_table import (
    Symbol,
    SymbolKind,
    SymbolTable,
    TYPE_ASHARIA,
    TYPE_POORA,
    TYPE_SACH,
    ZubaanType,
)
from zubaan.semantic.type_checker import SemanticDiagnostic, TypeChecker


def check_source(src: str) -> tuple[SymbolTable, list[SemanticDiagnostic]]:
    lexer = Lexer(src)
    tokens, lex_errs = lexer.tokenize()
    assert not lex_errs, f"Lexical errors: {lex_errs}"
    parser = Parser(tokens, source_text=src)
    ast, syn_errs = parser.parse()
    assert not syn_errs, f"Syntax errors: {syn_errs}"
    assert ast is not None
    checker = TypeChecker(source_text=src)
    sym_tab, sem_errs = checker.check(ast)
    return sym_tab, sem_errs


# ------------------------------------------------------------------------------
# 1. Scoped Symbol Table & Scoping
# ------------------------------------------------------------------------------

def test_symbol_table_scopes_and_shadowing():
    st = SymbolTable()
    # Global
    s1 = Symbol("x", TYPE_POORA, SymbolKind.VARIABLE, 0, 1, 1)
    assert st.define(s1) is True

    # Duplicate in same scope rejected
    s1_dup = Symbol("x", TYPE_ASHARIA, SymbolKind.VARIABLE, 0, 2, 1)
    assert st.define(s1_dup) is False

    # Inner scope shadows x
    st.enter_scope("inner")
    s2 = Symbol("x", TYPE_ASHARIA, SymbolKind.VARIABLE, 1, 3, 1)
    assert st.define(s2) is True
    found = st.lookup("x")
    assert isinstance(found, Symbol) and found.symbol_type == TYPE_ASHARIA

    st.exit_scope()
    found_global = st.lookup("x")
    assert isinstance(found_global, Symbol) and found_global.symbol_type == TYPE_POORA


# ------------------------------------------------------------------------------
# 2. Function Overloading Resolution
# ------------------------------------------------------------------------------

def test_function_overloading_resolution():
    st = SymbolTable()
    # f(poora) -> poora
    f_int = Symbol(
        name="hisab",
        symbol_type=TYPE_POORA,
        kind=SymbolKind.FUNCTION,
        scope_level=0,
        line=1,
        column=1,
        param_types=[TYPE_POORA],
        param_names=["x"],
        return_type=TYPE_POORA,
    )
    # f(asharia) -> asharia
    f_flt = Symbol(
        name="hisab",
        symbol_type=TYPE_ASHARIA,
        kind=SymbolKind.FUNCTION,
        scope_level=0,
        line=2,
        column=1,
        param_types=[TYPE_ASHARIA],
        param_names=["x"],
        return_type=TYPE_ASHARIA,
    )
    assert st.define(f_int) is True
    assert st.define(f_flt) is True

    # Exact resolution
    cand_int, _ = st.resolve_function("hisab", [TYPE_POORA])
    assert cand_int == f_int

    cand_flt, _ = st.resolve_function("hisab", [TYPE_ASHARIA])
    assert cand_flt == f_flt


# ------------------------------------------------------------------------------
# 3. Type Checking: Widening, Casting, and Operators
# ------------------------------------------------------------------------------

def test_implicit_widening_allowed():
    """banao asharia f = 10; is valid via implicit widening."""
    src = "zubaan T { kaam shuru() { banao asharia f = 10; } }"
    _, errors = check_source(src)
    assert not errors


def test_explicit_cast_allowed():
    """banao poora i = poora(3.14); is valid."""
    src = "zubaan T { kaam shuru() { banao poora i = poora(3.14); } }"
    _, errors = check_source(src)
    assert not errors


def test_modulus_requires_integers():
    """a % b with float must raise a semantic error."""
    src = "zubaan T { kaam shuru() { banao asharia x = 5.5; banao poora y = x % 2; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("modulus" in str(e).lower() for e in errors)


# ------------------------------------------------------------------------------
# 4. Semantic Error Detection (All Categories)
# ------------------------------------------------------------------------------

def test_semantic_error_undeclared():
    src = "zubaan T { kaam shuru() { x = 10; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("undeclared" in str(e).lower() for e in errors)


def test_semantic_error_redeclared_same_scope():
    src = "zubaan T { kaam shuru() { banao poora x = 5; banao poora x = 10; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("redeclared" in str(e).lower() for e in errors)


def test_semantic_error_type_mismatch():
    src = "zubaan T { kaam shuru() { banao poora x = 5; x = 3.14; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("type mismatch" in str(e).lower() for e in errors)


def test_semantic_error_bad_array_index_type():
    src = "zubaan T { kaam shuru() { banao poora[5] a; banao poora v = a[1.5]; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("array index must be" in str(e).lower() for e in errors)


def test_semantic_error_array_out_of_bounds_constant():
    src = "zubaan T { kaam shuru() { banao poora[5] a; banao poora v = a[10]; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("out of bounds" in str(e).lower() for e in errors)


def test_semantic_error_break_outside_loop():
    src = "zubaan T { kaam shuru() { roko; } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("roko" in str(e).lower() for e in errors)


def test_semantic_error_duplicate_case():
    src = """
    zubaan T {
        kaam shuru() {
            chuno (1) {
                surat 1: roko;
                surat 1: roko;
            }
        }
    }
    """
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("duplicate" in str(e).lower() for e in errors)


def test_semantic_error_call_non_function():
    src = "zubaan T { kaam shuru() { banao poora x = 10; x(1, 2); } }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("not a function" in str(e).lower() for e in errors)


def test_semantic_error_missing_return_in_non_void():
    src = "zubaan T { kaam get_num() -> poora { likho(1); } kaam shuru() {} }"
    _, errors = check_source(src)
    assert len(errors) > 0
    assert any("missing a return" in str(e).lower() for e in errors)


# ------------------------------------------------------------------------------
# 5. Expression DAG & Common Subexpression Elimination
# ------------------------------------------------------------------------------

def test_expression_dag_node_sharing():
    dag = ExpressionDAG()
    # (a + b) * (a + b)
    a = Identifier(name="a")
    b = Identifier(name="b")
    a_plus_b = BinaryExpr(left=a, op="+", right=b)
    expr = BinaryExpr(left=a_plus_b, op="*", right=a_plus_b)

    root = dag.build_from_ast(expr)
    # DAG must share a, b, and (a + b)
    # Nodes:
    # 0: a
    # 1: b
    # 2: + (left=0, right=1)
    # 3: * (left=2, right=2)
    assert len(dag.nodes) == 4
    mult_node = dag.nodes[root]
    assert mult_node.label == "*"
    assert mult_node.left == mult_node.right  # Node 2 reused on both branches!


# ------------------------------------------------------------------------------
# 6. SDD Evaluations (S-Attributed and L-Attributed)
# ------------------------------------------------------------------------------

def test_s_attributed_evaluation():
    evaluator = SAttributedEvaluator()
    val, tree, log = evaluator.evaluate("3 + 4 * 5")
    assert val == 23
    assert len(log) > 5
    assert tree.eval_step > 0


def test_l_attributed_type_propagation():
    propagator = LAttributedTypePropagator()
    tree, log = propagator.propagate("poora", ["x", "y", "z"])
    assert len(log) == 7
    assert any("SymbolTable.addType('z', 'poora')" in entry for entry in log)


# ------------------------------------------------------------------------------
# 7. Catalog Verification: Valid and Invalid Programs
# ------------------------------------------------------------------------------

def test_all_five_valid_catalog_programs_pass_semantics():
    valid_dir = Path(__file__).parent / "valid"
    files = sorted(valid_dir.glob("*.zbn"))
    assert len(files) >= 5
    for f in files:
        src = f.read_text(encoding="utf-8")
        sym_tab, errors = check_source(src)
        assert not errors, f"Semantic errors in {f.name}: {errors}"


def test_all_invalid_semantic_catalog_programs_caught():
    invalid_dir = Path(__file__).parent / "invalid"
    sem_files = sorted(invalid_dir.glob("semantic_*.zbn"))
    assert len(sem_files) >= 5, f"Expected >= 5 semantic error files, found {len(sem_files)}"
    for f in sem_files:
        src = f.read_text(encoding="utf-8")
        lexer = Lexer(src)
        tokens, _ = lexer.tokenize()
        parser = Parser(tokens, source_text=src)
        ast, _ = parser.parse()
        assert ast is not None
        checker = TypeChecker(source_text=src)
        _, errors = checker.check(ast)
        assert len(errors) > 0, f"Expected semantic errors in {f.name}, but passed!"
        for err in errors:
            assert isinstance(err, SemanticDiagnostic)
            assert err.category == "Semantic"
            assert err.line > 0
            assert err.column > 0
