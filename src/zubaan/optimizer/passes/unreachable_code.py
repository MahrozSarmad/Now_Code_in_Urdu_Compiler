"""Unreachable-Code Elimination Optimization Pass.

Compiler Construction Concept:
Dragon Book §9.1:
1. Dead/Unreachable Blocks:
   Removes basic blocks not reachable from function entry in the Control Flow Graph.
2. Dead Code After Unconditional Jumps/Returns:
   Instructions following an unconditional JMP or RETURN before the next LABEL can never execute.
3. Redundant Jumps:
   Jumps targeting the immediately subsequent instruction (e.g., `goto L1; L1:`) are eliminated.
4. Unused Labels:
   Labels never targeted by any branch or jump are safely stripped.
"""

from __future__ import annotations
from typing import List, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.optimizer.cfg import build_cfg_for_program, CFG
from zubaan.optimizer.basic_blocks import JUMP_OPS


class UnreachableCodeEliminationPass:
    """Eliminates unreachable instructions, unreachable blocks, and orphaned labels."""

    name = "Unreachable Code Elimination"

    def run(self, program: TACProgram) -> Tuple[TACProgram, bool]:
        changed = False

        # 1. Eliminate instructions directly following unconditional JMP or RETURN
        stage1: List[Quadruple] = []
        is_unreachable = False

        for q in program.instructions:
            if q.op in (TACOp.LABEL, TACOp.FUNC_BEGIN, TACOp.FUNC_END):
                is_unreachable = False

            if not is_unreachable:
                stage1.append(q)
            else:
                changed = True

            if q.op in (TACOp.JMP, TACOp.RETURN):
                is_unreachable = True

        # 2. Eliminate redundant jumps to the immediate next label
        stage2: List[Quadruple] = []
        for i in range(len(stage1)):
            q = stage1[i]
            if q.op == TACOp.JMP and q.result:
                # Check if next instruction is the target label
                if i + 1 < len(stage1):
                    next_q = stage1[i + 1]
                    if next_q.op == TACOp.LABEL and next_q.result == q.result:
                        changed = True
                        continue  # Drop redundant JMP
            stage2.append(q)

        # 3. Reachability analysis using CFG reachability from entry block
        cfgs = build_cfg_for_program(TACProgram(stage2))
        stage3: List[Quadruple] = []

        for fname, cfg in cfgs.items():
            if not cfg.blocks:
                continue

            entry_id = cfg.blocks[0].id
            visited: Set[int] = set()
            queue = [entry_id]

            while queue:
                curr = queue.pop(0)
                if curr not in visited:
                    visited.add(curr)
                    for succ in cfg.successors.get(curr, []):
                        if succ not in visited:
                            queue.append(succ)

            for b in cfg.blocks:
                if b.id in visited or any(q.op in (TACOp.FUNC_BEGIN, TACOp.FUNC_END) for q in b.instructions):
                    stage3.extend(b.instructions)
                else:
                    changed = True  # Entire unreachable block dropped!

        # 4. Strip unused labels
        # Collect all targeted label names
        targeted_labels: Set[str] = set()
        for q in stage3:
            if q.op in JUMP_OPS and q.result:
                targeted_labels.add(q.result)

        stage4: List[Quadruple] = []
        for q in stage3:
            if q.op == TACOp.LABEL:
                if q.result not in targeted_labels:
                    changed = True
                    continue  # Strip orphaned label
            stage4.append(q)

        return TACProgram(stage4), changed
