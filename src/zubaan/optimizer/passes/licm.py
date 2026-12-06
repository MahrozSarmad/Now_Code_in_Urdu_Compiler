"""Loop-Invariant Code Motion (LICM) Optimization Pass.

Compiler Construction Concept:
Dragon Book §9.6:
Loop-invariant code motion detects computations inside a natural loop whose operands
do not change during loop iterations, and hoists them out of the loop body into a
pre-header before the loop header.
Example:
  dohrao (banao poora i = 0; i < 100; i = i + 1) {
      banao poora x = a * b;    # Invariant: a and b never change inside the loop
      arr[i] = x;
  }
  =>
  x = a * b;                    # Hoisted before the loop
  dohrao (banao poora i = 0; i < 100; i = i + 1) {
      arr[i] = x;
  }
"""

from __future__ import annotations
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.cfg import build_cfg_for_program, CFG
from zubaan.optimizer.dataflow import get_instruction_def, get_instruction_uses, is_variable_name
from zubaan.optimizer.basic_blocks import JUMP_OPS


HOISTABLE_OPS = {
    TACOp.ADD,
    TACOp.SUB,
    TACOp.MUL,
    TACOp.DIV,
    TACOp.MOD,
    TACOp.NEG,
    TACOp.NOT,
    TACOp.CAST,
    TACOp.ASSIGN,
}


class LoopInvariantCodeMotionPass:
    """Identifies loop-invariant instructions and hoists them before the loop header."""

    name = "Loop-Invariant Code Motion"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        cfgs = build_cfg_for_program(program)
        changed = False

        for fname, cfg in cfgs.items():
            loops = cfg.find_natural_loops()
            if not loops:
                continue

            for loop in loops:
                # Find all variables defined inside any block of the loop
                loop_defs: Set[str] = set()
                loop_instructions: List[Tuple[int, int, Quadruple]] = []  # (block_id, index_in_block, quad)

                for b_id in loop.blocks:
                    b = cfg.block_map[b_id]
                    for idx, q in enumerate(b.instructions):
                        d = get_instruction_def(q)
                        if d:
                            loop_defs.add(d)
                        loop_instructions.append((b_id, idx, q))

                # Identify invariant instructions
                invariants: List[Tuple[int, int, Quadruple]] = []
                invariant_defs: Set[str] = set()

                found_new = True
                while found_new:
                    found_new = False
                    for b_id, idx, q in loop_instructions:
                        if (b_id, idx, q) in invariants:
                            continue
                        if q.op not in HOISTABLE_OPS:
                            continue

                        defined_var = get_instruction_def(q)
                        if not defined_var:
                            continue

                        # Check operands: each operand must be either constant, or defined outside loop,
                        # or defined by an already discovered invariant instruction
                        uses = get_instruction_uses(q)
                        is_inv = True
                        for u in uses:
                            if u in loop_defs and u not in invariant_defs:
                                is_inv = False
                                break

                        if is_inv:
                            invariants.append((b_id, idx, q))
                            invariant_defs.add(defined_var)
                            found_new = True

                if invariants:
                    # Hoist: remove invariants from their original blocks and insert before header block
                    header_block = cfg.block_map[loop.header]
                    hoisted_quads = [inv[2] for inv in invariants]

                    # Remove from original blocks
                    for b_id, idx, q in invariants:
                        b = cfg.block_map[b_id]
                        if q in b.instructions:
                            b.instructions.remove(q)

                    # Insert before the loop header label (into the pre-header position)
                    insert_idx = 0
                    for h_q in reversed(hoisted_quads):
                        header_block.instructions.insert(insert_idx, h_q)

                    changed = True

        if changed:
            # Reconstruct flattened TAC
            flat_instrs: List[Quadruple] = []
            for cfg in cfgs.values():
                for b in cfg.blocks:
                    flat_instrs.extend(b.instructions)
            return TACProgram(flat_instrs), True

        return program, False
