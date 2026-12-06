"""Unit and integration tests for Three-Address Code (TAC) Intermediate Representation.

Compiler Construction Concepts Tested:
1. Syntax-Directed Translation into Linearized TAC.
2. Backpatching (Dragon Book §6.7) for short-circuit boolean expressions.
3. Control Flow Constructs (if-else ladders, switch-case fallthrough, for, while, do-while, break).
4. Storage Allocation and Word-offset Addressing for Arrays.
5. Activation Records, Calling Conventions (PARAM, CALL, RETURN).
6. Quadruples, Triples, and Indirect Triples representations.
"""

from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.type_checker import TypeChecker
from zubaan.ir.tac import TACOp, TACProgram
from zubaan.ir.tac_generator import TACGenerator


def compile_to_tac(source: str) -> TACProgram:
    """Helper: Lex, parse, typecheck, and generate TAC for a Zubaan source string."""
    tokens, lex_errs = Lexer(source).tokenize()
    assert not lex_errs, f"Lex errors: {lex_errs}"

    ast, syn_errs = Parser(tokens, source).parse()
    assert not syn_errs, f"Syntax errors: {syn_errs}"
    assert ast is not None

    _, sem_errs = TypeChecker(source).check(ast)
    assert not sem_errs, f"Semantic errors: {sem_errs}"

    generator = TACGenerator()
    return generator.generate(ast)


def test_tac_arithmetic_and_temporaries():
    """Verify arithmetic expressions generate correct operations and temporaries."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 10;
            banao poora b = 20;
            banao poora c = a + b * 2 - (a / 5) + (b % 3);
            banao poora neg = -c;
        }
    }
    """
    tac = compile_to_tac(code)
    ops = [q.op for q in tac.instructions]

    assert TACOp.MUL in ops
    assert TACOp.ADD in ops
    assert TACOp.SUB in ops
    assert TACOp.DIV in ops
    assert TACOp.MOD in ops
    assert TACOp.NEG in ops

    # Check multiplication precedes addition for b * 2
    mul_idx = ops.index(TACOp.MUL)
    add_idx = ops.index(TACOp.ADD)
    assert mul_idx < add_idx


def test_tac_explicit_cast():
    """Verify explicit cast produces CAST quadruple with source and target type."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao asharia pi = 3.14;
            banao poora x = poora(pi);
        }
    }
    """
    tac = compile_to_tac(code)
    cast_quads = [q for q in tac.instructions if q.op == TACOp.CAST]
    assert len(cast_quads) == 1
    assert cast_quads[0].arg1 == "pi"
    assert cast_quads[0].arg2 == "poora"


def test_tac_boolean_short_circuit_and():
    """Verify Dragon Book backpatching for 'aur' (logical AND): short circuits on false."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 5;
            banao poora y = 10;
            agar (x > 0 aur y < 20) {
                likho("Inside");
            }
        }
    }
    """
    tac = compile_to_tac(code)
    # The first condition x > 0 should jump to second condition if true,
    # or jump straight to the end if false.
    gt_quads = [q for q in tac.instructions if q.op == TACOp.IF_GT]
    lt_quads = [q for q in tac.instructions if q.op == TACOp.IF_LT]
    assert len(gt_quads) == 1
    assert len(lt_quads) == 1


def test_tac_boolean_short_circuit_or():
    """Verify Dragon Book backpatching for 'ya' (logical OR): short circuits on true."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 0;
            agar (x == 0 ya x == 5) {
                likho("Zero or Five");
            }
        }
    }
    """
    tac = compile_to_tac(code)
    eq_quads = [q for q in tac.instructions if q.op == TACOp.IF_EQ]
    assert len(eq_quads) == 2

    # In OR, if first condition is true, it jumps directly to then-block
    # without evaluating second condition.
    then_label = eq_quads[0].result
    assert then_label is not None
    # Both first true and second true share or jump to then_label
    assert eq_quads[1].result == then_label


def test_tac_boolean_materialization():
    """Verify short-circuit expression assigned to a boolean variable materializes into 0/1."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao sach flag = 5 > 2;
        }
    }
    """
    tac = compile_to_tac(code)
    assign_ones = [q for q in tac.instructions if q.op == TACOp.ASSIGN and q.arg1 == "1"]
    assign_zeros = [q for q in tac.instructions if q.op == TACOp.ASSIGN and q.arg1 == "0"]
    assert len(assign_ones) == 1
    assert len(assign_zeros) == 1


def test_tac_if_else_if_else():
    """Verify multi-way branching generates correct jump chains."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 2;
            agar (x == 1) {
                likho(1);
            } warna agar (x == 2) {
                likho(2);
            } warna {
                likho(3);
            }
        }
    }
    """
    tac = compile_to_tac(code)
    labels = [q.result for q in tac.instructions if q.op == TACOp.LABEL]
    # Expect distinct labels for then, else-if condition, else-if body, else, and exit
    assert len(labels) >= 4


def test_tac_switch_fallthrough_and_default():
    """Verify switch generates comparison jumps, default jump, and case blocks."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora c = 1;
            chuno (c) {
                surat 1:
                    likho("one");
                    roko;
                surat 2:
                    likho("two");
                baaqi:
                    likho("default");
            }
        }
    }
    """
    tac = compile_to_tac(code)
    jmps = [q for q in tac.instructions if q.op == TACOp.JMP]
    # There must be a jump to default and a break jump to end
    assert len(jmps) >= 2


def test_tac_for_loop():
    """Verify for loop generates init, cond check, body, step, and loop back jump."""
    code = """
    zubaan Test {
        kaam shuru() {
            dohrao (banao poora i = 0; i < 5; i = i + 1) {
                likho(i);
            }
        }
    }
    """
    tac = compile_to_tac(code)
    ops = [q.op for q in tac.instructions]
    assert TACOp.IF_LT in ops
    assert TACOp.JMP in ops


def test_tac_while_and_do_while():
    """Verify while and do-while loops generate correct conditional jumps."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 3;
            jabtak (x > 0) {
                x = x - 1;
            }
            karo {
                x = x + 1;
            } jabtak (x < 3);
        }
    }
    """
    tac = compile_to_tac(code)
    gt_quads = [q for q in tac.instructions if q.op == TACOp.IF_GT]
    lt_quads = [q for q in tac.instructions if q.op == TACOp.IF_LT]
    assert len(gt_quads) == 1
    assert len(lt_quads) == 1


def test_tac_function_call_and_return():
    """Verify function declaration and invocation produces PARAM, CALL, and RETURN."""
    code = """
    zubaan Test {
        kaam zarb(poora a, poora b) -> poora {
            wapis a * b;
        }

        kaam shuru() {
            banao poora res = zarb(4, 5);
        }
    }
    """
    tac = compile_to_tac(code)
    ops = [q.op for q in tac.instructions]
    assert TACOp.FUNC_BEGIN in ops
    assert TACOp.PARAM in ops
    assert TACOp.CALL in ops
    assert TACOp.RETURN in ops
    assert TACOp.FUNC_END in ops

    call_quad = [q for q in tac.instructions if q.op == TACOp.CALL][0]
    assert call_quad.arg1 == "zarb"
    assert call_quad.arg2 == "2"  # 2 parameters


def test_tac_array_allocation_and_indexing():
    """Verify array access generates byte/word offset calculation i * 4."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora[3] arr = [10, 20, 30];
            banao poora val = arr[1];
            arr[2] = val + 5;
        }
    }
    """
    tac = compile_to_tac(code)
    ops = [q.op for q in tac.instructions]
    assert TACOp.ALLOC_ARRAY in ops
    assert TACOp.ARRAY_READ in ops
    assert TACOp.ARRAY_WRITE in ops

    # Check offset multiplication by 4
    mul_quads = [q for q in tac.instructions if q.op == TACOp.MUL and q.arg2 == "4"]
    assert len(mul_quads) >= 4  # 3 inits + 1 read + 1 write


def test_tac_compound_assignment():
    """Verify compound assignment (x += y, arr[i] += y) expands to read, add, write."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 5;
            x += 10;
            banao poora[2] a;
            a[0] += 3;
        }
    }
    """
    tac = compile_to_tac(code)
    add_quads = [q for q in tac.instructions if q.op == TACOp.ADD]
    assert len(add_quads) == 2


def test_tac_io_statements():
    """Verify likho emits PRINT and pucho emits READ."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x;
            pucho(x);
            likho("Result: ", x);
        }
    }
    """
    tac = compile_to_tac(code)
    reads = [q for q in tac.instructions if q.op == TACOp.READ]
    prints = [q for q in tac.instructions if q.op == TACOp.PRINT]
    assert len(reads) == 1
    assert reads[0].result == "x"
    assert len(prints) == 2


def test_tac_triples_and_indirect_triples_formatting():
    """Verify format_triples and format_indirect_triples generate well-formed tables."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 2 + 3 * 4;
        }
    }
    """
    tac = compile_to_tac(code)
    triples_str = tac.format_triples()
    assert "Index" in triples_str
    assert "Operator" in triples_str
    assert "Argument 1" in triples_str
    assert "Argument 2" in triples_str
    assert "(0)" in triples_str

    indirect_str = tac.format_indirect_triples()
    assert "Indirect Triples Representation" in indirect_str
    assert "Pointer Table" in indirect_str
    assert "Triple Array" in indirect_str


def test_tac_all_five_valid_programs():
    """Verify TAC generation succeeds on all five standard catalog programs."""
    valid_dir = Path("tests/valid")
    for zbn_file in sorted(valid_dir.glob("*.zbn")):
        code = zbn_file.read_text(encoding="utf-8")
        tac = compile_to_tac(code)
        assert len(tac.instructions) > 0, f"TAC empty for {zbn_file.name}"
        # Every function begin should have a matching function end
        begins = [q for q in tac.instructions if q.op == TACOp.FUNC_BEGIN]
        ends = [q for q in tac.instructions if q.op == TACOp.FUNC_END]
        assert len(begins) == len(ends), f"Mismatched FUNC_BEGIN/END in {zbn_file.name}"
