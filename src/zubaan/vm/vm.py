"""Zubaan Virtual Machine (VM) Runtime.

Compiler Construction Concept:
Register-Based Bytecode / Assembly Virtual Machine Execution Engine:
1. Architectural State:
   - Registers: R0 - R7, SP, FP, PC
   - Condition Flags: CMP_RESULT (LT: -1, EQ: 0, GT: 1)
   - Address Space:
     - Stack: Starts at 0x10000 (64KB), grows downwards
     - Heap: Starts at 0x20000 (128KB), grows upwards via ALLOC
2. Instruction Cycle:
   - Fetch: Instruction at PC
   - Decode: Opcode and operands
   - Execute: Register updates, memory loads/stores, arithmetic, branching, I/O
   - Advance: PC increment (unless branch taken)
3. Debugging & Instrumentation:
   - Instruction counting, cycle cost accounting
   - `--trace` execution stepper printing register and memory states per cycle.
"""

from __future__ import annotations
import io
import re
import sys
from typing import Any, Dict, List, Optional, TextIO, Tuple, Union

from zubaan.codegen.isa import Instruction, Opcode, CYCLE_COSTS


class VMError(Exception):
    """Raised when VM encounters a runtime fault."""
    pass


class ZubaanVM:
    """Executes target Zubaan assembly instructions in an emulated register machine."""

    def __init__(
        self,
        instructions: List[Instruction],
        stdin: Optional[TextIO] = None,
        stdout: Optional[TextIO] = None,
        trace: bool = False,
        max_instructions: int = 1_000_000,
    ):
        self.instructions: List[Instruction] = instructions
        self.stdin: TextIO = stdin or sys.stdin
        self.stdout: TextIO = stdout or sys.stdout
        self.trace: bool = trace
        self.max_instructions: int = max_instructions

        # Registers
        self.registers: Dict[str, Any] = {f"R{i}": 0 for i in range(8)}
        self.sp: int = 0x10000   # Stack Pointer (64KB)
        self.fp: int = 0x10000   # Frame Pointer
        self.pc: int = 0         # Program Counter
        self.cmp_result: int = 0 # -1: LT, 0: EQ, 1: GT

        # Memory (Unified Address Space: Stack + Heap)
        self.memory: Dict[int, Any] = {}
        self.heap_ptr: int = 0x20000  # Heap grows upwards from 128KB

        # Execution Statistics
        self.instruction_count: int = 0
        self.cycle_count: int = 0
        self.halted: bool = False

        # Build Label Address Map
        self.label_map: Dict[str, int] = {}
        for idx, instr in enumerate(self.instructions):
            if instr.op == Opcode.LABEL and instr.operands:
                self.label_map[instr.operands[0]] = idx

        if "_start" in self.label_map:
            self.pc = self.label_map["_start"]
        else:
            self.pc = 0

    def reset(self) -> None:
        """Reset architectural state to initial values."""
        self.registers = {f"R{i}": 0 for i in range(8)}
        self.sp = 0x10000
        self.fp = 0x10000
        self.pc = self.label_map.get("_start", 0)
        self.cmp_result = 0
        self.memory = {}
        self.heap_ptr = 0x20000
        self.instruction_count = 0
        self.cycle_count = 0
        self.halted = False

    def step(self) -> Optional[Dict[str, Any]]:
        """Execute a single instruction and return execution state snapshot."""
        if not (0 <= self.pc < len(self.instructions)) or self.halted:
            return None

        if self.instruction_count >= self.max_instructions:
            raise VMError(f"Execution limit exceeded ({self.max_instructions} instructions). Potential infinite loop.")

        instr = self.instructions[self.pc]
        current_pc = self.pc
        self.instruction_count += 1
        self.cycle_count += instr.cycles

        if self.trace:
            self._dump_trace(instr)

        self.pc += 1
        self._step(instr, current_pc)

        stack_view: Dict[str, Any] = {}
        lower_bound = max(0, min(self.sp - 8, self.fp - 16))
        upper_bound = max(0x10004, self.fp + 16)
        for addr in range(lower_bound, upper_bound, 4):
            if addr in self.memory:
                stack_view[f"0x{addr:04X}"] = self.memory[addr]

        return {
            "step": self.instruction_count,
            "pc": current_pc,
            "next_pc": self.pc,
            "instruction": str(instr),
            "op": instr.op.value,
            "cycles": instr.cycles,
            "total_cycles": self.cycle_count,
            "registers": dict(self.registers),
            "sp": f"0x{self.sp:04X}",
            "fp": f"0x{self.fp:04X}",
            "cmp_result": self.cmp_result,
            "stack_sample": stack_view,
            "halted": self.halted,
        }

    def _resolve_val(self, operand: str) -> Any:
        """Resolve an operand string into its concrete runtime value."""
        operand = operand.strip()

        # 1. Register
        if operand in self.registers:
            return self.registers[operand]
        if operand == "SP":
            return self.sp
        if operand == "FP":
            return self.fp

        # 2. String literal
        if (operand.startswith("'") and operand.endswith("'")) or (operand.startswith('"') and operand.endswith('"')):
            # Handle escape sequences
            raw = operand[1:-1]
            return raw.encode("utf-8").decode("unicode_escape")

        # 3. Numeric literal
        try:
            if operand.startswith("0x") or operand.startswith("0X"):
                return int(operand, 16)
            return int(operand)
        except ValueError:
            pass
        try:
            return float(operand)
        except ValueError:
            pass

        # 4. Fallback / variable name defaulting to 0
        return 0

    def _resolve_address(self, addr_str: str) -> int:
        """Parse memory addressing syntax: [base + off] or [base - off] or [base]."""
        s = addr_str.strip()
        if s.startswith("[") and s.endswith("]"):
            s = s[1:-1].strip()

        if "+" in s:
            parts = s.split("+", 1)
            base = self._resolve_val(parts[0])
            off = self._resolve_val(parts[1])
            return int(base) + int(off)
        elif "-" in s:
            parts = s.split("-", 1)
            base = self._resolve_val(parts[0])
            off = self._resolve_val(parts[1])
            return int(base) - int(off)
        else:
            return int(self._resolve_val(s))

    def _set_target(self, target: str, value: Any) -> None:
        """Assign value to register or memory address."""
        target = target.strip()
        if target in self.registers:
            self.registers[target] = value
        elif target == "SP":
            self.sp = int(value)
        elif target == "FP":
            self.fp = int(value)
        elif target.startswith("[") and target.endswith("]"):
            addr = self._resolve_address(target)
            self.memory[addr] = value
        else:
            # Fallback
            self.registers[target] = value

    def run(self) -> int:
        """Execute the instruction stream until HALT or max_instructions."""
        # Find entry point (_start if exists, else 0)
        if "_start" in self.label_map:
            self.pc = self.label_map["_start"]
        else:
            self.pc = 0

        while 0 <= self.pc < len(self.instructions) and not self.halted:
            if self.instruction_count >= self.max_instructions:
                raise VMError(f"Execution limit exceeded ({self.max_instructions} instructions). Potential infinite loop.")

            instr = self.instructions[self.pc]
            self.instruction_count += 1
            self.cycle_count += instr.cycles

            if self.trace:
                self._dump_trace(instr)

            # Advance PC before execution (jump instructions will overwrite PC)
            current_pc = self.pc
            self.pc += 1

            self._step(instr, current_pc)

        return self.registers.get("R0", 0)

    def _step(self, instr: Instruction, current_pc: int) -> None:
        op = instr.op
        ops = instr.operands

        if op == Opcode.LABEL:
            pass  # Labels are non-operational markers

        elif op == Opcode.HALT:
            self.halted = True

        elif op == Opcode.MOV:
            dst, src = ops[0], ops[1]
            val = self._resolve_val(src)
            self._set_target(dst, val)

        elif op == Opcode.LOAD:
            dst, addr_operand = ops[0], ops[1]
            addr = self._resolve_address(addr_operand)
            val = self.memory.get(addr, 0)
            self._set_target(dst, val)

        elif op == Opcode.STORE:
            addr_operand, src = ops[0], ops[1]
            addr = self._resolve_address(addr_operand)
            val = self._resolve_val(src)
            self.memory[addr] = val

        elif op == Opcode.PUSH:
            val = self._resolve_val(ops[0])
            self.sp -= 4
            self.memory[self.sp] = val

        elif op == Opcode.POP:
            dst = ops[0]
            val = self.memory.get(self.sp, 0)
            self.sp += 4
            self._set_target(dst, val)

        elif op in (Opcode.ADD, Opcode.SUB, Opcode.MUL, Opcode.DIV, Opcode.MOD):
            dst, s1, s2 = ops[0], ops[1], ops[2]
            v1 = self._resolve_val(s1)
            v2 = self._resolve_val(s2)

            res: Any = 0
            if op == Opcode.ADD:
                res = v1 + v2
            elif op == Opcode.SUB:
                res = v1 - v2
            elif op == Opcode.MUL:
                res = v1 * v2
            elif op == Opcode.DIV:
                if v2 == 0:
                    raise VMError("Division by zero in VM execution.")
                if isinstance(v1, int) and isinstance(v2, int):
                    res = v1 // v2
                else:
                    res = v1 / v2
            elif op == Opcode.MOD:
                if v2 == 0:
                    raise VMError("Modulo by zero in VM execution.")
                res = int(v1) % int(v2)

            self._set_target(dst, res)

        elif op == Opcode.NEG:
            dst, s = ops[0], ops[1]
            v = self._resolve_val(s)
            self._set_target(dst, -v)

        elif op == Opcode.NOT:
            dst, s = ops[0], ops[1]
            v = self._resolve_val(s)
            self._set_target(dst, 1 if v == 0 else 0)

        elif op == Opcode.CMP:
            v1 = self._resolve_val(ops[0])
            v2 = self._resolve_val(ops[1])
            if v1 < v2:
                self.cmp_result = -1
            elif v1 > v2:
                self.cmp_result = 1
            else:
                self.cmp_result = 0

        elif op == Opcode.JMP:
            target = ops[0]
            if target in self.label_map:
                self.pc = self.label_map[target]

        elif op == Opcode.JE:
            if self.cmp_result == 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.JNE:
            if self.cmp_result != 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.JL:
            if self.cmp_result < 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.JLE:
            if self.cmp_result <= 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.JG:
            if self.cmp_result > 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.JGE:
            if self.cmp_result >= 0 and ops[0] in self.label_map:
                self.pc = self.label_map[ops[0]]

        elif op == Opcode.CALL:
            target = ops[0]
            self.sp -= 4
            self.memory[self.sp] = current_pc + 1  # Return address
            if target in self.label_map:
                self.pc = self.label_map[target]
            else:
                raise VMError(f"Undefined call target label: {target}")

        elif op == Opcode.RET:
            return_addr = self.memory.get(self.sp, 0)
            self.sp += 4
            self.pc = return_addr

        elif op == Opcode.ALLOC:
            dst, size_op = ops[0], ops[1]
            count = int(self._resolve_val(size_op))
            addr = self.heap_ptr
            self.heap_ptr += count * 4
            self._set_target(dst, addr)

        elif op == Opcode.IN:
            dst = ops[0]
            line = self.stdin.readline()
            if line is None:
                val = 0
            else:
                raw = line.strip()
                try:
                    val = int(raw)
                except ValueError:
                    try:
                        val = float(raw)
                    except ValueError:
                        val = raw
            self._set_target(dst, val)

        elif op == Opcode.OUT:
            val = self._resolve_val(ops[0])
            self.stdout.write(str(val))
            self.stdout.flush()

    def _dump_trace(self, instr: Instruction) -> None:
        """Print trace line of registers and instruction."""
        regs_str = " ".join(f"{r}={self.registers[r]}" for r in ["R0", "R1", "R2", "R3"])
        print(f"[STEP {self.instruction_count:05d}|PC {self.pc:03d}|SP 0x{self.sp:04x}] {regs_str} | {str(instr)}", file=sys.stderr)
