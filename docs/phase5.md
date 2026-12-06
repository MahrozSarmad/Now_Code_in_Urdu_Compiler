# Phase 5: Intermediate Code Generation (Three-Address Code)

## 1. Overview & Architectural Scope
Intermediate Code Generation (ICG) is the pivot between the language-dependent front-end (lexical, syntax, and semantic analysis) and the machine-dependent back-end (register allocation, instruction selection, and target machine code generation).

In Phase 5, the Zubaan compiler linearizes tree-structured Abstract Syntax Trees (AST) into **Three-Address Code (TAC)**. Every TAC instruction performs at most one fundamental operation with at most three operands, providing a simple, uniform interface for subsequent optimization passes and target machine code generation.

### Key Milestones Delivered in Phase 5:
1. **Three Intermediate Representations**:
   - **Quadruples**: Explicit 4-tuple representation `(op, arg1, arg2, result)` with symbolic temporaries and labels.
   - **Triples**: 3-tuple representation `(op, arg1, arg2)` referencing instruction positions implicitly.
   - **Indirect Triples**: Pointer vector indexing into a triple table, decoupling code order from instruction allocation.
2. **Complete Language Construct Coverage**:
   - Arithmetic (`+`, `-`, `*`, `/`, `%`) and unary negation (`-`).
   - Implicit widening and explicit type casting (`CAST`).
   - Static array allocation and word-offset address arithmetic ($t = i \times 4$).
   - Multi-parameter function calling conventions (`PARAM`, `CALL`, `RETURN`).
   - Control flow ladders: `agar` / `warna agar` / `warna` (if / else-if / else).
   - Switch-case multi-way branching: `chuno` / `surat` / `baaqi` with C-style fallthrough and `roko` (break).
   - Loops: `dohrao` (for), `jabtak` (while), and `karo ... jabtak` (do-while).
   - Input/Output: `likho` (print) and `pucho` (read).
3. **Backpatching for Boolean Expressions (Dragon Book §6.7)**:
   - Single-pass resolution of forward conditional and unconditional jumps for short-circuit evaluation (`aur`, `ya`, `ulta`).
   - Materialization of boolean conditions into $0/1$ integer values when assigned to variables.
4. **CLI Integration**:
   - `--tac` prints numbered, label-aligned Three-Address Code.

---

## 2. Representations of Three-Address Code

Compiler literature establishes three standard data structures for storing Three-Address Code:

```
+-----------------------------------------------------------------------------------------+
|                                Three-Address Code Models                                |
+-----------------------------+-----------------------------+-----------------------------+
|         Quadruples          |           Triples           |      Indirect Triples       |
+-----------------------------+-----------------------------+-----------------------------+
| Records:                    | Records:                    | Pointer Array:              |
|  (op, arg1, arg2, result)   |  (op, arg1, arg2)           |  order[0] -> triple(0)      |
|                             |                             |  order[1] -> triple(2)      |
| Temporaries & labels are    | Results referenced by       |                             |
| explicit variable names.    | position index: (i).        | Triples remain fixed;       |
|                             |                             | pointers are reordered.     |
+-----------------------------+-----------------------------+-----------------------------+
```

### 2.1 Trade-Off Analysis

| Feature | Quadruples | Triples | Indirect Triples |
|---|---|---|---|
| **Record Size** | 4 fields (`op`, `arg1`, `arg2`, `res`) | 3 fields (`op`, `arg1`, `arg2`) | 3 fields + 1 pointer |
| **Space Overhead** | Higher (explicit temporary names) | Minimal (implicit position references) | Moderate (pointer array overhead) |
| **Code Motion / Reordering** | **Trivial** (temporaries remain stable) | **Difficult** (requires updating all positional references) | **Trivial** (only rearrange pointer array) |
| **Dead Code Elimination** | Easy (erase quadruple record) | Complex (leaves holes or shifts indices) | Easy (drop pointer entry) |
| **Debugging & Human Readability** | **High** (reads like assembly pseudo-code) | Moderate (requires tracing indices) | Moderate |

### 2.2 Formatting Comparison on Arithmetic Subexpression: `a = 2 + 3 * 4`

#### Quadruples (Numbered TAC)
```text
(000)     t0 = 3 * 4
(001)     t1 = 2 + t0
(002)     a = t1
```

#### Triples Table
In triples, temporary names $t_0, t_1$ do not exist; parenthesized indices designate prior operation outputs:
```text
+-------+----------+-------------+-------------+
| Index | Operator | Argument 1  | Argument 2  |
+-------+----------+-------------+-------------+
| (0)   | MUL      | 3           | 4           |
| (1)   | ADD      | 2           | (0)         |
| (2)   | ASSIGN   | (1)         | -           |
+-------+----------+-------------+-------------+
```

#### Indirect Triples
Indirect triples decouple execution sequencing from physical storage by using an array of pointers into the triple array:
```text
Pointer Table:
+---------+---------------+
| Pointer | Triple Target |
+---------+---------------+
| [0]     | (0)           |
| [1]     | (1)           |
| [2]     | (2)           |
+---------+---------------+

Triple Array:
+-------+----------+-------------+-------------+
| Index | Operator | Argument 1  | Argument 2  |
+-------+----------+-------------+-------------+
| (0)   | MUL      | 3           | 4           |
| (1)   | ADD      | 2           | (0)         |
| (2)   | ASSIGN   | (1)         | -           |
+-------+----------+-------------+-------------+
```

---

## 3. Backpatching Algorithm (Dragon Book §6.7)

### 3.1 The Forward-Referencing Dilemma
In high-level languages, a boolean expression in an `agar` (if) or `jabtak` (while) statement must branch based on its truth value. When generating instructions in a single top-down pass, the destination address of a forward branch (e.g., the target `then` or `else` label) is **unknown** until the nested statement block has been emitted.

Backpatching solves this by emitting jumps with empty target fields, gathering their indices into lists, and filling in the actual target labels as soon as they become available.

### 3.2 Backpatching Primitives
1. `makelist(i)`: Creates a new list containing a single instruction index $i$.
2. `merge(p1, p2)`: Concatenates two jump index lists $p_1$ and $p_2$.
3. `backpatch(p, label)`: Traverses each instruction index in $p$ and writes `label` as its target destination.

### 3.3 Short-Circuit Boolean Evaluation
In Zubaan, boolean expressions short-circuit:
- **`B -> B1 aur M B2` (Logical AND)**:
  $$B.\text{truelist} = B_2.\text{truelist}$$
  $$B.\text{falselist} = \text{merge}(B_1.\text{falselist}, B_2.\text{falselist})$$
  $$\text{backpatch}(B_1.\text{truelist}, M.\text{label})$$
  If $B_1$ evaluates to false, execution bypasses $B_2$ immediately to $B.\text{falselist}$.

- **`B -> B1 ya M B2` (Logical OR)**:
  $$B.\text{truelist} = \text{merge}(B_1.\text{truelist}, B_2.\text{truelist})$$
  $$B.\text{falselist} = B_2.\text{falselist}$$
  $$\text{backpatch}(B_1.\text{falselist}, M.\text{label})$$
  If $B_1$ evaluates to true, execution bypasses $B_2$ immediately to $B.\text{truelist}$.

- **`B -> ulta B1` (Logical NOT)**:
  $$B.\text{truelist} = B_1.\text{falselist}$$
  $$B.\text{falselist} = B_1.\text{truelist}$$

```
                +---------------------------------------+
                |     B1 aur B2 Short-Circuit Flow      |
                +---------------------------------------+
                                    |
                               [ Eval B1 ]
                               /         \
                      (true)  /           \  (false)
                             v             \
                       [ M: Eval B2 ]       \
                       /            \        |
              (true)  /              \       | (false)
                     v                v      v
              [ then_block ]       [ else_block / exit ]
```

### 3.4 Value Materialization
When a boolean condition is assigned to a variable rather than used as a branch predicate (e.g., `banao sach flag = x > 10 aur y < 20;`), `_materialize_bool_expr` uses backpatching to assign an explicit temporary value:
```text
(000)     if x > 10 goto L0
(001)     goto L1
(002) L0:
(003)     if y < 20 goto L2
(004)     goto L1
(005) L2:
(006)     t0 = 1
(007)     goto L3
(008) L1:
(009)     t0 = 0
(010) L3:
(011)     flag = t0
```

---

## 4. Control Flow and Statement Translation

### 4.1 Conditional Ladders (`agar` / `warna agar` / `warna`)
Each branch condition generates a backpatched `truelist` pointing to its body and a `falselist` pointing to the next condition evaluation label. At the conclusion of each block, an unconditional jump is gathered into `exit_jumps`, which is backpatched to the ladder's exit label once all branches have been emitted.

### 4.2 Switch-Case Statements (`chuno`)
The selector expression is evaluated once into a temporary or identifier. Successive equality checks (`IF_EQ`) test each `surat` value and jump to the corresponding case label. A final unconditional jump branches to `baaqi` (default) or the exit label.
- **Fallthrough**: Case blocks are emitted consecutively without implicit jump barriers. If a case omits `roko;`, control flows directly into the subsequent case block.
- **Break (`roko`)**: Jumps directly to `end_lbl` via the generator's `break_stack`.

### 4.3 Iteration Constructs
1. **`dohrao (init; cond; step) { body }` (for loop)**:
   - Emits `init`.
   - Emits `cond_lbl`: tests condition with backpatching to `body_lbl` and `end_lbl`.
   - Emits `body_lbl`: translates body statements.
   - Emits `step_lbl`: translates step increment.
   - Emits `goto cond_lbl`.
   - Emits `end_lbl`: target for loop termination and `roko`.
2. **`jabtak (cond) { body }` (while loop)**:
   - Emits `cond_lbl`, tests condition.
   - Emits `body_lbl`, executes body, branches back to `cond_lbl`.
   - Emits `end_lbl`.
3. **`karo { body } jabtak (cond);` (do-while loop)**:
   - Emits `body_lbl`, executes body before condition.
   - Emits `cond_lbl`, tests condition jumping back to `body_lbl` on true, or falling through to `end_lbl` on false.

### 4.4 Arrays and Memory Addressing
Zubaan arrays store elements in contiguous 4-byte words. Array accesses $a[i]$ require address calculation:
$$\text{offset} = i \times 4$$
- **Array Read**:
  ```text
  t_off = i * 4
  t_val = a[t_off]
  ```
- **Array Write**:
  ```text
  t_off = i * 4
  a[t_off] = val
  ```
- **Compound Assignment (`a[i] += 1`)**:
  ```text
  t_off = i * 4
  curr = a[t_off]
  new_val = curr + 1
  a[t_off] = new_val
  ```

---

## 5. Canonical Program Translation (`examples/reference.zbn`)

### 5.1 Source Code
```zubaan
zubaan Demo {
    kaam jama(poora a, poora b) -> poora { wapis a + b; }

    kaam shuru() {
        banao poora[5] nums = [4, 8, 15, 16, 23];
        banao poora total = 0;
        dohrao (banao poora i = 0; i < 5; i = i + 1) {
            total = jama(total, nums[i]);
        }
        agar (total > 50 aur ulta (total == 0)) { likho("Total: ", total); }
        warna { likho("Small"); }

        banao poora choice;
        pucho(choice);
        chuno (choice) {
            surat 1: likho("One"); roko;
            surat 2: likho("Two"); roko;
            baaqi:   likho("Other");
        }
        karo { total = total - 10; } jabtak (total > 0);
    }
}
```

### 5.2 Generated Three-Address Code (Numbered Quadruples)
Running `python3 -m zubaan.cli examples/reference.zbn --tac`:

```text
--- Three-Address Code (TAC): reference.zbn (67 instructions) ---
(000) func begin jama
(001)     t0 = a + b
(002)     return t0
(003) func end jama
(004) func begin shuru
(005)     nums = alloc(poora, size=5)
(006)     t1 = 0 * 4
(007)     nums[t1] = 4
(008)     t2 = 1 * 4
(009)     nums[t2] = 8
(010)     t3 = 2 * 4
(011)     nums[t3] = 15
(012)     t4 = 3 * 4
(013)     nums[t4] = 16
(014)     t5 = 4 * 4
(015)     nums[t5] = 23
(016)     total = 0
(017)     i = 0
(018) L0:
(019)     if i < 5 goto L1
(020)     goto L3
(021) L1:
(022)     t6 = i * 4
(023)     t7 = nums[t6]
(024)     param total
(025)     param t7
(026)     t8 = call jama, 2
(027)     total = t8
(028) L2:
(029)     t9 = i + 1
(030)     i = t9
(031)     goto L0
(032) L3:
(033)     if total > 50 goto L4
(034)     goto L6
(035) L4:
(036)     if total == 0 goto L6
(037)     goto L5
(038) L5:
(039)     print 'Total: '
(040)     print total
(041)     goto L7
(042) L6:
(043)     print 'Small'
(044) L7:
(045)     read choice
(046)     if choice == 1 goto L9
(047)     if choice == 2 goto L10
(048)     goto L11
(049) L9:
(050)     print 'One'
(051)     goto L8
(052) L10:
(053)     print 'Two'
(054)     goto L8
(055) L11:
(056)     print 'Other'
(057) L8:
(058) L12:
(059)     t10 = total - 10
(060)     total = t10
(061) L13:
(062)     if total > 0 goto L12
(063)     goto L14
(064) L14:
(065)     return
(066) func end shuru
```

### 5.3 Triples Representation of Reference Program (Sample: Instructions 0–15)
```text
+-------+-------------+-------------+-------------+
| Index | Operator    | Argument 1  | Argument 2  |
+-------+-------------+-------------+-------------+
| (0)   | FUNC_BEGIN  | jama        | -           |
| (1)   | ADD         | a           | b           |
| (2)   | RETURN      | (1)         | -           |
| (3)   | FUNC_END    | jama        | -           |
| (4)   | FUNC_BEGIN  | shuru       | -           |
| (5)   | ALLOC_ARRAY | poora       | 5           |
| (6)   | MUL         | 0           | 4           |
| (7)   | ARRAY_WRITE | (6)         | 4           |
| (8)   | MUL         | 1           | 4           |
| (9)   | ARRAY_WRITE | (8)         | 8           |
| (10)  | MUL         | 2           | 4           |
| (11)  | ARRAY_WRITE | (10)        | 15          |
| (12)  | MUL         | 3           | 4           |
| (13)  | ARRAY_WRITE | (12)        | 16          |
| (14)  | MUL         | 4           | 4           |
| (15)  | ARRAY_WRITE | (14)        | 23          |
+-------+-------------+-------------+-------------+
```

---

## 6. Verification and Test Suite

Phase 5 introduces 15 dedicated integration tests in `tests/test_tac.py`, bringing the total project test suite to **89 tests**:

| Test Identifier | Category | Compiler Concept Verified |
|---|---|---|
| `test_tac_arithmetic_and_temporaries` | Expression IR | Operator precedence, temporaries, arithmetic operations (`+`, `-`, `*`, `/`, `%`, neg) |
| `test_tac_explicit_cast` | Type System IR | Emits `CAST` quadruple with source expression and target type |
| `test_tac_boolean_short_circuit_and` | Backpatching | `aur` backpatches false jumps directly to exit label |
| `test_tac_boolean_short_circuit_or` | Backpatching | `ya` backpatches true jumps directly to then label |
| `test_tac_boolean_materialization` | Backpatching | Materializes boolean expression into 0/1 assignment |
| `test_tac_if_else_if_else` | Control Flow | Multi-way conditional ladder with exit jump merging |
| `test_tac_switch_fallthrough_and_default` | Control Flow | Equality testing, default branching, and break jumps |
| `test_tac_for_loop` | Loops | Initialization, conditional jump, body, step, and loop back jump |
| `test_tac_while_and_do_while` | Loops | Pre-condition and post-condition loop jump sequencing |
| `test_tac_function_call_and_return` | Activation Records | `PARAM`, `CALL`, `RETURN`, `FUNC_BEGIN`, and `FUNC_END` |
| `test_tac_array_allocation_and_indexing` | Storage Allocation | Word-offset address calculation ($i \times 4$), `ALLOC_ARRAY`, `ARRAY_READ`, `ARRAY_WRITE` |
| `test_tac_compound_assignment` | Assignment IR | Compound expansion ($x \mathrel{+}= y$, $a[i] \mathrel{+}= y$) |
| `test_tac_io_statements` | I/O IR | Maps `likho` to `PRINT` and `pucho` to `READ` |
| `test_tac_triples_and_indirect_triples_formatting` | Representation | Validates Triples and Indirect Triples tabular renderers |
| `test_tac_all_five_valid_programs` | End-to-End | Verifies full TAC generation across all valid catalog programs |

### Live Test Execution
```text
$ pytest -v
============================== 89 passed in 0.42s ==============================
```
