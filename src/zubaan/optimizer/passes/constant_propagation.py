"""Constant Propagation Optimization Pass.

Compiler Construction Concept:
Constant propagation replaces variables whose values are known constants with the constant
literals themselves. Combined with constant folding, this simplifies complex expressions
and reduces register pressure.
Example:
  x = 10
  y = x + 5   => y = 10 + 5
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.basic_blocks import split_into_basic_blocks, BasicBlock
from zubaan.optimizer.dataflow import is_variable_name, get_instruction_def


class ConstantPropagationPass:
    """Propagates known constant values to subsequent operand uses within basic blocks."""

    name = "Constant Propagation"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        blocks = split_into_basic_blocks(program)
        changed = False
        new_blocks: List[BasicBlock] = []

        for b in blocks:
            const_map: Dict[str, str] = {}
            new_instrs: List[Quadruple] = []

            for q in b.instructions:
                # Replace uses with known constants
                new_arg1 = q.arg1
                new_arg2 = q.arg2

                if q.arg1 and q.arg1 in const_map and q.op not in (TACOp.FUNC_BEGIN, TACOp.FUNC_END, TACOp.ALLOC_ARRAY):
                    new_arg1 = const_map[q.arg1]
                    changed = True

                if q.arg2 and q.arg2 in const_map:
                    new_arg2 = const_map[q.arg2]
                    changed = True

                new_q = Quadruple(op=q.op, arg1=new_arg1, arg2=new_arg2, result=q.result)

                # Update const_map based on definition
                defined_var = get_instruction_def(new_q)
                if defined_var:
                    if new_q.op == TACOp.ASSIGN and new_q.arg1 and not is_variable_name(new_q.arg1):
                        # Assigned a literal constant
                        const_map[defined_var] = new_q.arg1
                    else:
                        # Redefined to non-constant
                        const_map.pop(defined_var, None)

                new_instrs.append(new_q)

            new_blocks.append(BasicBlock(id=b.id, name=b.name, instructions=new_instrs, func_name=b.func_name))

        # Flatten blocks
        flat_instrs: List[Quadruple] = []
        for b in new_blocks:
            flat_instrs.extend(b.instructions)

        return TACProgram(flat_instrs), changed
