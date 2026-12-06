# Phase 7: Target Code Generation & Virtual Machine

## 1. Overview & Architectural Scope
Phase 7 implements the complete target back-end of the Zubaan compiler:
1. **Instruction Set Architecture (ISA)**: A register-based bytecode / assembly specification featuring 8 general-purpose registers (`R0`–`R7`), stack pointer (`SP`), frame pointer (`FP`), program counter (`PC`), and condition flags (`FLAGS`).
2. **Linear Scan Register Allocator**: Implements the algorithm by Poletto & Sarkar (ACM TOPLAS 1999) with live interval computation, active list management, loop back-edge live interval extension, and spill allocation to stack frame offsets (`[FP - offset]`).
3. **Target Code Generator**: Translates optimized Three-Address Code (TAC) into assembly instructions with function prologues/epilogues, calling conventions (caller-saved arguments, return value in `R0`), and heap-allocated array access.
4. **Zubaan Virtual Machine (VM)**: A bytecode/assembly execution engine supporting dynamic heap allocation, unified address space, interactive standard input/output (`likho` and `pucho`), and `--trace` cycle stepping.
5. **CLI Integration**:
   - `--asm`: Emits target assembly code annotated with source comments.
   - `--run`: Executes target code on the Zubaan VM.
   - `--trace`: Dumps register states, stack pointer, and instruction execution per cycle.

---

## 2. Target Machine Instruction Set Architecture (ISA)

### 2.1 Register File
| Register | Name / Classification | Calling Convention / Dedicated Purpose |
|---|---|---|
| `R0` | Return Value / Accumulator | Dedicated function return value register; caller-saved. |
| `R1` – `R5` | General-Purpose Registers | Variable computation registers allocated by linear scan. |
| `R6` – `R7` | Scratch Registers | Reserved for spill reloads, spill stores, and address indexing. |
| `SP` | Stack Pointer | Points to top of call stack (initialized to `0x10000`, grows down). |
| `FP` | Frame Pointer | Points to base of current activation record. |
| `PC` | Program Counter | Holds address/index of current instruction. |
| `FLAGS` | Condition Register | Stores comparison outcomes: `-1` (LT), `0` (EQ), `+1` (GT). |

### 2.2 Memory Layout
```
0x00000 ----------------------------------------------------
        | Reserved / Null Page                             |
0x0FFFF ----------------------------------------------------
        | Stack Segment (grows downward from 0x10000)      |
        |   [Incoming Arguments]                           |
        |   [Return Address]                               |
        |   [Saved FP]  <-- FP points here                 |
        |   [Spilled Local Variables]                      |
        |   [Outgoing Arguments] <-- SP points to top      |
0x10000 ----------------------------------------------------
        | Memory Gap                                       |
0x20000 ----------------------------------------------------
        | Heap Segment (grows upward via ALLOC)            |
        |   Array Buffers, Dynamic Structures              |
0xFFFFF ----------------------------------------------------
```

### 2.3 Instruction Set Specification

| Opcode | Mnemonic & Operands | Binary Opcode | Cycles | Formal Semantics |
|---|---|---|---|---|
| `MOV` | `MOV dst, src` | `0x01` | 1 | $\text{dst} \leftarrow \text{src}$ |
| `LOAD` | `LOAD dst, [base + off]` | `0x02` | 2 | $\text{dst} \leftarrow \text{Mem}[\text{base} + \text{off}]$ |
| `STORE` | `STORE [base + off], src`| `0x03` | 2 | $\text{Mem}[\text{base} + \text{off}] \leftarrow \text{src}$ |
| `PUSH` | `PUSH src` | `0x04` | 1 | $\text{SP} \leftarrow \text{SP} - 4; \; \text{Mem}[\text{SP}] \leftarrow \text{src}$ |
| `POP` | `POP dst` | `0x05` | 1 | $\text{dst} \leftarrow \text{Mem}[\text{SP}]; \; \text{SP} \leftarrow \text{SP} + 4$ |
| `ADD` | `ADD dst, src1, src2` | `0x10` | 1 | $\text{dst} \leftarrow \text{src1} + \text{src2}$ |
| `SUB` | `SUB dst, src1, src2` | `0x11` | 1 | $\text{dst} \leftarrow \text{src1} - \text{src2}$ |
| `MUL` | `MUL dst, src1, src2` | `0x12` | 3 | $\text{dst} \leftarrow \text{src1} \times \text{src2}$ |
| `DIV` | `DIV dst, src1, src2` | `0x13` | 5 | $\text{dst} \leftarrow \text{src1} \mathbin{/} \text{src2}$ |
| `MOD` | `MOD dst, src1, src2` | `0x14` | 5 | $\text{dst} \leftarrow \text{src1} \pmod{\text{src2}}$ |
| `NEG` | `NEG dst, src` | `0x15` | 1 | $\text{dst} \leftarrow -\text{src}$ |
| `NOT` | `NOT dst, src` | `0x16` | 1 | $\text{dst} \leftarrow (\text{src} == 0 \mathrel{?} 1 : 0)$ |
| `CMP` | `CMP src1, src2` | `0x20` | 1 | $\text{FLAGS} \leftarrow \text{sign}(\text{src1} - \text{src2})$ |
| `JMP` | `JMP label` | `0x21` | 1 | $\text{PC} \leftarrow \text{label}$ |
| `JE` | `JE label` | `0x22` | 2 | $\mathbf{if} \; \text{FLAGS} == 0: \; \text{PC} \leftarrow \text{label}$ |
| `JNE` | `JNE label` | `0x23` | 2 | $\mathbf{if} \; \text{FLAGS} \neq 0: \; \text{PC} \leftarrow \text{label}$ |
| `JL` | `JL label` | `0x24` | 2 | $\mathbf{if} \; \text{FLAGS} < 0: \; \text{PC} \leftarrow \text{label}$ |
| `JLE` | `JLE label` | `0x25` | 2 | $\mathbf{if} \; \text{FLAGS} \le 0: \; \text{PC} \leftarrow \text{label}$ |
| `JG` | `JG label` | `0x26` | 2 | $\mathbf{if} \; \text{FLAGS} > 0: \; \text{PC} \leftarrow \text{label}$ |
| `JGE` | `JGE label` | `0x27` | 2 | $\mathbf{if} \; \text{FLAGS} \ge 0: \; \text{PC} \leftarrow \text{label}$ |
| `CALL`| `CALL label` | `0x30` | 3 | $\text{SP} \leftarrow \text{SP} - 4; \; \text{Mem}[\text{SP}] \leftarrow \text{PC} + 1; \; \text{PC} \leftarrow \text{label}$ |
| `RET` | `RET` | `0x31` | 2 | $\text{PC} \leftarrow \text{Mem}[\text{SP}]; \; \text{SP} \leftarrow \text{SP} + 4$ |
| `IN` | `IN dst` | `0x40` | 5 | Reads line/token from standard input into $\text{dst}$ |
| `OUT` | `OUT src` | `0x41` | 2 | Emits character, number, or string to standard output |
| `ALLOC`| `ALLOC dst, size` | `0x42` | 4 | $\text{dst} \leftarrow \text{HP}; \; \text{HP} \leftarrow \text{HP} + \text{size} \times 4$ |
| `HALT` | `HALT` | `0xFF` | 1 | Terminates VM execution; returns $R_0$ |

---

## 3. Linear Scan Register Allocation

The register allocator (`src/zubaan/codegen/register_allocator.py`) operates on a function's Three-Address Code using the **Poletto & Sarkar** linear scan algorithm.

### 3.1 Algorithm Walkthrough
1. **Live Interval Computation**:
   For every variable and temporary $v$, $start(v)$ is the first instruction index where $v$ is referenced, and $end(v)$ is the last instruction index where $v$ is referenced.
2. **Loop Back-Edge Interval Extension**:
   When a backward jump occurs from instruction $i$ to a preceding label at $j$ ($j < i$), any variable live in range $[j, i]$ has its interval extended:
   $$end(v) \leftarrow \max(end(v), i)$$
   This ensures loop-carried variables are not prematurely evicted.
3. **Call-Crossing Variable Protection**:
   Any variable whose interval spans across a `CALL` instruction ($start(v) < c \le end(v)$) is marked for stack spilling into `[FP - offset]` so callee functions cannot clobber caller state.
4. **Linear Scanning**:
   - Sort intervals by start point.
   - Expire active intervals whose end point is prior to current start point, returning their registers to `free_regs`.
   - Allocate lowest-indexed register from `R1`–`R5`.
   - If `free_regs` is empty, spill the active interval ending furthest in the future.

### 3.2 Allocation Table on Canonical Reference Program (`shuru`)
```text
=== Register Allocation: Function 'shuru' ===
Allocatable Registers: R1, R2, R3, R4, R5
Scratch Registers:     R6, R7
Spilled Variables:     3
Stack Frame Space:     12 bytes
+----------+------------+--------+--------------------+----------+
| Variable | Live Range | Length | Allocated Location | Status   |
+----------+------------+--------+--------------------+----------+
| nums     | [05, 23]   | 19     | [FP - 4]           | Spilled  |
| total    | [11, 48]   | 38     | [FP - 8]           | Spilled  |
| i        | [12, 23]   | 12     | [FP - 12]          | Spilled  |
| t6       | [15, 16]   | 2      | R1                 | Register |
| t7       | [16, 18]   | 3      | R2                 | Register |
| t8       | [19, 20]   | 2      | R1                 | Register |
| t9       | [21, 22]   | 2      | R1                 | Register |
| choice   | [33, 35]   | 3      | R1                 | Register |
| t10      | [47, 49]   | 3      | R1                 | Register |
+----------+------------+--------+--------------------+----------+
```
Because `nums`, `total`, and `i` are active inside the loop spanning across `CALL func_jama`, the allocator automatically assigns them stack slots `[FP - 4]`, `[FP - 8]`, and `[FP - 12]`, completely shielding them from callee clobbering.

---

## 4. Code Generation & Calling Conventions

### 4.1 Activation Record (Stack Frame)
```
Higher Addresses
  | [Arg N-1]                  | [FP + 8 + 4*(N-1)]
  | ...                        |
  | [Arg 0]                    | [FP + 8]
  | Return Address             | [FP + 4]
  | Saved FP                   | [FP + 0]  <-- FP points here
  | Spilled Variable 1         | [FP - 4]
  | Spilled Variable 2         | [FP - 8]
  | ...                        |
  v [Outgoing Arguments]       | <-- SP points to top
Lower Addresses
```

### 4.2 Standard Calling Protocol
1. **Caller Prepares Arguments**:
   Evaluates parameters and pushes them right-to-left:
   ```assembly
   PUSH   arg1
   PUSH   arg0
   CALL   func_jama
   ADD    SP, SP, 8      ; Deallocate pushed arguments
   MOV    R1, R0         ; Capture return value from R0
   ```
2. **Callee Prologue**:
   ```assembly
   func_jama:
       PUSH   FP                  ; Save caller FP
       MOV    FP, SP              ; Establish callee FP
       LOAD   R1, [FP + 8]        ; Load incoming arg0 ('a')
       LOAD   R2, [FP + 12]       ; Load incoming arg1 ('b')
   ```
3. **Callee Epilogue**:
   ```assembly
   .L_jama_epilogue:
       MOV    SP, FP              ; Deallocate local stack frame
       POP    FP                  ; Restore caller FP
       RET                        ; Pop PC and return
   ```

---

## 5. End-to-End Walkthrough of `examples/reference.zbn`

### 5.1 Generated Assembly Listing (`python3 -m zubaan.cli examples/reference.zbn --asm`)

```assembly
; ===========================================================
;            ZUBAAN TARGET ASSEMBLY LISTING                  
; Architecture: 8 General Registers (R0-R7), SP, FP, PC      
; ===========================================================

.text
_start:                              ; Program initialization entry
    MOV    SP, 0x10000               ; Initialize Stack Pointer (64KB)
    MOV    FP, 0x10000               ; Initialize Frame Pointer
    CALL   func_shuru                ; Call main entry function 'shuru'
    HALT                             ; Halt execution after main returns
func_jama:                           ; Function entry: jama
    PUSH   FP                        ; Save caller frame pointer
    MOV    FP, SP                    ; Establish callee frame pointer
    LOAD   R1, [FP + 8]              ; load formal param 'a'
    LOAD   R2, [FP + 12]             ; load formal param 'b'
    ADD    R3, R1, R2                ; t0 = a + b
    MOV    R0, R3                    ; Set function return value in R0
    JMP    .L_jama_epilogue          ; Jump to function epilogue
.L_jama_epilogue:                    ; Function epilogue: jama
    MOV    SP, FP                    ; Restore Stack Pointer
    POP    FP                        ; Restore caller Frame Pointer
    RET                              ; Return to caller
func_shuru:                          ; Function entry: shuru
    PUSH   FP                        ; Save caller frame pointer
    MOV    FP, SP                    ; Establish callee frame pointer
    SUB    SP, SP, 12                ; Allocate stack frame for 3 spills
    ALLOC  R6, 5                     ; nums = alloc(poora, size=5)
    STORE  [FP - 4], R6              ; spill store 'nums'
    LOAD   R6, [FP - 4]              ; load array base 'nums'
    STORE  [R6 + 0], 4               ; nums[0] = 4
    LOAD   R6, [FP - 4]              ; load array base 'nums'
    STORE  [R6 + 4], 8               ; nums[4] = 8
    LOAD   R6, [FP - 4]              ; load array base 'nums'
    STORE  [R6 + 8], 15              ; nums[8] = 15
    LOAD   R6, [FP - 4]              ; load array base 'nums'
    STORE  [R6 + 12], 16             ; nums[12] = 16
    LOAD   R6, [FP - 4]              ; load array base 'nums'
    STORE  [R6 + 16], 23             ; nums[16] = 23
    MOV    R6, 0
    STORE  [FP - 8], R6              ; total = 0
    MOV    R6, 0
    STORE  [FP - 12], R6             ; i = 0
L0:                                  ; L0:
    LOAD   R6, [FP - 12]             ; reload spilled 'i'
    CMP    R6, 5                     ; Compare operands
    JGE    L3                        ; if i >= 5 goto L3
    LOAD   R6, [FP - 12]             ; reload spilled 'i'
    MUL    R1, R6, 4                 ; t6 = i * 4
    LOAD   R6, [FP - 4]              ; reload spilled 'nums'
    LOAD   R2, [R6 + R1]             ; t7 = nums[t6]
    PUSH   R2                        ; push arg 't7'
    LOAD   R6, [FP - 8]              ; reload spilled 'total'
    PUSH   R6                        ; push arg 'total'
    CALL   func_jama                 ; t8 = call jama, 2
    ADD    SP, SP, 8                 ; pop 2 arguments
    MOV    R1, R0
    MOV    R6, R1
    STORE  [FP - 8], R6              ; total = t8
    LOAD   R6, [FP - 12]             ; reload spilled 'i'
    ADD    R1, R6, 1                 ; t9 = i + 1
    MOV    R6, R1
    STORE  [FP - 12], R6             ; i = t9
    JMP    L0                        ; goto L0
L3:                                  ; L3:
    LOAD   R6, [FP - 8]              ; reload spilled 'total'
    CMP    R6, 50                    ; Compare operands
    JLE    L6                        ; if total <= 50 goto L6
    LOAD   R6, [FP - 8]              ; reload spilled 'total'
    CMP    R6, 0                     ; Compare operands
    JE     L6                        ; if total == 0 goto L6
    OUT    'Total: '                 ; print 'Total: '
    LOAD   R6, [FP - 8]              ; reload spilled 'total'
    OUT    R6                        ; print total
    OUT    '\n'                      ; Newline
    JMP    L7                        ; goto L7
L6:                                  ; L6:
    OUT    'Small'                   ; print 'Small'
    OUT    '\n'                      ; Newline
L7:                                  ; L7:
    IN     R1                        ; read choice
    CMP    R1, 1                     ; Compare operands
    JE     L9                        ; if choice == 1 goto L9
    CMP    R1, 2                     ; Compare operands
    JE     L10                       ; if choice == 2 goto L10
    JMP    L11                       ; goto L11
L9:                                  ; L9:
    OUT    'One'                     ; print 'One'
    OUT    '\n'                      ; Newline
    JMP    L8                        ; goto L8
L10:                                 ; L10:
    OUT    'Two'                     ; print 'Two'
    OUT    '\n'                      ; Newline
    JMP    L8                        ; goto L8
L11:                                 ; L11:
    OUT    'Other'                   ; print 'Other'
    OUT    '\n'                      ; Newline
L8:                                  ; L8:
L12:                                 ; L12:
    LOAD   R6, [FP - 8]              ; reload spilled 'total'
    SUB    R1, R6, 10                ; t10 = total - 10
    MOV    R6, R1
    STORE  [FP - 8], R6              ; total = t10
    CMP    R1, 0                     ; Compare operands
    JG     L12                       ; if t10 > 0 goto L12
    JMP    .L_shuru_epilogue         ; Jump to function epilogue
.L_shuru_epilogue:                   ; Function epilogue: shuru
    MOV    SP, FP                    ; Restore Stack Pointer
    POP    FP                        ; Restore caller Frame Pointer
    RET                              ; Return to caller
```

### 5.2 Real VM Execution Output (`python3 -m zubaan.cli examples/reference.zbn --run`)
```text
$ echo "1" | python3 -m zubaan.cli examples/reference.zbn --run
Total: 66
One

$ echo "2" | python3 -m zubaan.cli examples/reference.zbn --run
Total: 66
Two

$ echo "9" | python3 -m zubaan.cli examples/reference.zbn --run
Total: 66
Other
```

---

## 6. Verification and Test Suite

Phase 7 introduces 19 dedicated unit and integration tests across `tests/test_codegen.py` and `tests/test_vm.py`, expanding the project test suite to **124 tests**:

| Test Identifier | Category | Compiler Concept Verified |
|---|---|---|
| `test_isa_instruction_structure_and_cycles` | ISA | Dataclass integrity, operands, and cycle cost accounting |
| `test_isa_format_assembly_program` | ISA | Target assembly listing generator (`.text`, labels, comments) |
| `test_linear_scan_basic_allocation` | Register Allocation | Allocates physical registers `R1`–`R5` without spills |
| `test_linear_scan_spilling_under_register_pressure` | Register Allocation | Spills to `[FP - offset]` when live variables exceed registers |
| `test_linear_scan_loop_interval_extension` | Register Allocation | Extends live ranges across backward jumps |
| `test_linear_scan_call_crossing_spill` | Register Allocation | Protects variables live across `CALL` via stack spill slots |
| `test_codegen_prologue_and_epilogue` | Codegen | Emits `PUSH FP`, `MOV FP, SP`, stack allocation, and `RET` |
| `test_codegen_all_five_valid_programs` | Codegen | Emits well-formed target assembly for all catalog programs |
| `test_vm_arithmetic_instructions` | VM Execution | `ADD`, `SUB`, `MUL`, `DIV`, `MOD`, `NEG`, `NOT` on registers |
| `test_vm_comparison_and_conditional_branches` | VM Execution | `CMP` flags evaluation and branch dispatch |
| `test_vm_division_by_zero_raises` | VM Diagnostics | Runtime fault detection for division by zero |
| `test_vm_infinite_loop_protection` | VM Diagnostics | Execution limit cutoff for infinite loops |
| `test_vm_recursive_factorial` | Subroutines / VM | Multi-frame stack recursion (`fact(5) = 120`) |
| `test_vm_heavy_register_pressure_spilling` | Reg Alloc / VM | 10 active variables with 5 registers correctly computes sum |
| `test_catalog_01_reference_program_execution` | End-to-End | Validates `01_reference.zbn` on all 3 branch selections |
| `test_catalog_02_arithmetic_casts_execution` | End-to-End | Validates `02_arithmetic_casts.zbn` arithmetic and casts |
| `test_catalog_03_functions_overload_execution` | End-to-End | Validates `03_functions_overload.zbn` overloading dispatch |
| `test_catalog_04_control_flow_execution` | End-to-End | Validates `04_control_flow.zbn` loops and switch branches |
| `test_catalog_05_arrays_io_execution` | End-to-End | Validates `05_arrays_io.zbn` array heap reads/writes and I/O |

### Live Test Execution
```text
$ pytest -v
============================= 124 passed in 0.26s ==============================
```
