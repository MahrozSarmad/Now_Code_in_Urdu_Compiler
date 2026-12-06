"""Target Code Generator translating TAC Quadruples into Zubaan Assembly.

Compiler Construction Concept:
Instruction Selection, Calling Conventions, and Stack Frame Management:
1. Activation Record (Stack Frame) Layout:
   High Memory
   | [Argument N-1]             |  [FP + 8 + 4*(N-1)]
   | ...                        |
   | [Argument 0]               |  [FP + 8]
   | Return Address             |  [FP + 4]
   | Saved FP                   |  [FP + 0]  <-- FP points here
   | Spilled Variable 1         |  [FP - 4]
   | Spilled Variable 2         |  [FP - 8]
   | ...                        |
   | Local Stack Allocations    |  <-- SP points to top
   Low Memory

2. Standard Calling Convention:
   - Caller evaluates and pushes arguments left-to-right via PUSH.
   - Caller executes CALL func_label (pushes PC+1, transfers control).
   - Callee prologue: saves FP, sets FP = SP, allocates stack frame (SUB SP, SP, frame_size).
   - Callee loads formal parameters into allocated registers.
   - Callee computes, places return value into R0.
   - Callee epilogue: restores SP = FP, restores FP, executes RET.
   - Caller deallocates pushed arguments: ADD SP, SP, n_args * 4.
   - Caller captures return value from R0.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp, TACProgram
from zubaan.codegen.isa import Instruction, Opcode, ALLOCATABLE_REGISTERS, SCRATCH_REGISTERS
from zubaan.codegen.register_allocator import AllocationResult, LinearScanRegisterAllocator
from zubaan.optimizer.dataflow import is_variable_name


class CodeGenerator:
    """Translates TAC instructions into target assembly instructions."""

    def __init__(self):
        self.allocator = LinearScanRegisterAllocator()
        self.instructions: List[Instruction] = []
        self.alloc_map: Dict[str, str] = {}
        self.current_func: Optional[str] = None
        self.func_allocations: Dict[str, AllocationResult] = {}
        self.pending_params: List[str] = []

    def emit(self, op: Opcode, operands: List[str], comment: Optional[str] = None) -> None:
        self.instructions.append(Instruction(op=op, operands=operands, comment=comment))

    def _resolve_src(self, operand: Optional[str], scratch_reg: str = "R6") -> str:
        """Resolve a source operand into a register or immediate string."""
        if operand is None:
            return "0"
        if not is_variable_name(operand):
            # Immediate constant or literal
            return operand

        loc = self.alloc_map.get(operand)
        if loc and loc.startswith("R"):
            return loc
        elif loc and loc.startswith("[FP"):
            # Spilled to stack: load into scratch register
            self.emit(Opcode.LOAD, [scratch_reg, loc], f"reload spilled '{operand}'")
            return scratch_reg
        else:
            return operand

    def _store_dst(self, dst_var: str, src_reg: str) -> None:
        """Store the computed result in src_reg into dst_var's assigned location."""
        if not is_variable_name(dst_var):
            return

        loc = self.alloc_map.get(dst_var)
        if loc and loc.startswith("R"):
            if loc != src_reg:
                self.emit(Opcode.MOV, [loc, src_reg])
        elif loc and loc.startswith("[FP"):
            self.emit(Opcode.STORE, [loc, src_reg], f"spill store '{dst_var}'")

    def generate(self, program: TACProgram) -> List[Instruction]:
        self.instructions = []

        # 1. Partition TAC by function
        functions: Dict[str, List[Quadruple]] = {}
        current_fn = "global"
        functions[current_fn] = []

        for q in program.instructions:
            if q.op == TACOp.FUNC_BEGIN:
                current_fn = q.arg1 or "main"
                functions[current_fn] = [q]
            elif q.op == TACOp.FUNC_END:
                # Append FUNC_END to function body
                functions[current_fn].append(q)
                current_fn = "global"
            else:
                functions[current_fn].append(q)

        # 2. Emit Program Entry Point (_start)
        self.emit(Opcode.LABEL, ["_start"], "Program initialization entry")
        self.emit(Opcode.MOV, ["SP", "0x10000"], "Initialize Stack Pointer (64KB)")
        self.emit(Opcode.MOV, ["FP", "0x10000"], "Initialize Frame Pointer")
        self.emit(Opcode.CALL, ["func_shuru"], "Call main entry function 'shuru'")
        self.emit(Opcode.HALT, [], "Halt execution after main returns")

        # 3. Generate Assembly for each function
        for fname, f_quads in functions.items():
            if fname == "global":
                continue
            self._generate_function(fname, f_quads)

        return self.instructions

    def _generate_function(self, fname: str, quads: List[Quadruple]) -> None:
        self.current_func = fname
        # Run linear scan register allocation
        alloc_res = self.allocator.allocate(fname, quads)
        self.func_allocations[fname] = alloc_res
        self.alloc_map = alloc_res.var_locations

        epilogue_label = f".L_{fname}_epilogue"

        # Extract formal parameter names from FUNC_BEGIN
        param_names: List[str] = []
        for q in quads:
            if q.op == TACOp.FUNC_BEGIN and q.arg2:
                param_names = [p.strip() for p in q.arg2.split(",") if p.strip()]
                break

        # Function Prologue
        self.emit(Opcode.LABEL, [f"func_{fname}"], f"Function entry: {fname}")
        self.emit(Opcode.PUSH, ["FP"], "Save caller frame pointer")
        self.emit(Opcode.MOV, ["FP", "SP"], "Establish callee frame pointer")
        if alloc_res.frame_size > 0:
            self.emit(Opcode.SUB, ["SP", "SP", str(alloc_res.frame_size)], f"Allocate stack frame for {alloc_res.spill_count} spills")

        # Load incoming formal parameters from stack into allocated registers/slots
        for k, p_name in enumerate(param_names):
            loc = self.alloc_map.get(p_name)
            if loc:
                param_offset = f"[FP + {8 + 4 * k}]"
                if loc.startswith("R"):
                    self.emit(Opcode.LOAD, [loc, param_offset], f"load formal param '{p_name}'")
                elif loc.startswith("[FP"):
                    self.emit(Opcode.LOAD, ["R6", param_offset], f"load formal param '{p_name}'")
                    self.emit(Opcode.STORE, [loc, "R6"], f"store formal param '{p_name}' into spill slot")

        # Translate body
        self.pending_params = []

        for q in quads:
            if q.op == TACOp.FUNC_BEGIN or q.op == TACOp.FUNC_END:
                continue

            comment = str(q)

            if q.op == TACOp.LABEL:
                self.emit(Opcode.LABEL, [q.result or "L"], comment)

            elif q.op == TACOp.ASSIGN:
                src_val = self._resolve_src(q.arg1, scratch_reg="R6")
                loc = self.alloc_map.get(q.result or "", "R0")
                if loc.startswith("R"):
                    self.emit(Opcode.MOV, [loc, src_val], comment)
                else:
                    self.emit(Opcode.MOV, ["R6", src_val])
                    self.emit(Opcode.STORE, [loc, "R6"], comment)

            elif q.op in (TACOp.ADD, TACOp.SUB, TACOp.MUL, TACOp.DIV, TACOp.MOD):
                op_map = {
                    TACOp.ADD: Opcode.ADD,
                    TACOp.SUB: Opcode.SUB,
                    TACOp.MUL: Opcode.MUL,
                    TACOp.DIV: Opcode.DIV,
                    TACOp.MOD: Opcode.MOD,
                }
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                r2 = self._resolve_src(q.arg2, scratch_reg="R7")

                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(op_map[q.op], [target_reg, r1, r2], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.NEG:
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(Opcode.NEG, [target_reg, r1], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.NOT:
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(Opcode.NOT, [target_reg, r1], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.CAST:
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(Opcode.MOV, [target_reg, r1], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.JMP:
                self.emit(Opcode.JMP, [q.result or "L"], comment)

            elif q.op in (TACOp.IF_EQ, TACOp.IF_NE, TACOp.IF_LT, TACOp.IF_LE, TACOp.IF_GT, TACOp.IF_GE):
                branch_map = {
                    TACOp.IF_EQ: Opcode.JE,
                    TACOp.IF_NE: Opcode.JNE,
                    TACOp.IF_LT: Opcode.JL,
                    TACOp.IF_LE: Opcode.JLE,
                    TACOp.IF_GT: Opcode.JG,
                    TACOp.IF_GE: Opcode.JGE,
                }
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                r2 = self._resolve_src(q.arg2, scratch_reg="R7")
                self.emit(Opcode.CMP, [r1, r2], "Compare operands")
                self.emit(branch_map[q.op], [q.result or "L"], comment)

            elif q.op == TACOp.IF_TRUE:
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                self.emit(Opcode.CMP, [r1, "0"], "Test true")
                self.emit(Opcode.JNE, [q.result or "L"], comment)

            elif q.op == TACOp.IF_FALSE:
                r1 = self._resolve_src(q.arg1, scratch_reg="R6")
                self.emit(Opcode.CMP, [r1, "0"], "Test false")
                self.emit(Opcode.JE, [q.result or "L"], comment)

            elif q.op == TACOp.ALLOC_ARRAY:
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                size = q.arg2 or "1"
                self.emit(Opcode.ALLOC, [target_reg, size], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.ARRAY_READ:
                base_reg = self._resolve_src(q.arg1, scratch_reg="R6")
                off_reg = self._resolve_src(q.arg2, scratch_reg="R7")
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(Opcode.LOAD, [target_reg, f"[{base_reg} + {off_reg}]"], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

            elif q.op == TACOp.ARRAY_WRITE:
                off_reg = self._resolve_src(q.arg1, scratch_reg="R6")
                val_reg = self._resolve_src(q.arg2, scratch_reg="R7")
                base_reg = self.alloc_map.get(q.result or "", "R0")
                if base_reg.startswith("[FP"):
                    self.emit(Opcode.LOAD, ["R6", base_reg], f"load array base '{q.result}'")
                    base_reg = "R6"
                self.emit(Opcode.STORE, [f"[{base_reg} + {off_reg}]", val_reg], comment)

            elif q.op == TACOp.PARAM:
                self.pending_params.append(q.arg1 or "0")

            elif q.op == TACOp.CALL:
                # Push parameters in reverse or forward order
                # We push right-to-left: last parameter first, so first parameter is at [SP]
                for p_var in reversed(self.pending_params):
                    val = self._resolve_src(p_var, scratch_reg="R6")
                    self.emit(Opcode.PUSH, [val], f"push arg '{p_var}'")

                callee_name = q.arg1 or ""
                self.emit(Opcode.CALL, [f"func_{callee_name}"], comment)

                # Pop arguments from stack
                n_args = len(self.pending_params)
                if n_args > 0:
                    self.emit(Opcode.ADD, ["SP", "SP", str(n_args * 4)], f"pop {n_args} arguments")
                self.pending_params = []

                # Capture return value from R0
                if q.result:
                    loc = self.alloc_map.get(q.result, "R0")
                    if loc != "R0":
                        self._store_dst(q.result, "R0")

            elif q.op == TACOp.RETURN:
                if q.arg1 is not None:
                    ret_val = self._resolve_src(q.arg1, scratch_reg="R0")
                    if ret_val != "R0":
                        self.emit(Opcode.MOV, ["R0", ret_val], "Set function return value in R0")
                self.emit(Opcode.JMP, [epilogue_label], "Jump to function epilogue")

            elif q.op == TACOp.PRINT:
                val = self._resolve_src(q.arg1, scratch_reg="R6")
                self.emit(Opcode.OUT, [val], comment)
                if q.arg2 == "last" or q.arg2 is None:
                    self.emit(Opcode.OUT, ["'\\n'"], "Newline")
                else:
                    if not (isinstance(q.arg1, str) and (q.arg1.endswith(" '") or q.arg1.endswith(' "') or q.arg1.endswith(" "))):
                        self.emit(Opcode.OUT, ["' '"], "Separator space")

            elif q.op == TACOp.READ:
                loc = self.alloc_map.get(q.result or "", "R0")
                target_reg = loc if loc.startswith("R") else "R6"
                self.emit(Opcode.IN, [target_reg], comment)
                if not loc.startswith("R") and q.result:
                    self._store_dst(q.result, target_reg)

        # Function Epilogue
        self.emit(Opcode.LABEL, [epilogue_label], f"Function epilogue: {fname}")
        self.emit(Opcode.MOV, ["SP", "FP"], "Restore Stack Pointer")
        self.emit(Opcode.POP, ["FP"], "Restore caller Frame Pointer")
        self.emit(Opcode.RET, [], "Return to caller")
