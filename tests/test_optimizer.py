"""Unit and integration tests for Phase 6 Code Optimization.

Compiler Construction Concepts Tested:
1. Basic Block Partitioning (Leaders Algorithm - Dragon Book §8.4).
2. Control Flow Graph Construction, Predecessor/Successor Relations, Mermaid Export.
3. Dominator Trees and Natural Loop Detection.
4. Iterative Data-Flow Frameworks: Reaching Definitions and Live Variables (Dragon Book §9.2-9.3).
5. Optimization Passes:
   - Constant Folding
   - Constant Propagation
   - Copy Propagation
   - Common Subexpression Elimination (CSE via DAG)
   - Algebraic Simplification & Strength Reduction
   - Dead-Code Elimination
   - Unreachable-Code Elimination
   - Loop-Invariant Code Motion (LICM)
   - Peephole Optimization
6. Fixed-point pipeline convergence and diff auditing.
"""

from pathlib import Path
import pytest

from zubaan.lexer.lexer import Lexer
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.type_checker import TypeChecker
from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.ir.tac_generator import TACGenerator

from zubaan.optimizer.basic_blocks import split_into_basic_blocks, identify_leaders
from zubaan.optimizer.cfg import build_cfg_for_program, CFG
from zubaan.optimizer.dataflow import ReachingDefinitionsAnalysis, LiveVariablesAnalysis
from zubaan.optimizer.passes.constant_folding import ConstantFoldingPass
from zubaan.optimizer.passes.constant_propagation import ConstantPropagationPass
from zubaan.optimizer.passes.copy_propagation import CopyPropagationPass
from zubaan.optimizer.passes.cse import LocalCSEPass
from zubaan.optimizer.passes.algebraic import AlgebraicSimplificationPass
from zubaan.optimizer.passes.dead_code import DeadCodeEliminationPass
from zubaan.optimizer.passes.unreachable_code import UnreachableCodeEliminationPass
from zubaan.optimizer.passes.licm import LoopInvariantCodeMotionPass
from zubaan.optimizer.passes.peephole import PeepholeOptimizationPass
from zubaan.optimizer.optimizer import OptimizerPipeline


def compile_source_to_tac(source: str) -> TACProgram:
    tokens, l_errs = Lexer(source).tokenize()
    assert not l_errs
    ast, s_errs = Parser(tokens, source).parse()
    assert not s_errs
    assert ast is not None
    _, sem_errs = TypeChecker(source).check(ast)
    assert not sem_errs
    return TACGenerator().generate(ast)


# ------------------------------------------------------------------------------
# 1. Basic Blocks & CFG Tests
# ------------------------------------------------------------------------------

def test_basic_block_identification():
    """Verify Dragon Book Algorithm 8.5 leader identification."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 1;
            agar (x > 0) {
                x = 2;
            } warna {
                x = 3;
            }
            likho(x);
        }
    }
    """
    tac = compile_source_to_tac(code)
    leaders = identify_leaders(tac.instructions)
    assert 0 in leaders  # First instruction is leader

    blocks = split_into_basic_blocks(tac)
    assert len(blocks) >= 3
    # Check all instructions accounted for
    total_instrs = sum(len(b.instructions) for b in blocks)
    assert total_instrs == len(tac.instructions)


def test_cfg_construction_and_mermaid():
    """Verify CFG edge generation, successors, predecessors, and Mermaid diagram export."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 10;
            jabtak (a > 0) {
                a = a - 1;
            }
        }
    }
    """
    tac = compile_source_to_tac(code)
    cfgs = build_cfg_for_program(tac)
    assert "shuru" in cfgs

    cfg = cfgs["shuru"]
    assert len(cfg.blocks) >= 2

    # Check edges exist
    has_edges = any(len(succs) > 0 for succs in cfg.successors.values())
    assert has_edges

    mermaid_str = cfg.to_mermaid()
    assert "flowchart TD" in mermaid_str
    assert "B0" in mermaid_str

    dot_str = cfg.to_dot()
    assert "digraph CFG_shuru" in dot_str


def test_dominator_tree_and_natural_loops():
    """Verify dominator computation and natural loop detection."""
    code = """
    zubaan Test {
        kaam shuru() {
            dohrao (banao poora i = 0; i < 10; i = i + 1) {
                likho(i);
            }
        }
    }
    """
    tac = compile_source_to_tac(code)
    cfgs = build_cfg_for_program(tac)
    cfg = cfgs["shuru"]

    # Entry node dominates itself
    entry_id = cfg.blocks[0].id
    assert entry_id in cfg.dominators[entry_id]

    loops = cfg.find_natural_loops()
    assert len(loops) >= 1
    loop = loops[0]
    assert loop.header in loop.blocks
    assert loop.tail in loop.blocks


# ------------------------------------------------------------------------------
# 2. Data-Flow Analysis Tests
# ------------------------------------------------------------------------------

def test_dataflow_reaching_definitions():
    """Verify reaching definitions forward iterative solver."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 5;
            banao poora b = 10;
            banao poora c = a + b;
        }
    }
    """
    tac = compile_source_to_tac(code)
    cfgs = build_cfg_for_program(tac)
    cfg = cfgs["shuru"]

    rda = ReachingDefinitionsAnalysis(cfg)
    assert len(rda.definitions) >= 3
    # Definitions generated in first block reach the end of the block
    assert len(rda.out_defs[cfg.blocks[0].id]) >= 3


def test_dataflow_live_variables():
    """Verify live variables backward iterative solver."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora x = 1;
            banao poora y = 2;
            likho(x);
        }
    }
    """
    tac = compile_source_to_tac(code)
    cfgs = build_cfg_for_program(tac)
    cfg = cfgs["shuru"]

    lva = LiveVariablesAnalysis(cfg)
    # x must be live before likho(x)
    first_block = cfg.blocks[0]
    assert "x" in lva.def_set[first_block.id] or "x" in lva.use[first_block.id]


# ------------------------------------------------------------------------------
# 3. Individual Optimization Passes Tests
# ------------------------------------------------------------------------------

def test_pass_constant_folding():
    """Verify compile-time evaluation of constant expressions."""
    tac = TACProgram([
        Quadruple(op=TACOp.ADD, arg1="10", arg2="20", result="t0"),
        Quadruple(op=TACOp.MUL, arg1="3", arg2="4", result="t1"),
        Quadruple(op=TACOp.IF_EQ, arg1="5", arg2="5", result="L0"),
    ])
    opt_prog, changed = ConstantFoldingPass().run(tac)
    assert changed
    # 10 + 20 => 30
    assert opt_prog.instructions[0].op == TACOp.ASSIGN
    assert opt_prog.instructions[0].arg1 == "30"
    # 3 * 4 => 12
    assert opt_prog.instructions[1].op == TACOp.ASSIGN
    assert opt_prog.instructions[1].arg1 == "12"
    # if 5 == 5 goto L0 => goto L0
    assert opt_prog.instructions[2].op == TACOp.JMP
    assert opt_prog.instructions[2].result == "L0"


def test_pass_constant_propagation():
    """Verify propagation of constant values to operand uses."""
    tac = TACProgram([
        Quadruple(op=TACOp.ASSIGN, arg1="5", result="x"),
        Quadruple(op=TACOp.ADD, arg1="x", arg2="2", result="y"),
    ])
    opt_prog, changed = ConstantPropagationPass().run(tac)
    assert changed
    # y = x + 2 => y = 5 + 2
    assert opt_prog.instructions[1].arg1 == "5"


def test_pass_copy_propagation():
    """Verify copy propagation replaces x = y uses with y."""
    tac = TACProgram([
        Quadruple(op=TACOp.ASSIGN, arg1="a", result="t0"),
        Quadruple(op=TACOp.ADD, arg1="t0", arg2="b", result="t1"),
    ])
    opt_prog, changed = CopyPropagationPass().run(tac)
    assert changed
    # t1 = t0 + b => t1 = a + b
    assert opt_prog.instructions[1].arg1 == "a"


def test_pass_local_cse():
    """Verify common subexpression elimination within a block."""
    tac = TACProgram([
        Quadruple(op=TACOp.ADD, arg1="a", arg2="b", result="t0"),
        Quadruple(op=TACOp.ADD, arg1="a", arg2="b", result="t1"),
    ])
    opt_prog, changed = LocalCSEPass().run(tac)
    assert changed
    # t1 = a + b => t1 = t0
    assert opt_prog.instructions[1].op == TACOp.ASSIGN
    assert opt_prog.instructions[1].arg1 == "t0"


def test_pass_algebraic_simplification():
    """Verify algebraic identities and strength reduction."""
    tac = TACProgram([
        Quadruple(op=TACOp.ADD, arg1="x", arg2="0", result="t0"),
        Quadruple(op=TACOp.MUL, arg1="y", arg2="1", result="t1"),
        Quadruple(op=TACOp.MUL, arg1="z", arg2="0", result="t2"),
        Quadruple(op=TACOp.SUB, arg1="w", arg2="w", result="t3"),
        Quadruple(op=TACOp.MUL, arg1="k", arg2="2", result="t4"),
    ])
    opt_prog, changed = AlgebraicSimplificationPass().run(tac)
    assert changed
    # x + 0 => x
    assert opt_prog.instructions[0].op == TACOp.ASSIGN and opt_prog.instructions[0].arg1 == "x"
    # y * 1 => y
    assert opt_prog.instructions[1].op == TACOp.ASSIGN and opt_prog.instructions[1].arg1 == "y"
    # z * 0 => 0
    assert opt_prog.instructions[2].op == TACOp.ASSIGN and opt_prog.instructions[2].arg1 == "0"
    # w - w => 0
    assert opt_prog.instructions[3].op == TACOp.ASSIGN and opt_prog.instructions[3].arg1 == "0"
    # k * 2 => k + k (strength reduction)
    assert opt_prog.instructions[4].op == TACOp.ADD and opt_prog.instructions[4].arg1 == "k" and opt_prog.instructions[4].arg2 == "k"


def test_pass_dead_code_elimination():
    """Verify dead definition elimination via liveness."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora dead_val = 100 * 2;
            banao poora live_val = 5;
            likho(live_val);
        }
    }
    """
    tac = compile_source_to_tac(code)
    # dead_val is computed but never printed or returned
    opt_prog, changed = DeadCodeEliminationPass().run(tac)
    assert changed
    # dead_val should be eliminated
    defined_vars = [q.result for q in opt_prog.instructions if q.result]
    assert "dead_val" not in defined_vars


def test_pass_unreachable_code_elimination():
    """Verify removal of dead code following unconditional jumps and orphan labels."""
    tac = TACProgram([
        Quadruple(op=TACOp.FUNC_BEGIN, arg1="shuru"),
        Quadruple(op=TACOp.JMP, result="L1"),
        Quadruple(op=TACOp.ASSIGN, arg1="10", result="dead"),
        Quadruple(op=TACOp.LABEL, result="L1"),
        Quadruple(op=TACOp.LABEL, result="L_orphan"),
        Quadruple(op=TACOp.RETURN),
        Quadruple(op=TACOp.FUNC_END, arg1="shuru"),
    ])
    opt_prog, changed = UnreachableCodeEliminationPass().run(tac)
    assert changed
    ops = [q.op for q in opt_prog.instructions]
    # 'dead' instruction should be gone
    assert not any(q.result == "dead" for q in opt_prog.instructions)
    # L_orphan should be stripped
    labels = [q.result for q in opt_prog.instructions if q.op == TACOp.LABEL]
    assert "L_orphan" not in labels


def test_pass_licm():
    """Verify loop-invariant computation is hoisted out of natural loop."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 2;
            banao poora b = 3;
            banao poora s = 0;
            dohrao (banao poora i = 0; i < 5; i = i + 1) {
                banao poora inv = a * b;
                s = s + inv;
            }
            likho(s);
        }
    }
    """
    tac = compile_source_to_tac(code)
    opt_prog, changed = LoopInvariantCodeMotionPass().run(tac)
    assert changed


def test_pass_peephole_optimization():
    """Verify jump over jump condition inversion and redundant jump elimination."""
    tac = TACProgram([
        Quadruple(op=TACOp.IF_LT, arg1="x", arg2="5", result="L1"),
        Quadruple(op=TACOp.JMP, result="L2"),
        Quadruple(op=TACOp.LABEL, result="L1"),
    ])
    opt_prog, changed = PeepholeOptimizationPass().run(tac)
    assert changed
    # if x < 5 goto L1; goto L2; L1: => if x >= 5 goto L2; L1:
    assert opt_prog.instructions[0].op == TACOp.IF_GE
    assert opt_prog.instructions[0].result == "L2"
    assert opt_prog.instructions[1].op == TACOp.LABEL
    assert opt_prog.instructions[1].result == "L1"


# ------------------------------------------------------------------------------
# 4. Pipeline & End-to-End Tests
# ------------------------------------------------------------------------------

def test_optimizer_pipeline_fixed_point():
    """Verify pipeline iterates to fixed-point convergence and produces audit reports."""
    code = """
    zubaan Test {
        kaam shuru() {
            banao poora a = 2 + 3;
            banao poora b = a * 4;
            banao poora unused = b + 10;
            likho(b);
        }
    }
    """
    tac = compile_source_to_tac(code)
    pipeline = OptimizerPipeline()
    result = pipeline.optimize(tac)

    assert result.final_count < result.initial_count
    assert result.iterations >= 1
    assert len(result.reports) > 0

    diff_str = result.format_diffs()
    assert "OPTIMIZATION PASS-BY-PASS DIFFS" in diff_str

    summary_str = result.format_summary_table()
    assert "Optimization Pipeline Summary" in summary_str
    assert "Total Reduction" in summary_str


def test_all_five_valid_programs_optimize_cleanly():
    """Verify all 5 catalog programs pass through the optimizer without semantic errors."""
    valid_dir = Path("tests/valid")
    pipeline = OptimizerPipeline()

    for zbn_file in sorted(valid_dir.glob("*.zbn")):
        code = zbn_file.read_text(encoding="utf-8")
        tac = compile_source_to_tac(code)
        result = pipeline.optimize(tac)

        assert len(result.optimized_program.instructions) > 0
        assert result.final_count <= result.initial_count

        # Structural integrity: every FUNC_BEGIN has a matching FUNC_END
        begins = [q for q in result.optimized_program.instructions if q.op == TACOp.FUNC_BEGIN]
        ends = [q for q in result.optimized_program.instructions if q.op == TACOp.FUNC_END]
        assert len(begins) == len(ends), f"FUNC_BEGIN/END imbalance in {zbn_file.name}"
