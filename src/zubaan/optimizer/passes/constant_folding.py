"""Constant Folding Optimization Pass.

Compiler Construction Concept:
Constant folding evaluates operations on compile-time constants at translation time
rather than deferring computation to runtime execution.
Examples:
  t0 = 2 + 3       => t0 = 5
  t1 = 4 * 10      => t1 = 40
  if 5 > 2 goto L1 => goto L1
  if 2 > 5 goto L1 => (removed)
"""

from __future__ import annotations
from typing import Optional, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram


def parse_constant(val: Optional[str]) -> Optional[int | float]:
    """Parse string representation of integer or float constant; return None if not a literal."""
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        return None


def format_constant(val: int | float) -> str:
    """Format evaluated constant back into canonical TAC literal string."""
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(round(val, 6))
    return str(val)


class ConstantFoldingPass:
    """Evaluates operations with constant operands at compile time."""

    name = "Constant Folding"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        new_instructions = []
        changed = False

        for q in program.instructions:
            # 1. Unary Operations
            if q.op == TACOp.NEG:
                c1 = parse_constant(q.arg1)
                if c1 is not None:
                    new_val = -c1
                    new_instructions.append(
                        Quadruple(op=TACOp.ASSIGN, arg1=format_constant(new_val), result=q.result)
                    )
                    changed = True
                    continue

            elif q.op == TACOp.NOT:
                c1 = parse_constant(q.arg1)
                if c1 is not None:
                    new_val = 0 if c1 != 0 else 1
                    new_instructions.append(
                        Quadruple(op=TACOp.ASSIGN, arg1=str(new_val), result=q.result)
                    )
                    changed = True
                    continue

            # 2. Binary Arithmetic Operations
            elif q.op in (TACOp.ADD, TACOp.SUB, TACOp.MUL, TACOp.DIV, TACOp.MOD):
                c1 = parse_constant(q.arg1)
                c2 = parse_constant(q.arg2)
                if c1 is not None and c2 is not None:
                    res_val: Optional[int | float] = None
                    if q.op == TACOp.ADD:
                        res_val = c1 + c2
                    elif q.op == TACOp.SUB:
                        res_val = c1 - c2
                    elif q.op == TACOp.MUL:
                        res_val = c1 * c2
                    elif q.op == TACOp.DIV:
                        if c2 != 0:
                            if isinstance(c1, int) and isinstance(c2, int):
                                res_val = c1 // c2
                            else:
                                res_val = c1 / c2
                    elif q.op == TACOp.MOD:
                        if c2 != 0 and isinstance(c1, int) and isinstance(c2, int):
                            res_val = c1 % c2

                    if res_val is not None:
                        new_instructions.append(
                            Quadruple(op=TACOp.ASSIGN, arg1=format_constant(res_val), result=q.result)
                        )
                        changed = True
                        continue

            # 3. Cast Folding
            elif q.op == TACOp.CAST:
                c1 = parse_constant(q.arg1)
                if c1 is not None:
                    if q.arg2 == "poora":
                        new_val = int(c1)
                    elif q.arg2 == "asharia":
                        new_val = float(c1)
                    else:
                        new_val = c1
                    new_instructions.append(
                        Quadruple(op=TACOp.ASSIGN, arg1=format_constant(new_val), result=q.result)
                    )
                    changed = True
                    continue

            # 4. Conditional Jump Folding
            elif q.op in (TACOp.IF_EQ, TACOp.IF_NE, TACOp.IF_LT, TACOp.IF_LE, TACOp.IF_GT, TACOp.IF_GE):
                c1 = parse_constant(q.arg1)
                c2 = parse_constant(q.arg2)
                if c1 is not None and c2 is not None:
                    cond_met = False
                    if q.op == TACOp.IF_EQ:
                        cond_met = (c1 == c2)
                    elif q.op == TACOp.IF_NE:
                        cond_met = (c1 != c2)
                    elif q.op == TACOp.IF_LT:
                        cond_met = (c1 < c2)
                    elif q.op == TACOp.IF_LE:
                        cond_met = (c1 <= c2)
                    elif q.op == TACOp.IF_GT:
                        cond_met = (c1 > c2)
                    elif q.op == TACOp.IF_GE:
                        cond_met = (c1 >= c2)

                    if cond_met:
                        # Unconditional jump to destination
                        new_instructions.append(Quadruple(op=TACOp.JMP, result=q.result))
                    # If not met, drop instruction (fallthrough)
                    changed = True
                    continue

            elif q.op == TACOp.IF_TRUE:
                c1 = parse_constant(q.arg1)
                if c1 is not None:
                    if c1 != 0:
                        new_instructions.append(Quadruple(op=TACOp.JMP, result=q.result))
                    changed = True
                    continue

            elif q.op == TACOp.IF_FALSE:
                c1 = parse_constant(q.arg1)
                if c1 is not None:
                    if c1 == 0:
                        new_instructions.append(Quadruple(op=TACOp.JMP, result=q.result))
                    changed = True
                    continue

            new_instructions.append(q)

        return TACProgram(new_instructions), changed
