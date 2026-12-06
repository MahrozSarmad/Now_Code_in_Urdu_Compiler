"""Linear Scan Register Allocator with Stack Spilling.

Compiler Construction Concept:
Poletto & Sarkar (ACM TOPLAS 1999): "Linear Scan Register Allocation"
Graph-coloring register allocation is O(n^2) or NP-complete. Linear scan provides
O(n log n) allocation by:
1. Computing live intervals [start, end] for all variables and compiler temporaries.
2. Sorting intervals in order of increasing start position.
3. Linear scanning through intervals:
   - Expiring dead intervals whose end point < current start point (freeing physical registers).
   - Allocating an available physical register (R0 - R5).
   - If all registers are exhausted, spilling the interval with the furthest end point
     to the function's stack activation frame [FP - offset].
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp
from zubaan.codegen.isa import ALLOCATABLE_REGISTERS, SCRATCH_REGISTERS
from zubaan.optimizer.dataflow import get_instruction_def, get_instruction_uses, is_variable_name


@dataclass
class LiveInterval:
    """Represents the range of instruction indices where a variable is live."""
    var: str
    start: int
    end: int
    reg: Optional[str] = None          # e.g., "R0", "R1", etc.
    stack_offset: Optional[int] = None # e.g., 4, 8, 12 ([FP - offset])

    @property
    def is_spilled(self) -> bool:
        return self.stack_offset is not None

    @property
    def location_str(self) -> str:
        if self.reg:
            return self.reg
        if self.stack_offset is not None:
            return f"[FP - {self.stack_offset}]"
        return "unallocated"


@dataclass
class AllocationResult:
    """The result of register allocation for a function."""
    func_name: str
    intervals: List[LiveInterval]
    var_locations: Dict[str, str]       # var -> "R0" or "[FP - 4]"
    frame_size: int                     # total stack bytes allocated for spills
    spill_count: int

    def get_location(self, var: str) -> Optional[str]:
        return self.var_locations.get(var)

    def format_table(self) -> str:
        """Pretty-print the live intervals and allocation mapping as an ASCII table."""
        headers = ("Variable", "Live Range", "Length", "Allocated Location", "Status")
        rows = []
        for inv in sorted(self.intervals, key=lambda x: x.start):
            status = "Spilled" if inv.is_spilled else "Register"
            rows.append((
                inv.var,
                f"[{inv.start:02d}, {inv.end:02d}]",
                str(inv.end - inv.start + 1),
                inv.location_str,
                status,
            ))

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, c in enumerate(row):
                col_w[i] = max(col_w[i], len(c))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        h_line = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        lines = [
            f"\n=== Register Allocation: Function '{self.func_name}' ===",
            f"Allocatable Registers: {', '.join(ALLOCATABLE_REGISTERS)}",
            f"Scratch Registers:     {', '.join(SCRATCH_REGISTERS)}",
            f"Spilled Variables:     {self.spill_count}",
            f"Stack Frame Space:     {self.frame_size} bytes",
            sep,
            h_line,
            sep,
        ]
        for row in rows:
            lines.append("| " + " | ".join(c.ljust(col_w[i]) for i, c in enumerate(row)) + " |")
        lines.append(sep)
        return "\n".join(lines)


class LinearScanRegisterAllocator:
    """Linear scan allocator operating on a function's TAC instruction sequence."""

    def __init__(self, available_registers: Optional[List[str]] = None):
        self.available_regs = list(available_registers or ALLOCATABLE_REGISTERS)

    def allocate(self, func_name: str, instructions: List[Quadruple]) -> AllocationResult:
        # Step 1: Compute live intervals
        intervals_map: Dict[str, Tuple[int, int]] = {}

        for idx, q in enumerate(instructions):
            defined = get_instruction_def(q)
            if defined and is_variable_name(defined):
                if defined not in intervals_map:
                    intervals_map[defined] = (idx, idx)
                else:
                    s, e = intervals_map[defined]
                    intervals_map[defined] = (s, max(e, idx))

            uses = get_instruction_uses(q)
            for u in uses:
                if is_variable_name(u):
                    if u not in intervals_map:
                        intervals_map[u] = (idx, idx)
                    else:
                        s, e = intervals_map[u]
                        intervals_map[u] = (min(s, idx), max(e, idx))

        # Loop live-range extension:
        # For backward jumps (loop back-edges), extend the interval of all variables
        # referenced in the loop to the loop tail index.
        label_positions: Dict[str, int] = {}
        for idx, q in enumerate(instructions):
            if q.op == TACOp.LABEL and q.result:
                label_positions[q.result] = idx

        for idx, q in enumerate(instructions):
            if q.op in (
                TACOp.JMP, TACOp.IF_TRUE, TACOp.IF_FALSE,
                TACOp.IF_EQ, TACOp.IF_NE, TACOp.IF_LT,
                TACOp.IF_LE, TACOp.IF_GT, TACOp.IF_GE
            ) and q.result:
                target_idx = label_positions.get(q.result)
                if target_idx is not None and target_idx < idx:
                    # Backward jump (loop back-edge from idx to target_idx)
                    for var, (s, e) in list(intervals_map.items()):
                        if s <= idx and e >= target_idx:
                            intervals_map[var] = (s, max(e, idx))

        intervals: List[LiveInterval] = [
            LiveInterval(var=var, start=s, end=e)
            for var, (s, e) in intervals_map.items()
        ]

        # Step 2: Sort intervals by start point
        intervals.sort(key=lambda x: x.start)

        # Collect CALL instruction indices to protect variables live across calls
        call_indices = {idx for idx, q in enumerate(instructions) if q.op == TACOp.CALL}

        # Step 3: Linear scan allocation
        active: List[LiveInterval] = []
        free_regs: List[str] = list(self.available_regs)
        next_stack_offset = 4
        spill_count = 0

        for inv in intervals:
            # Check if variable is live across any function call
            if any(inv.start < c_idx <= inv.end for c_idx in call_indices):
                # Spilled to stack frame to prevent callee register clobbering
                inv.stack_offset = next_stack_offset
                next_stack_offset += 4
                spill_count += 1
                continue

            # Expire old intervals
            still_active: List[LiveInterval] = []
            for act in active:
                if act.end < inv.start:
                    if act.reg:
                        free_regs.append(act.reg)
                else:
                    still_active.append(act)
            active = still_active

            # Allocate or spill
            if free_regs:
                free_regs.sort()  # deterministic allocation: prefer lower-indexed registers (R0, R1, ...)
                chosen_reg = free_regs.pop(0)
                inv.reg = chosen_reg
                active.append(inv)
                active.sort(key=lambda x: x.end)
            else:
                # Spill: pick the interval in active that ends furthest in the future
                active.sort(key=lambda x: x.end)
                spill_candidate = active[-1] if active else None

                if spill_candidate and spill_candidate.end > inv.end:
                    # Evict spill_candidate to stack, give its register to inv
                    inv.reg = spill_candidate.reg
                    spill_candidate.reg = None
                    spill_candidate.stack_offset = next_stack_offset
                    next_stack_offset += 4
                    spill_count += 1

                    active.remove(spill_candidate)
                    active.append(inv)
                    active.sort(key=lambda x: x.end)
                else:
                    # Spill the current interval itself
                    inv.stack_offset = next_stack_offset
                    next_stack_offset += 4
                    spill_count += 1

        var_locations: Dict[str, str] = {inv.var: inv.location_str for inv in intervals}
        frame_size = next_stack_offset - 4

        return AllocationResult(
            func_name=func_name,
            intervals=intervals,
            var_locations=var_locations,
            frame_size=max(0, frame_size),
            spill_count=spill_count,
        )
