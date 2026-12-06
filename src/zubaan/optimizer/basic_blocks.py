"""Basic block partitioning algorithm for Three-Address Code (TAC).

Compiler Construction Concept:
Dragon Book §8.4: Algorithm 8.5 (Partitioning Three-Address Code into Basic Blocks)
A basic block is a maximal sequence of consecutive three-address instructions such that:
1. Control will enter only through the first instruction of the block.
2. Control will leave only through the last instruction of the block, without halting
   or branching except possibly at the end.

Leaders are identified as follows:
1. The first instruction of the intermediate code is a leader.
2. Any instruction that is the target of a conditional or unconditional jump is a leader.
3. Any instruction that immediately follows a conditional or unconditional jump is a leader.
4. Function entry points (FUNC_BEGIN) and exit points (FUNC_END) act as block boundaries.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from zubaan.ir.tac import Quadruple, TACOp, TACProgram


JUMP_OPS = {
    TACOp.JMP,
    TACOp.IF_TRUE,
    TACOp.IF_FALSE,
    TACOp.IF_EQ,
    TACOp.IF_NE,
    TACOp.IF_LT,
    TACOp.IF_LE,
    TACOp.IF_GT,
    TACOp.IF_GE,
}

TERMINATOR_OPS = JUMP_OPS | {TACOp.RETURN}


@dataclass
class BasicBlock:
    """A maximal sequence of straight-line three-address instructions."""
    id: int
    name: str
    instructions: List[Quadruple] = field(default_factory=list)
    func_name: Optional[str] = None

    @property
    def is_empty(self) -> bool:
        return len(self.instructions) == 0

    @property
    def leader(self) -> Optional[Quadruple]:
        return self.instructions[0] if self.instructions else None

    @property
    def terminator(self) -> Optional[Quadruple]:
        return self.instructions[-1] if self.instructions else None

    @property
    def label(self) -> Optional[str]:
        """Return the label name if this block begins with a LABEL instruction."""
        if self.instructions and self.instructions[0].op == TACOp.LABEL:
            return self.instructions[0].result
        return None

    def format_block(self) -> str:
        """Pretty-print the basic block with its ID and instructions."""
        lines = [f"--- Block {self.name} ---"]
        for q in self.instructions:
            lines.append(f"    {str(q)}")
        return "\n".join(lines)


def identify_leaders(instructions: List[Quadruple]) -> Set[int]:
    """Identify leader instruction indices following Dragon Book Algorithm 8.5."""
    if not instructions:
        return set()

    leaders: Set[int] = {0}
    label_to_index: Dict[str, int] = {}

    # Map labels to their instruction indices
    for i, q in enumerate(instructions):
        if q.op == TACOp.LABEL and q.result:
            label_to_index[q.result] = i

    for i, q in enumerate(instructions):
        # Rule 2: Targets of jumps are leaders
        if q.op in JUMP_OPS and q.result:
            target_idx = label_to_index.get(q.result)
            if target_idx is not None:
                leaders.add(target_idx)

        # Rule 3: Instruction immediately following a jump or return is a leader
        if q.op in TERMINATOR_OPS:
            if i + 1 < len(instructions):
                leaders.add(i + 1)

        # Function boundaries
        if q.op == TACOp.FUNC_BEGIN:
            leaders.add(i)
        if q.op == TACOp.FUNC_END:
            leaders.add(i)
            if i + 1 < len(instructions):
                leaders.add(i + 1)

    return leaders


def split_into_basic_blocks(program: TACProgram) -> List[BasicBlock]:
    """Partition a TACProgram into a list of BasicBlock instances."""
    instructions = program.instructions
    if not instructions:
        return []

    leaders = identify_leaders(instructions)
    sorted_leaders = sorted(leaders)

    blocks: List[BasicBlock] = []
    current_func: Optional[str] = None

    for b_idx, start_idx in enumerate(sorted_leaders):
        end_idx = sorted_leaders[b_idx + 1] if b_idx + 1 < len(sorted_leaders) else len(instructions)
        block_instrs = instructions[start_idx:end_idx]

        # Track active function context
        for q in block_instrs:
            if q.op == TACOp.FUNC_BEGIN:
                current_func = q.arg1
            elif q.op == TACOp.FUNC_END:
                # Keep current_func for this block, clear for next
                pass

        block = BasicBlock(
            id=b_idx,
            name=f"B{b_idx}",
            instructions=list(block_instrs),
            func_name=current_func,
        )
        blocks.append(block)

    return blocks


def blocks_to_program(blocks: List[BasicBlock]) -> TACProgram:
    """Flatten an ordered list of BasicBlocks back into a TACProgram."""
    instructions: List[Quadruple] = []
    for b in blocks:
        instructions.extend(b.instructions)
    return TACProgram(instructions)
