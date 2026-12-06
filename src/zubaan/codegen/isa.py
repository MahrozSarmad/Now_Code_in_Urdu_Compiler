"""Target Machine Instruction Set Architecture (ISA) for the Zubaan Virtual Machine.

Compiler Construction Concept:
Target Architecture Specification:
1. Register-Based Architecture:
   - 8 General-Purpose Registers: R0 - R7
     - R0: Primary accumulator and function return value register
     - R1 - R5: General-purpose compute and argument registers
     - R6 - R7: Reserved scratch/spill registers
   - Special Registers:
     - SP (Stack Pointer): Points to the top of the runtime call stack
     - FP (Frame Pointer): Points to the base of the current activation record
     - PC (Program Counter): Points to the address/index of the next instruction
     - FLAGS (Condition Register): Stores comparison flags (EQ, NE, LT, LE, GT, GE)

2. Instruction Format and Memory Layout:
   - Fixed-length or structured assembly format: OPCODE DST, SRC1, SRC2 / OPERANDS
   - Cycle cost modeling for instruction scheduling and performance auditing.
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, List, Optional, Tuple, Union


class Opcode(Enum):
    # Data Movement
    MOV = "MOV"          # MOV dst, src          (dst = src)
    LOAD = "LOAD"        # LOAD dst, [base+off]  (dst = Mem[base+off])
    STORE = "STORE"      # STORE [base+off], src (Mem[base+off] = src)
    PUSH = "PUSH"        # PUSH src              (SP -= 4; Mem[SP] = src)
    POP = "POP"          # POP dst               (dst = Mem[SP]; SP += 4)

    # Arithmetic & Logic
    ADD = "ADD"          # ADD dst, src1, src2   (dst = src1 + src2)
    SUB = "SUB"          # SUB dst, src1, src2   (dst = src1 - src2)
    MUL = "MUL"          # MUL dst, src1, src2   (dst = src1 * src2)
    DIV = "DIV"          # DIV dst, src1, src2   (dst = src1 // src2 or /)
    MOD = "MOD"          # MOD dst, src1, src2   (dst = src1 % src2)
    NEG = "NEG"          # NEG dst, src          (dst = -src)
    NOT = "NOT"          # NOT dst, src          (dst = not src)

    # Comparison & Branching
    CMP = "CMP"          # CMP src1, src2        (Set FLAGS based on src1 - src2)
    JMP = "JMP"          # JMP label             (PC = label)
    JE = "JE"            # JE label              (if EQ: PC = label)
    JNE = "JNE"          # JNE label             (if NE: PC = label)
    JL = "JL"            # JL label              (if LT: PC = label)
    JLE = "JLE"          # JLE label             (if LE: PC = label)
    JG = "JG"            # JG label              (if GT: PC = label)
    JGE = "JGE"          # JGE label             (if GE: PC = label)

    # Subroutine Calls
    CALL = "CALL"        # CALL label            (PUSH PC+1; PC = label)
    RET = "RET"          # RET                   (POP PC)

    # I/O & Memory Allocation
    IN = "IN"            # IN dst                (Read user input into dst)
    OUT = "OUT"          # OUT src               (Print src to stdout)
    ALLOC = "ALLOC"      # ALLOC dst, size       (Allocate heap memory, dst = address)
    HALT = "HALT"        # HALT                  (Halt execution)

    # Directive / Pseudo-Op
    LABEL = "LABEL"      # label:

    def __str__(self) -> str:
        return self.value


# Cycle cost lookup table for ISA instructions
CYCLE_COSTS: dict[Opcode, int] = {
    Opcode.MOV: 1,
    Opcode.LOAD: 2,
    Opcode.STORE: 2,
    Opcode.PUSH: 1,
    Opcode.POP: 1,
    Opcode.ADD: 1,
    Opcode.SUB: 1,
    Opcode.MUL: 3,
    Opcode.DIV: 5,
    Opcode.MOD: 5,
    Opcode.NEG: 1,
    Opcode.NOT: 1,
    Opcode.CMP: 1,
    Opcode.JMP: 1,
    Opcode.JE: 2,
    Opcode.JNE: 2,
    Opcode.JL: 2,
    Opcode.JLE: 2,
    Opcode.JG: 2,
    Opcode.JGE: 2,
    Opcode.CALL: 3,
    Opcode.RET: 2,
    Opcode.IN: 5,
    Opcode.OUT: 2,
    Opcode.ALLOC: 4,
    Opcode.HALT: 1,
    Opcode.LABEL: 0,
}

# Binary opcode encoding (byte)
BINARY_OPCODES: dict[Opcode, int] = {
    Opcode.MOV: 0x01,
    Opcode.LOAD: 0x02,
    Opcode.STORE: 0x03,
    Opcode.PUSH: 0x04,
    Opcode.POP: 0x05,
    Opcode.ADD: 0x10,
    Opcode.SUB: 0x11,
    Opcode.MUL: 0x12,
    Opcode.DIV: 0x13,
    Opcode.MOD: 0x14,
    Opcode.NEG: 0x15,
    Opcode.NOT: 0x16,
    Opcode.CMP: 0x20,
    Opcode.JMP: 0x21,
    Opcode.JE: 0x22,
    Opcode.JNE: 0x23,
    Opcode.JL: 0x24,
    Opcode.JLE: 0x25,
    Opcode.JG: 0x26,
    Opcode.JGE: 0x27,
    Opcode.CALL: 0x30,
    Opcode.RET: 0x31,
    Opcode.IN: 0x40,
    Opcode.OUT: 0x41,
    Opcode.ALLOC: 0x42,
    Opcode.HALT: 0xFF,
    Opcode.LABEL: 0x00,
}

# General purpose registers
GENERAL_REGISTERS = [f"R{i}" for i in range(8)]
ALLOCATABLE_REGISTERS = [f"R{i}" for i in range(1, 6)]  # R1 - R5 for variables; R0 reserved for function returns
SCRATCH_REGISTERS = ["R6", "R7"]                     # R6, R7 reserved for spilling & address calculation


@dataclass
class Instruction:
    """Represents a single target assembly instruction."""
    op: Opcode
    operands: List[str]
    comment: Optional[str] = None

    @property
    def cycles(self) -> int:
        return CYCLE_COSTS.get(self.op, 1)

    def to_assembly(self) -> str:
        """Format as human-readable assembly code with optional annotation comment."""
        if self.op == Opcode.LABEL:
            line = f"{self.operands[0]}:"
        else:
            ops_str = ", ".join(self.operands)
            line = f"    {self.op.value:<6} {ops_str}"

        if self.comment:
            line = f"{line:<36} ; {self.comment}"
        return line

    def __str__(self) -> str:
        return self.to_assembly()


def format_assembly_program(instructions: List[Instruction]) -> str:
    """Format an entire list of instructions into a clean assembly program listing."""
    lines = [
        "; ===========================================================",
        ";            ZUBAAN TARGET ASSEMBLY LISTING                  ",
        "; Architecture: 8 General Registers (R0-R7), SP, FP, PC      ",
        "; ===========================================================",
        "",
        ".text",
    ]
    for instr in instructions:
        lines.append(instr.to_assembly())
    return "\n".join(lines)
