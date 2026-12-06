"""Optimizer pipeline orchestrating passes to fixed-point convergence with diff reporting.

Compiler Construction Concepts:
1. Iterative Optimization Pipeline:
   Optimization passes exhibit synergistic relationships (e.g., constant propagation enables
   constant folding, which enables unreachable code elimination, which enables dead code elimination).
   Running passes in an iterative loop until no pass produces modifications ensures fixed-point convergence.
2. Optimization Auditing & Diffs:
   Tracks before/after intermediate representations using unified diffs and tabulated instruction
   elimination statistics for academic inspection and viva demonstrations.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import difflib
from typing import List, Tuple

from zubaan.ir.tac import TACProgram
from zubaan.optimizer.passes.constant_folding import ConstantFoldingPass
from zubaan.optimizer.passes.constant_propagation import ConstantPropagationPass
from zubaan.optimizer.passes.copy_propagation import CopyPropagationPass
from zubaan.optimizer.passes.cse import LocalCSEPass
from zubaan.optimizer.passes.algebraic import AlgebraicSimplificationPass
from zubaan.optimizer.passes.dead_code import DeadCodeEliminationPass
from zubaan.optimizer.passes.unreachable_code import UnreachableCodeEliminationPass
from zubaan.optimizer.passes.licm import LoopInvariantCodeMotionPass
from zubaan.optimizer.passes.induction_variables import InductionVariableOptimizationPass
from zubaan.optimizer.passes.peephole import PeepholeOptimizationPass


@dataclass
class PassReport:
    """Detailed audit of a single optimization pass execution."""
    pass_name: str
    iteration: int
    before_count: int
    after_count: int
    instructions_removed: int
    diff_str: str


@dataclass
class OptimizerResult:
    """Final result of the optimization pipeline."""
    initial_program: TACProgram
    optimized_program: TACProgram
    initial_count: int
    final_count: int
    iterations: int
    reports: List[PassReport] = field(default_factory=list)

    def format_diffs(self) -> str:
        """Format before/after diffs for every pass that made changes."""
        if not self.reports:
            return "No optimizations made changes to the code.\n"

        lines = ["\n=======================================================",
                 "          OPTIMIZATION PASS-BY-PASS DIFFS             ",
                 "======================================================="]

        for r in self.reports:
            lines.append(f"\n[Iteration {r.iteration}] {r.pass_name}")
            lines.append(f"Instructions: {r.before_count} -> {r.after_count} (Delta: {r.instructions_removed:+d})")
            lines.append("-" * 55)
            lines.append(r.diff_str)

        return "\n".join(lines)

    def format_summary_table(self) -> str:
        """Format an ASCII table summarizing all applied optimizations."""
        headers = ("Iteration", "Pass Name", "Before", "After", "Removed")
        rows = []

        pass_totals: dict[str, int] = {}
        for r in self.reports:
            pass_totals[r.pass_name] = pass_totals.get(r.pass_name, 0) + r.instructions_removed
            rows.append((
                str(r.iteration),
                r.pass_name,
                str(r.before_count),
                str(r.after_count),
                str(r.instructions_removed),
            ))

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, c in enumerate(row):
                col_w[i] = max(col_w[i], len(c))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        h_line = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        res = [
            "\n=== Optimization Pipeline Summary ===",
            f"Initial Instructions: {self.initial_count}",
            f"Final Instructions:   {self.final_count}",
            f"Total Reduction:      {self.initial_count - self.final_count} ({(self.initial_count - self.final_count) / max(self.initial_count, 1) * 100:.1f}%)",
            f"Iterations to Convergence: {self.iterations}",
            sep,
            h_line,
            sep,
        ]
        for row in rows:
            res.append("| " + " | ".join(c.ljust(col_w[i]) for i, c in enumerate(row)) + " |")
        res.append(sep)

        return "\n".join(res)


class OptimizerPipeline:
    """Coordinates optimization passes and drives them to a fixed point."""

    def __init__(self, max_iterations: int = 10):
        self.max_iterations = max_iterations
        self.passes = [
            ConstantPropagationPass(),
            ConstantFoldingPass(),
            AlgebraicSimplificationPass(),
            LocalCSEPass(),
            CopyPropagationPass(),
            DeadCodeEliminationPass(),
            LoopInvariantCodeMotionPass(),
            InductionVariableOptimizationPass(),
            PeepholeOptimizationPass(),
            UnreachableCodeEliminationPass(),
        ]

    def optimize(self, program: TACProgram) -> OptimizerResult:
        current_program = program
        initial_count = len(program.instructions)
        reports: List[PassReport] = []

        iteration = 0
        while iteration < self.max_iterations:
            iteration += 1
            iteration_changed = False

            for p in self.passes:
                before_tac = current_program.format_numbered_tac()
                before_count = len(current_program.instructions)

                next_program, pass_changed = p.run(current_program)

                if pass_changed or len(next_program.instructions) != before_count:
                    after_tac = next_program.format_numbered_tac()
                    after_count = len(next_program.instructions)

                    diff_lines = list(difflib.unified_diff(
                        before_tac.splitlines(keepends=True),
                        after_tac.splitlines(keepends=True),
                        fromfile=f"before_{p.name.lower().replace(' ', '_')}",
                        tofile=f"after_{p.name.lower().replace(' ', '_')}",
                    ))
                    diff_str = "".join(diff_lines).strip()

                    reports.append(PassReport(
                        pass_name=p.name,
                        iteration=iteration,
                        before_count=before_count,
                        after_count=after_count,
                        instructions_removed=before_count - after_count,
                        diff_str=diff_str if diff_str else "(instruction contents modified without length change)",
                    ))

                    current_program = next_program
                    iteration_changed = True

            if not iteration_changed:
                # Fixed point reached!
                break

        return OptimizerResult(
            initial_program=program,
            optimized_program=current_program,
            initial_count=initial_count,
            final_count=len(current_program.instructions),
            iterations=iteration,
            reports=reports,
        )
