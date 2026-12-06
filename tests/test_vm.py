"""Unit and integration tests for the Zubaan Virtual Machine runtime.

Compiler Construction Concepts Tested:
1. Register-Based Bytecode Interpretation:
   - R0 - R7 register file, SP, FP, PC manipulation.
   - Arithmetic and bitwise logic execution.
   - Condition flags and multi-way branch dispatch.
2. Runtime Memory Segments:
   - Call stack discipline (PUSH, POP, frame allocation/deallocation).
   - Heap dynamic allocation (ALLOC) and array pointer arithmetic.
3. Subroutines and Calling Conventions:
   - Nested function calls and deep recursion (e.g. factorial).
   - Parameter passing through activation records and return value capture in R0.
4. Input / Output:
   - Standard output rendering and standard input simulation.
5. End-to-End Execution of the Complete Zubaan Catalog:
   - All 5 valid programs executing and producing authentic stdout.
"""

import io
from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.type_checker import TypeChecker
from zubaan.ir.tac_generator import TACGenerator
from zubaan.optimizer.optimizer import OptimizerPipeline
from zubaan.codegen.isa import Instruction, Opcode
from zubaan.codegen.codegen import CodeGenerator
from zubaan.vm.vm import ZubaanVM, VMError


def run_source_on_vm(source: str, input_str: str = "") -> str:
    """Helper: Full pipeline from Zubaan source text to VM stdout output."""
    tokens, l_errs = Lexer(source).tokenize()
    assert not l_errs
    ast, s_errs = Parser(tokens, source).parse()
    assert not s_errs
    assert ast is not None
    TypeChecker(source).check(ast)
    tac = TACGenerator().generate(ast)
    opt_tac = OptimizerPipeline().optimize(tac).optimized_program
    instrs = CodeGenerator().generate(opt_tac)

    stdin_stream = io.StringIO(input_str)
    stdout_stream = io.StringIO()
    vm = ZubaanVM(instrs, stdin=stdin_stream, stdout=stdout_stream)
    vm.run()
    return stdout_stream.getvalue()


# ------------------------------------------------------------------------------
# 1. VM Low-Level Instruction Tests
# ------------------------------------------------------------------------------

def test_vm_arithmetic_instructions():
    """Verify raw arithmetic execution on VM registers."""
    instrs = [
        Instruction(op=Opcode.MOV, operands=["R1", "15"]),
        Instruction(op=Opcode.MOV, operands=["R2", "4"]),
        Instruction(op=Opcode.ADD, operands=["R3", "R1", "R2"]), # 19
        Instruction(op=Opcode.SUB, operands=["R4", "R1", "R2"]), # 11
        Instruction(op=Opcode.MUL, operands=["R5", "R1", "R2"]), # 60
        Instruction(op=Opcode.DIV, operands=["R6", "R1", "R2"]), # 3
        Instruction(op=Opcode.MOD, operands=["R7", "R1", "R2"]), # 3
        Instruction(op=Opcode.HALT, operands=[]),
    ]
    vm = ZubaanVM(instrs)
    vm.run()

    assert vm.registers["R3"] == 19
    assert vm.registers["R4"] == 11
    assert vm.registers["R5"] == 60
    assert vm.registers["R6"] == 3
    assert vm.registers["R7"] == 3


def test_vm_comparison_and_conditional_branches():
    """Verify flags update and branching behaviour."""
    instrs = [
        Instruction(op=Opcode.MOV, operands=["R1", "10"]),
        Instruction(op=Opcode.MOV, operands=["R2", "20"]),
        Instruction(op=Opcode.CMP, operands=["R1", "R2"]), # R1 < R2 => LT
        Instruction(op=Opcode.JL, operands=["less_label"]),
        Instruction(op=Opcode.MOV, operands=["R0", "99"]), # Should be skipped
        Instruction(op=Opcode.HALT, operands=[]),
        Instruction(op=Opcode.LABEL, operands=["less_label"]),
        Instruction(op=Opcode.MOV, operands=["R0", "42"]), # Executed
        Instruction(op=Opcode.HALT, operands=[]),
    ]
    vm = ZubaanVM(instrs)
    vm.run()
    assert vm.registers["R0"] == 42


def test_vm_division_by_zero_raises():
    """Verify division by zero raises VMError."""
    instrs = [
        Instruction(op=Opcode.MOV, operands=["R1", "10"]),
        Instruction(op=Opcode.DIV, operands=["R2", "R1", "0"]),
        Instruction(op=Opcode.HALT, operands=[]),
    ]
    vm = ZubaanVM(instrs)
    with pytest.raises(VMError, match="Division by zero"):
        vm.run()


def test_vm_infinite_loop_protection():
    """Verify VM terminates when max instruction execution count is hit."""
    instrs = [
        Instruction(op=Opcode.LABEL, operands=["loop"]),
        Instruction(op=Opcode.JMP, operands=["loop"]),
    ]
    vm = ZubaanVM(instrs, max_instructions=100)
    with pytest.raises(VMError, match="Execution limit exceeded"):
        vm.run()


# ------------------------------------------------------------------------------
# 2. Advanced Features: Recursion & Spilling
# ------------------------------------------------------------------------------

def test_vm_recursive_factorial():
    """Verify recursive function calls, stack frames, and return values."""
    code = """
    zubaan Factorial {
        kaam fact(poora n) -> poora {
            agar (n <= 1) {
                wapis 1;
            }
            wapis n * fact(n - 1);
        }

        kaam shuru() {
            banao poora res = fact(5);
            likho("fact(5) = ", res);
        }
    }
    """
    out = run_source_on_vm(code)
    assert "fact(5) = 120" in out


def test_vm_heavy_register_pressure_spilling():
    """Verify computation with 10 live variables succeeds via stack spilling."""
    code = """
    zubaan SpillingTest {
        kaam shuru() {
            banao poora v1 = 1;
            banao poora v2 = 2;
            banao poora v3 = 3;
            banao poora v4 = 4;
            banao poora v5 = 5;
            banao poora v6 = 6;
            banao poora v7 = 7;
            banao poora v8 = 8;
            banao poora v9 = 9;
            banao poora v10 = 10;
            banao poora total = v1 + v2 + v3 + v4 + v5 + v6 + v7 + v8 + v9 + v10;
            likho("Sum: ", total);
        }
    }
    """
    out = run_source_on_vm(code)
    assert "Sum: 55" in out


# ------------------------------------------------------------------------------
# 3. End-to-End Execution of the Five Catalog Programs
# ------------------------------------------------------------------------------

def test_catalog_01_reference_program_execution():
    """Verify canonical reference program on all 3 branches (1, 2, default)."""
    code = Path("tests/valid/01_reference.zbn").read_text(encoding="utf-8")

    out1 = run_source_on_vm(code, input_str="1\n")
    assert "Total: 66" in out1
    assert "One" in out1

    out2 = run_source_on_vm(code, input_str="2\n")
    assert "Total: 66" in out2
    assert "Two" in out2

    out_def = run_source_on_vm(code, input_str="9\n")
    assert "Total: 66" in out_def
    assert "Other" in out_def


def test_catalog_02_arithmetic_casts_execution():
    """Verify arithmetic precedence and explicit casting output."""
    code = Path("tests/valid/02_arithmetic_casts.zbn").read_text(encoding="utf-8")
    out = run_source_on_vm(code)
    assert "c = 15" in out
    assert "widened = 10" in out
    assert "truncated = 3" in out


def test_catalog_03_functions_overload_execution():
    """Verify parameter-type based overloading dispatch on VM."""
    code = Path("tests/valid/03_functions_overload.zbn").read_text(encoding="utf-8")
    out = run_source_on_vm(code)
    assert "r1 = 10" in out
    assert "r2 = 10.0" in out


def test_catalog_04_control_flow_execution():
    """Verify nested if-else ladders, loops, and switch-case."""
    code = Path("tests/valid/04_control_flow.zbn").read_text(encoding="utf-8")
    out = run_source_on_vm(code)
    assert "Grade B" in out
    assert "Countdown: 3" in out
    assert "Countdown: 2" in out
    assert "Countdown: 1" in out
    assert "Second" in out


def test_catalog_05_arrays_io_execution():
    """Verify array indexing, mutation, and multiple I/O print statements."""
    code = Path("tests/valid/05_arrays_io.zbn").read_text(encoding="utf-8")
    out = run_source_on_vm(code)
    assert "arr[0] = 15" in out
    assert "arr[1] = 45" in out
    assert "Khush Amdeed Zubaan Z 1" in out
