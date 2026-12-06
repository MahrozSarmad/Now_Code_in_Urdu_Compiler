"""Algebraic Simplification and Strength Reduction Optimization Pass.

Compiler Construction Concept:
Dragon Book §9.1:
Applies algebraic identities to simplify arithmetic operations or replace expensive
operations with cheaper equivalents (strength reduction).
Examples:
  x + 0 => x,  0 + x => x
  x - 0 => x
  x * 1 => x,  1 * x => x
  x / 1 => x
  x * 0 => 0,  0 * x => 0
  x - x => 0
  x * 2 => x + x,  2 * x => x + x   (strength reduction: multiplication -> addition)
"""

from __future__ import annotations
from typing import Optional, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.passes.constant_folding import parse_constant


class AlgebraicSimplificationPass:
    """Simplifies arithmetic expressions via algebraic identities and strength reduction."""

    name = "Algebraic Simplification"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        new_instructions = []
        changed = False

        for q in program.instructions:
            # 1. Addition identities: x + 0 => x, 0 + x => x
            if q.op == TACOp.ADD:
                c1 = parse_constant(q.arg1)
                c2 = parse_constant(q.arg2)
                if c1 == 0:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg2, result=q.result))
                    changed = True
                    continue
                elif c2 == 0:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg1, result=q.result))
                    changed = True
                    continue

            # 2. Subtraction identities: x - 0 => x, x - x => 0
            elif q.op == TACOp.SUB:
                c2 = parse_constant(q.arg2)
                if c2 == 0:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg1, result=q.result))
                    changed = True
                    continue
                elif q.arg1 == q.arg2 and q.arg1 is not None:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1="0", result=q.result))
                    changed = True
                    continue

            # 3. Multiplication identities & strength reduction:
            #    x * 0 => 0, 0 * x => 0
            #    x * 1 => x, 1 * x => x
            #    x * 2 => x + x, 2 * x => x + x (strength reduction)
            elif q.op == TACOp.MUL:
                c1 = parse_constant(q.arg1)
                c2 = parse_constant(q.arg2)
                if c1 == 0 or c2 == 0:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1="0", result=q.result))
                    changed = True
                    continue
                elif c1 == 1:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg2, result=q.result))
                    changed = True
                    continue
                elif c2 == 1:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg1, result=q.result))
                    changed = True
                    continue
                elif c2 == 2 and q.arg1:
                    # Strength reduction: x * 2 => x + x
                    new_instructions.append(
                        Quadruple(op=TACOp.ADD, arg1=q.arg1, arg2=q.arg1, result=q.result)
                    )
                    changed = True
                    continue
                elif c1 == 2 and q.arg2:
                    # Strength reduction: 2 * x => x + x
                    new_instructions.append(
                        Quadruple(op=TACOp.ADD, arg1=q.arg2, arg2=q.arg2, result=q.result)
                    )
                    changed = True
                    continue

            # 4. Division identities: x / 1 => x, 0 / x => 0 (for non-zero x)
            elif q.op == TACOp.DIV:
                c1 = parse_constant(q.arg1)
                c2 = parse_constant(q.arg2)
                if c2 == 1:
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1=q.arg1, result=q.result))
                    changed = True
                    continue
                elif c1 == 0 and (c2 is None or c2 != 0):
                    new_instructions.append(Quadruple(op=TACOp.ASSIGN, arg1="0", result=q.result))
                    changed = True
                    continue

            new_instructions.append(q)

        return TACProgram(new_instructions), changed
