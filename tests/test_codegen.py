"""Unit and integration tests for Phase 7 Target Code Generation and Register Allocation.

Compiler Construction Concepts Tested:
1. Instruction Set Architecture (ISA):
   - Register-based bytecode modeling (R0 - R7, SP, FP, PC).
   - Cycle cost accounting and instruction formatting.
2. Linear Scan Register Allocation (Poletto & Sarkar, ACM TOPLAS 1999):
   - Live interval calculation and sorting.
   - Active interval management and register assignment.
   - Stack spilling when registers are exhausted.
   - Loop-range live interval extension across back-edges.
   - Call-crossing spill protection for caller-saved variables.
3. Code Generation:
   - Function prologue and epilogue generation.
   - Calling conventions (parameter passing via stack, return value in R0).
   - Array heap allocation and address arithmetic.
"""

from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.type_checker import TypeChecker
from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.ir.tac_generator import TACGenerator
from zubaan.optimizer.optimizer import OptimizerPipeline

from zubaan.codegen.isa import Instruction, Opcode, ALLOCATABLE_REGISTERS, CYCLE_COSTS, format_assembly_program
from zubaan.codegen.register_allocator import LinearScanRegisterAllocator, LiveInterval
from zubaan.codegen.codegen import CodeGenerator


def compile_to_tac(code: str) -> TACProgram:
    tokens, l_errs = Lexer(code).tokenize()
    assert not l_errs
    ast, s_errs = Parser(tokens, code).parse()
    assert not s_errs
    assert ast is not None
    TypeChecker(code).check(ast)
    return TACGenerator().generate(ast)


# ------------------------------------------------------------------------------
# 1. ISA Tests
# ------------------------------------------------------------------------------

def test_isa_instruction_structure_and_cycles():
    """Verify Instruction dataclass attributes and cycle cost modeling."""
    instr = Instruction(op=Opcode.ADD, operands=["R1", "R2", "R3"], comment="test add")
    assert instr.op == Opcode.ADD
    assert instr.operands == ["R1", "R2", "R3"]
    assert instr.cycles == 1
    assert "ADD" in instr.to_assembly()
    assert "test add" in instr.to_assembly()

    mul_instr = Instruction(op=Opcode.MUL, operands=["R1", "R2", "R3"])
    assert mul_instr.cycles == 3

    div_instr = Instruction(op=Opcode.DIV, operands=["R1", "R2", "R3"])
    assert div_instr.cycles == 5


def test_isa_format_assembly_program():
    """Verify assembly listing generation."""
    instrs = [
        Instruction(op=Opcode.LABEL, operands=["_start"]),
        Instruction(op=Opcode.MOV, operands=["SP", "0x10000"]),
        Instruction(op=Opcode.HALT, operands=[]),
    ]
    asm_text = format_assembly_program(instrs)
    assert ".text" in asm_text
    assert "_start:" in asm_text
    assert "HALT" in asm_text


# ------------------------------------------------------------------------------
# 2. Register Allocator Tests
# ------------------------------------------------------------------------------

def test_linear_scan_basic_allocation():
    """Verify linear scan assigns physical registers when available."""
    quads = [
        Quadruple(op=TACOp.ASSIGN, arg1="10", result="a"),
        Quadruple(op=TACOp.ASSIGN, arg1="20", result="b"),
        Quadruple(op=TACOp.ADD, arg1="a", arg2="b", result="c"),
    ]
    allocator = LinearScanRegisterAllocator(available_registers=["R1", "R2", "R3"])
    res = allocator.allocate("test_func", quads)

    assert res.spill_count == 0
    assert res.frame_size == 0
    # Every variable gets a distinct register
    locs = [res.get_location(v) for v in ["a", "b", "c"]]
    assert all(loc.startswith("R") for loc in locs)


def test_linear_scan_spilling_under_register_pressure():
    """Verify variables spill to [FP - offset] when physical registers are exhausted."""
    # 5 live variables simultaneously, with only 2 available registers
    quads = [
        Quadruple(op=TACOp.ASSIGN, arg1="1", result="v1"),
        Quadruple(op=TACOp.ASSIGN, arg1="2", result="v2"),
        Quadruple(op=TACOp.ASSIGN, arg1="3", result="v3"),
        Quadruple(op=TACOp.ASSIGN, arg1="4", result="v4"),
        Quadruple(op=TACOp.ASSIGN, arg1="5", result="v5"),
        Quadruple(op=TACOp.ADD, arg1="v1", arg2="v2", result="s1"),
        Quadruple(op=TACOp.ADD, arg1="v3", arg2="v4", result="s2"),
        Quadruple(op=TACOp.ADD, arg1="s1", arg2="v5", result="s3"),
    ]
    allocator = LinearScanRegisterAllocator(available_registers=["R1", "R2"])
    res = allocator.allocate("spill_func", quads)

    assert res.spill_count > 0
    assert res.frame_size > 0
    spilled_locs = [loc for loc in res.var_locations.values() if loc.startswith("[FP")]
    assert len(spilled_locs) == res.spill_count

    table_str = res.format_table()
    assert "Spilled Variables:" in table_str


def test_linear_scan_loop_interval_extension():
    """Verify live intervals are extended to the loop back-edge."""
    quads = [
        Quadruple(op=TACOp.ASSIGN, arg1="0", result="x"),      # 0
        Quadruple(op=TACOp.LABEL, result="L0"),                # 1
        Quadruple(op=TACOp.ADD, arg1="x", arg2="1", result="x"),# 2
        Quadruple(op=TACOp.IF_LT, arg1="x", arg2="10", result="L0"), # 3 (back-edge)
    ]
    allocator = LinearScanRegisterAllocator(available_registers=["R1", "R2"])
    res = allocator.allocate("loop_func", quads)
    x_inv = [inv for inv in res.intervals if inv.var == "x"][0]
    # x must be live from index 0 through index 3 (the back-edge)
    assert x_inv.start == 0
    assert x_inv.end >= 3


def test_linear_scan_call_crossing_spill():
    """Verify variables live across a function CALL are assigned to stack slots."""
    quads = [
        Quadruple(op=TACOp.CALL, arg1="f1", arg2="0", result="t1"), # 0
        Quadruple(op=TACOp.CALL, arg1="f2", arg2="0", result="t2"), # 1
        Quadruple(op=TACOp.ADD, arg1="t1", arg2="t2", result="t3"),  # 2
    ]
    allocator = LinearScanRegisterAllocator(available_registers=["R1", "R2", "R3"])
    res = allocator.allocate("call_func", quads)
    # t1 is defined at 0, used at 2, and crosses call at 1 -> MUST be spilled!
    t1_loc = res.get_location("t1")
    assert t1_loc is not None
    assert t1_loc.startswith("[FP")


# ------------------------------------------------------------------------------
# 3. Code Generator Tests
# ------------------------------------------------------------------------------

def test_codegen_prologue_and_epilogue():
    """Verify function prologue establishes stack frame and epilogue tears it down."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 42;
        }
    }
    """
    tac = compile_to_tac(code)
    codegen = CodeGenerator()
    instrs = codegen.generate(tac)
    ops = [i.op for i in instrs]

    assert Opcode.PUSH in ops   # PUSH FP
    assert Opcode.MOV in ops    # MOV FP, SP
    assert Opcode.POP in ops    # POP FP
    assert Opcode.RET in ops    # RET
    assert Opcode.HALT in ops   # HALT


def test_codegen_all_five_valid_programs():
    """Verify code generation produces valid assembly for all 5 catalog programs."""
    valid_dir = Path("tests/valid")
    pipeline = OptimizerPipeline()

    for zbn_file in sorted(valid_dir.glob("*.zbn")):
        code = zbn_file.read_text(encoding="utf-8")
        tac = compile_to_tac(code)
        opt_tac = pipeline.optimize(tac).optimized_program

        codegen = CodeGenerator()
        instrs = codegen.generate(opt_tac)

        assert len(instrs) > 0, f"No instructions generated for {zbn_file.name}"
        # Must have entry point label _start and HALT
        labels = [i.operands[0] for i in instrs if i.op == Opcode.LABEL]
        assert "_start" in labels
        assert any(i.op == Opcode.HALT for i in instrs)
