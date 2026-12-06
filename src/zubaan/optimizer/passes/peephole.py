"""Peephole Optimization Pass.

Compiler Construction Concept:
Dragon Book §8.7:
Peephole optimization examines a sliding window of instructions and replaces redundant
or sub-optimal instruction sequences with faster, shorter equivalents.
Techniques:
1. Redundant copies:
   x = y
   y = x   => (second instruction dropped)
2. Redundant jumps:
   goto L1
   L1:     => (goto dropped)
3. Jump over jump elimination (condition inversion):
   if x < y goto L1
   goto L2
   L1:     => if x >= y goto L2; L1:
4. Consecutive duplicate labels:
   L1:
   L2:     => replace all jumps to L2 with L1, drop L2
"""

from __future__ import annotations
from typing import Dict, List, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.basic_blocks import JUMP_OPS


INVERSE_REL_OPS = {
    TACOp.IF_EQ: TACOp.IF_NE,
    TACOp.IF_NE: TACOp.IF_EQ,
    TACOp.IF_LT: TACOp.IF_GE,
    TACOp.IF_LE: TACOp.IF_GT,
    TACOp.IF_GT: TACOp.IF_LE,
    TACOp.IF_GE: TACOp.IF_LT,
}


class PeepholeOptimizationPass:
    """Applies sliding-window patterns across instruction sequences."""

    name = "Peephole Optimization"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        instructions = list(program.instructions)
        changed = False

        # Pattern 1: Redundant Jump over Jump
        # if cond goto L1
        # goto L2
        # L1:
        # => if inverted_cond goto L2; L1:
        i = 0
        while i < len(instructions) - 2:
            q0 = instructions[i]
            q1 = instructions[i + 1]
            q2 = instructions[i + 2]

            if q0.op in INVERSE_REL_OPS and q1.op == TACOp.JMP and q2.op == TACOp.LABEL:
                if q0.result == q2.result:
                    # Invert q0 condition to target q1's destination (L2)
                    inv_op = INVERSE_REL_OPS[q0.op]
                    instructions[i] = Quadruple(op=inv_op, arg1=q0.arg1, arg2=q0.arg2, result=q1.result)
                    # Delete the unconditional jump q1
                    instructions.pop(i + 1)
                    changed = True
                    continue
            i += 1

        # Pattern 2: Redundant jump to immediate next label
        # goto L1
        # L1:
        i = 0
        while i < len(instructions) - 1:
            q0 = instructions[i]
            q1 = instructions[i + 1]
            if q0.op == TACOp.JMP and q1.op == TACOp.LABEL and q0.result == q1.result:
                instructions.pop(i)
                changed = True
                continue
            i += 1

        # Pattern 3: Redundant back-to-back copy: x = y; y = x
        i = 0
        while i < len(instructions) - 1:
            q0 = instructions[i]
            q1 = instructions[i + 1]
            if (
                q0.op == TACOp.ASSIGN
                and q1.op == TACOp.ASSIGN
                and q0.result == q1.arg1
                and q0.arg1 == q1.result
            ):
                instructions.pop(i + 1)
                changed = True
                continue
            i += 1

        return TACProgram(instructions), changed
