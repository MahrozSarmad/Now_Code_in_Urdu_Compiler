"""Three-Address Code (TAC) representations: Quadruples, Triples, and Indirect Triples.

Compiler Construction Concepts:
1. Three-Address Code (TAC):
   A linearized intermediate representation where each instruction has at most one
   operator and at most three operands.
2. Quadruples:
   Records with four fields: (op, arg1, arg2, result).
   Names of temporaries and labels are explicit.
3. Triples:
   Records with three fields: (op, arg1, arg2).
   Instruction results are referenced implicitly by position index, saving space.
4. Indirect Triples:
   An array of pointers/indices into a table of triples, allowing optimization passes
   (instruction reordering, dead code elimination) without modifying the underlying triples.
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, List, Optional, Tuple


class TACOp(Enum):
    # Arithmetic & Logic
    ADD = "ADD"
    SUB = "SUB"
    MUL = "MUL"
    DIV = "DIV"
    MOD = "MOD"
    NEG = "NEG"
    NOT = "NOT"

    # Copy & Cast
    ASSIGN = "ASSIGN"
    CAST = "CAST"

    # Control Flow
    LABEL = "LABEL"
    JMP = "JMP"
    IF_TRUE = "IF_TRUE"
    IF_FALSE = "IF_FALSE"
    IF_EQ = "IF_EQ"
    IF_NE = "IF_NE"
    IF_LT = "IF_LT"
    IF_LE = "IF_LE"
    IF_GT = "IF_GT"
    IF_GE = "IF_GE"

    # Arrays
    ALLOC_ARRAY = "ALLOC_ARRAY"
    ARRAY_READ = "ARRAY_READ"
    ARRAY_WRITE = "ARRAY_WRITE"

    # Functions
    FUNC_BEGIN = "FUNC_BEGIN"
    FUNC_END = "FUNC_END"
    PARAM = "PARAM"
    CALL = "CALL"
    RETURN = "RETURN"

    # I/O
    PRINT = "PRINT"
    READ = "READ"

    def __str__(self) -> str:
        return self.value


@dataclass
class Quadruple:
    """A single TAC Quadruple: (op, arg1, arg2, result)."""
    op: TACOp
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    result: Optional[str] = None

    def __str__(self) -> str:
        if self.op == TACOp.LABEL:
            return f"{self.result}:"
        if self.op == TACOp.FUNC_BEGIN:
            return f"func begin {self.arg1}"
        if self.op == TACOp.FUNC_END:
            return f"func end {self.arg1}"
        if self.op == TACOp.ASSIGN:
            return f"{self.result} = {self.arg1}"
        if self.op in (TACOp.ADD, TACOp.SUB, TACOp.MUL, TACOp.DIV, TACOp.MOD):
            sym = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "%"}[self.op.value]
            return f"{self.result} = {self.arg1} {sym} {self.arg2}"
        if self.op == TACOp.NEG:
            return f"{self.result} = -{self.arg1}"
        if self.op == TACOp.NOT:
            return f"{self.result} = not {self.arg1}"
        if self.op == TACOp.CAST:
            return f"{self.result} = ({self.arg2}){self.arg1}"
        if self.op == TACOp.JMP:
            return f"goto {self.result}"
        if self.op == TACOp.IF_TRUE:
            return f"if {self.arg1} goto {self.result}"
        if self.op == TACOp.IF_FALSE:
            return f"ifFalse {self.arg1} goto {self.result}"
        if self.op in (TACOp.IF_EQ, TACOp.IF_NE, TACOp.IF_LT, TACOp.IF_LE, TACOp.IF_GT, TACOp.IF_GE):
            rel_sym = {
                "IF_EQ": "==", "IF_NE": "!=", "IF_LT": "<",
                "IF_LE": "<=", "IF_GT": ">", "IF_GE": ">="
            }[self.op.value]
            return f"if {self.arg1} {rel_sym} {self.arg2} goto {self.result}"
        if self.op == TACOp.ALLOC_ARRAY:
            return f"{self.result} = alloc({self.arg1}, size={self.arg2})"
        if self.op == TACOp.ARRAY_READ:
            return f"{self.result} = {self.arg1}[{self.arg2}]"
        if self.op == TACOp.ARRAY_WRITE:
            return f"{self.result}[{self.arg1}] = {self.arg2}"
        if self.op == TACOp.PARAM:
            return f"param {self.arg1}"
        if self.op == TACOp.CALL:
            if self.result:
                return f"{self.result} = call {self.arg1}, {self.arg2}"
            return f"call {self.arg1}, {self.arg2}"
        if self.op == TACOp.RETURN:
            if self.arg1 is not None:
                return f"return {self.arg1}"
            return "return"
        if self.op == TACOp.PRINT:
            return f"print {self.arg1}"
        if self.op == TACOp.READ:
            return f"read {self.result}"

        return f"{self.op.value} {self.arg1 or ''} {self.arg2 or ''} {self.result or ''}".strip()


class TACProgram:
    """Manages an ordered list of TAC instructions with multiple formatting representations."""

    def __init__(self, instructions: Optional[List[Quadruple]] = None):
        self.instructions: List[Quadruple] = instructions or []

    def add(self, quad: Quadruple) -> int:
        idx = len(self.instructions)
        self.instructions.append(quad)
        return idx

    def format_numbered_tac(self) -> str:
        """Format as numbered Three-Address Code with indentation for non-labels."""
        lines = []
        for i, q in enumerate(self.instructions):
            idx_str = f"({i:03d})"
            if q.op in (TACOp.LABEL, TACOp.FUNC_BEGIN, TACOp.FUNC_END):
                lines.append(f"{idx_str} {str(q)}")
            else:
                lines.append(f"{idx_str}     {str(q)}")
        return "\n".join(lines)

    def format_triples(self) -> str:
        """Format as Triples representation (op, arg1, arg2)."""
        headers = ("Index", "Operator", "Argument 1", "Argument 2")
        rows: List[Tuple[str, str, str, str]] = []

        # Map temporary names to triple indices where they were produced
        temp_to_idx: dict[str, str] = {}

        for i, q in enumerate(self.instructions):
            arg1_disp = temp_to_idx.get(q.arg1 or "", q.arg1 or "-")
            arg2_disp = temp_to_idx.get(q.arg2 or "", q.arg2 or "-")

            if q.result and q.result.startswith("t"):
                temp_to_idx[q.result] = f"({i})"

            rows.append((f"({i})", q.op.value, arg1_disp, arg2_disp))

        col_w = [len(h) for h in headers]
        for r in rows:
            for j, c in enumerate(r):
                col_w[j] = max(col_w[j], len(c))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        h_line = "| " + " | ".join(h.ljust(col_w[j]) for j, h in enumerate(headers)) + " |"

        res = [sep, h_line, sep]
        for r in rows:
            res.append("| " + " | ".join(c.ljust(col_w[j]) for j, c in enumerate(r)) + " |")
        res.append(sep)
        return "\n".join(res)

    def format_indirect_triples(self) -> str:
        """Format as Indirect Triples (Pointer Table + Triple Table)."""
        lines = ["=== Indirect Triples Representation ===", "Pointer Table:"]
        headers = ("Pointer", "Triple Target")
        rows = [(f"[{p}]", f"({p})") for p in range(len(self.instructions))]

        col_w = [len(h) for h in headers]
        for r in rows:
            for j, c in enumerate(r):
                col_w[j] = max(col_w[j], len(c))
        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        lines.append(sep)
        lines.append("| " + " | ".join(h.ljust(col_w[j]) for j, h in enumerate(headers)) + " |")
        lines.append(sep)
        for r in rows[:10]:  # preview first 10
            lines.append("| " + " | ".join(c.ljust(col_w[j]) for j, c in enumerate(r)) + " |")
        if len(rows) > 10:
            lines.append(f"| ... ({len(rows) - 10} more pointers) ... |")
        lines.append(sep)

        lines.append("\nTriple Array (Identical to Triples):")
        lines.append(self.format_triples())
        return "\n".join(lines)
