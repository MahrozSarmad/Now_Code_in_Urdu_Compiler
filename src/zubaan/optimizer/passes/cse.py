"""Common Subexpression Elimination (CSE) via DAG Value Numbering per Basic Block.

Compiler Construction Concept:
Dragon Book §8.5 & §9.1:
Within a basic block, if an expression (op, arg1, arg2) is evaluated and its operands
have not been modified since a previous identical evaluation that stored the result in `t_prev`,
the second evaluation can be eliminated and replaced by a simple copy `t_curr = t_prev`.
Subsequent copy propagation and dead code elimination then cleanly collapse the temporaries.
Example:
  t0 = a + b
  ...
  t1 = a + b   => t1 = t0
"""

from __future__ import annotations
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.basic_blocks import split_into_basic_blocks, BasicBlock
from zubaan.optimizer.dataflow import get_instruction_def, is_variable_name


COMMUTATIVE_OPS = {TACOp.ADD, TACOp.MUL, TACOp.IF_EQ, TACOp.IF_NE}


class LocalCSEPass:
    """Eliminates redundant common subexpressions within each basic block using DAG value numbering."""

    name = "Common Subexpression Elimination"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        blocks = split_into_basic_blocks(program)
        changed = False
        new_blocks: List[BasicBlock] = []

        for b in blocks:
            # Map expression tuple (op, arg1, arg2) -> result temporary/var
            expr_table: Dict[Tuple[str, str, Optional[str]], str] = {}
            new_instrs: List[Quadruple] = []

            for q in b.instructions:
                # Check if instruction is a pure binary or unary computation
                is_computational = q.op in (
                    TACOp.ADD,
                    TACOp.SUB,
                    TACOp.MUL,
                    TACOp.DIV,
                    TACOp.MOD,
                    TACOp.NEG,
                    TACOp.NOT,
                    TACOp.CAST,
                    TACOp.ARRAY_READ,
                )

                if is_computational and q.arg1 and q.result:
                    a1 = q.arg1
                    a2 = q.arg2
                    if q.op in COMMUTATIVE_OPS and a2 and a1 > a2:
                        a1, a2 = a2, a1

                    key = (q.op.value, a1, a2)

                    if key in expr_table:
                        prev_res = expr_table[key]
                        # Replace with copy assignment: result = prev_res
                        new_instrs.append(Quadruple(op=TACOp.ASSIGN, arg1=prev_res, result=q.result))
                        changed = True
                        continue
                    else:
                        expr_table[key] = q.result

                # Invalidate expressions containing variables that get modified
                defined_var = get_instruction_def(q)
                if defined_var:
                    keys_to_remove = [
                        k for k in expr_table.keys()
                        if k[1] == defined_var or k[2] == defined_var
                    ]
                    for k in keys_to_remove:
                        del expr_table[k]

                # If an array write occurs, invalidate all array reads
                if q.op == TACOp.ARRAY_WRITE:
                    keys_to_remove = [k for k in expr_table.keys() if k[0] == TACOp.ARRAY_READ.value]
                    for k in keys_to_remove:
                        del expr_table[k]

                # If a function call occurs, invalidate all array reads and memory
                if q.op == TACOp.CALL:
                    keys_to_remove = [k for k in expr_table.keys() if k[0] == TACOp.ARRAY_READ.value]
                    for k in keys_to_remove:
                        del expr_table[k]

                new_instrs.append(q)

            new_blocks.append(BasicBlock(id=b.id, name=b.name, instructions=new_instrs, func_name=b.func_name))

        flat_instrs: List[Quadruple] = []
        for b in new_blocks:
            flat_instrs.extend(b.instructions)

        return TACProgram(flat_instrs), changed
