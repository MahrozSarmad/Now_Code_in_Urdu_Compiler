"""Dead-Code Elimination (DCE) Optimization Pass.

Compiler Construction Concept:
Dragon Book §9.1:
Dead-code elimination removes instructions whose results are never subsequently used,
or instructions that produce no observable side effects (such as self-copies x = x).
This pass uses backward Live-Variable Analysis across each function's CFG to detect
and purge dead definitions.
"""

from __future__ import annotations
from typing import List, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.cfg import build_cfg_for_program, CFG
from zubaan.optimizer.dataflow import LiveVariablesAnalysis, get_instruction_def, get_instruction_uses, is_variable_name


SIDE_EFFECT_OPS = {
    TACOp.LABEL,
    TACOp.JMP,
    TACOp.IF_TRUE,
    TACOp.IF_FALSE,
    TACOp.IF_EQ,
    TACOp.IF_NE,
    TACOp.IF_LT,
    TACOp.IF_LE,
    TACOp.IF_GT,
    TACOp.IF_GE,
    TACOp.FUNC_BEGIN,
    TACOp.FUNC_END,
    TACOp.PARAM,
    TACOp.CALL,
    TACOp.RETURN,
    TACOp.PRINT,
    TACOp.READ,
    TACOp.ARRAY_WRITE,
    TACOp.ALLOC_ARRAY,
}


class DeadCodeEliminationPass:
    """Removes dead instructions and unused variable/temporary definitions via liveness analysis."""

    name = "Dead Code Elimination"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        # First, eliminate trivial self-copies: x = x
        changed = False
        non_trivial_instrs = []
        for q in program.instructions:
            if q.op == TACOp.ASSIGN and q.arg1 == q.result and is_variable_name(q.result):
                changed = True
                continue
            non_trivial_instrs.append(q)

        curr_prog = TACProgram(non_trivial_instrs)
        cfgs = build_cfg_for_program(curr_prog)

        optimized_instructions: List[Quadruple] = []

        for fname, cfg in cfgs.items():
            lva = LiveVariablesAnalysis(cfg)
            func_instrs: List[Quadruple] = []

            for b in cfg.blocks:
                live: Set[str] = set(lva.out_live[b.id])
                surviving_block_instrs: List[Quadruple] = []

                # Walk backwards through basic block
                for q in reversed(b.instructions):
                    d = get_instruction_def(q)

                    # An instruction is dead if it defines a variable not in 'live' and has no side effects
                    if d is not None and q.op not in SIDE_EFFECT_OPS:
                        if d not in live:
                            changed = True
                            continue  # Dead code eliminated!

                    # Keep instruction and update liveness
                    surviving_block_instrs.append(q)

                    if d is not None:
                        live.discard(d)

                    uses = get_instruction_uses(q)
                    for u in uses:
                        live.add(u)

                func_instrs.extend(reversed(surviving_block_instrs))

            optimized_instructions.extend(func_instrs)

        return TACProgram(optimized_instructions), changed
