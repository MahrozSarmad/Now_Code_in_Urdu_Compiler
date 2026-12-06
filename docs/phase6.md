# Phase 6: Intermediate Code Optimization

## 1. Overview & Scope
Code optimization transforms intermediate code into semantically equivalent, more efficient intermediate code. The objectives are to reduce instruction count, minimize runtime memory operations, eliminate redundant evaluations, and shorten execution paths.

In Phase 6, we implemented a full, production-grade optimization infrastructure for Zubaan:
1. **Basic Block Partitioning**: Dragon Book Algorithm 8.5 leader identification.
2. **Control Flow Graph (CFG)**: Graph construction with directed edges, predecessor/successor maps, dominator trees, natural loop detection, and Mermaid/DOT export.
3. **Iterative Data-Flow Analysis Framework**: Fixed-point solvers for forward **Reaching Definitions** and backward **Live Variables**.
4. **Ten Dedicated Optimization Passes**:
   - Constant Folding
   - Constant Propagation
   - Copy Propagation
   - Common Subexpression Elimination (CSE via DAG per basic block)
   - Algebraic Simplification & Strength Reduction
   - Dead-Code Elimination (via Live Variables Analysis)
   - Loop-Invariant Code Motion (LICM)
   - Induction-Variable Strength Reduction
   - Peephole Optimization (Sliding Window: branch condition inversion, redundant jumps)
   - Unreachable-Code Elimination (CFG reachability and dead instruction pruning)
5. **Iterative Pipeline**: Drives passes to a **fixed point** and records unified before/after diffs with summary tables.
6. **CLI Options**:
   - `--opt`: Generates optimized Three-Address Code.
   - `--show-opt`: Displays pass-by-pass unified diffs, convergence iterations, and summary tables.

---

## 2. Basic Blocks & Control Flow Graph (CFG)

### 2.1 Basic Block Identification (Dragon Book §8.4, Algorithm 8.5)
A basic block is a sequence of consecutive instructions that executes sequentially from entry to exit without branching or halting except at the terminal instruction.

**Leader Identification Rules**:
1. The first instruction of the TAC program is a leader.
2. Any instruction that is the target of a conditional or unconditional jump is a leader.
3. Any instruction immediately following a conditional or unconditional jump is a leader.
4. `FUNC_BEGIN` and `FUNC_END` define function boundary leaders.

### 2.2 Control Flow Graph Architecture
A CFG is a directed graph $G = (V, E)$ where vertices $V$ are basic blocks and edges $E$ represent control transfers:
- **Unconditional Jump (`JMP L`)**: An edge from block $B$ to the block starting with `L:`.
- **Conditional Jump (`IF_... L`)**: Two edges from block $B$:
  - A `true` branch to the block starting with `L:`.
  - A `false` branch falling through to block $B+1$.
- **Fallthrough**: When block $B$ does not end with a jump or return, an edge connects $B \to B+1$.
- **Return (`RETURN`)**: Terminal block with no inter-function successor edges.

### 2.3 Dominators and Natural Loops
- **Dominance**: Block $d$ dominates block $n$ ($d \text{ dom } n$) if every execution path from the CFG entry node to $n$ must pass through $d$.
  $$D(\text{entry}) = \{\text{entry}\}$$
  $$D(n) = \{n\} \cup \left( \bigcap_{p \in \text{Pred}(n)} D(p) \right) \quad \text{for } n \neq \text{entry}$$
- **Natural Loops**: Identified by **back-edges** $A \to B$ where $B \text{ dom } A$. $B$ is the loop header and $A$ is the loop tail. The loop contains all nodes that can reach $A$ without passing through $B$.

```mermaid
flowchart TD
    B0["<b>B0: Entry & Pre-header</b><br/>total = 0<br/>i = 0"]
    B1["<b>B1: Loop Header</b><br/>L0:<br/>if i >= 10 goto L3"]
    B2["<b>B2: Loop Body</b><br/>total = total + i<br/>i = i + 1<br/>goto L0"]
    B3["<b>B3: Exit Block</b><br/>L3:<br/>print total<br/>return"]

    B0 --> B1
    B1 -->|false / enter| B2
    B1 -->|true / exit| B3
    B2 -->|back-edge| B1
```

---

## 3. Iterative Data-Flow Analysis Framework

The optimizer implements classic data-flow solvers (`src/zubaan/optimizer/dataflow.py`) over CFGs.

### 3.1 Reaching Definitions (Forward, Any-Path Framework)
Determines which variable definitions may reach each point in the program.
- $\text{GEN}[B]$: Definitions generated in $B$ that reach the end of $B$.
- $\text{KILL}[B]$: Definitions of the same variables anywhere in the function killed by assignments in $B$.

$$\text{IN}[B] = \bigcup_{P \in \text{Pred}[B]} \text{OUT}[P]$$
$$\text{OUT}[B] = \text{GEN}[B] \cup (\text{IN}[B] \setminus \text{KILL}[B])$$

### 3.2 Live Variables (Backward, Any-Path Framework)
Determines whether the current value of a variable could be read along some future execution path.
- $\text{DEF}[B]$: Variables assigned in $B$ prior to any use in $B$.
- $\text{USE}[B]$: Variables read in $B$ prior to any assignment in $B$.

$$\text{OUT}[B] = \bigcup_{S \in \text{Succ}[B]} \text{IN}[S]$$
$$\text{IN}[B] = \text{USE}[B] \cup (\text{OUT}[B] \setminus \text{DEF}[B])$$

---

## 4. Optimization Passes Overview

| Pass | Type | Theory / Description | Example Transformation |
|---|---|---|---|
| **Constant Propagation** | Data-flow / Value flow | Propagates known constant values into subsequent operand uses. | `x = 10; y = x + 5` $\to$ `y = 10 + 5` |
| **Constant Folding** | Arithmetic / Logic | Evaluates constant expressions, casts, and static branches at compile time. | `t0 = 10 + 5` $\to$ `t0 = 15`<br/>`if 5 > 2 goto L` $\to$ `goto L` |
| **Copy Propagation** | Value flow | Replaces uses of copy-assigned variables `x = y` with `y`. | `t0 = a; t1 = t0 + b` $\to$ `t1 = a + b` |
| **Local CSE** | DAG / Value numbering | Eliminates redundant common subexpressions within each basic block. | `t0 = a + b; ... t1 = a + b` $\to$ `t1 = t0` |
| **Algebraic Simplification** | Algebraic identities | Identity elimination, zero properties, and strength reduction. | `x + 0` $\to$ `x`, `x * 1` $\to$ `x`<br/>`x * 2` $\to$ `x + x` (strength reduction) |
| **Dead-Code Elimination** | Liveness | Removes instructions whose defined variables are never live subsequently. | `dead = 100 * 2` (never read) $\to$ (deleted) |
| **LICM** | Loop / Dominance | Hoists loop-invariant computations out of natural loops into pre-headers. | Loop contains `inv = a * b` $\to$ hoisted before loop header |
| **Induction Variables** | Loop / Strength | Detects basic induction variables (`i = i + 1`) and strength-reduces derived IVs. | Multiplication in loop replaced with additions |
| **Peephole Optimization** | Window (Target prep) | Inverts conditional branch to eliminate jump-over-jump sequences; drops redundant jumps. | `if a < b goto L1; goto L2; L1:` $\to$ `if a >= b goto L2; L1:` |
| **Unreachable Code** | CFG Reachability | Prunes blocks unreachable from entry, dead code after unconditional jumps, and unused labels. | Dead branches and unreferenced labels dropped |

---

## 5. Pass Synergy & Fixed-Point Convergence

Optimization passes do not act in isolation; they exhibit powerful synergies where one pass creates opportunities for another:

```
[ Constant Propagation ] ---> [ Constant Folding ]
          ^                            |
          |                            v
[ Copy Propagation ] <------- [ Algebraic Simplification ]
          |                            |
          v                            v
[ Local CSE (DAG) ]          [ Dead-Code Elimination ]
                                       |
                                       v
                             [ Unreachable Code Elimination ]
```

### Iteration Trace on `tests/valid/02_arithmetic_casts.zbn`
Running `python3 -m zubaan.cli tests/valid/02_arithmetic_casts.zbn --show-opt`:

```text
=== Optimization Pipeline Summary ===
Initial Instructions: 22
Final Instructions:   9
Total Reduction:      13 (59.1%)
Iterations to Convergence: 6
+-----------+-----------------------+--------+-------+---------+
| Iteration | Pass Name             | Before | After | Removed |
+-----------+-----------------------+--------+-------+---------+
| 1         | Constant Propagation  | 22     | 22    | 0       |
| 1         | Constant Folding      | 22     | 22    | 0       |
| 1         | Copy Propagation      | 22     | 22    | 0       |
| 1         | Dead Code Elimination | 22     | 16    | 6       |
| 2         | Constant Propagation  | 16     | 16    | 0       |
| 2         | Constant Folding      | 16     | 16    | 0       |
| 2         | Dead Code Elimination | 16     | 12    | 4       |
| 3         | Constant Propagation  | 12     | 12    | 0       |
| 3         | Constant Folding      | 12     | 12    | 0       |
| 3         | Dead Code Elimination | 12     | 11    | 1       |
| 4         | Constant Propagation  | 11     | 11    | 0       |
| 4         | Constant Folding      | 11     | 11    | 0       |
| 4         | Dead Code Elimination | 11     | 10    | 1       |
| 5         | Constant Propagation  | 10     | 10    | 0       |
| 5         | Dead Code Elimination | 10     | 9     | 1       |
+-----------+-----------------------+--------+-------+---------+

--- Optimized Three-Address Code (TAC): 02_arithmetic_casts.zbn (9 instructions) ---
(000) func begin shuru
(001)     print 'c = '
(002)     print 15
(003)     print 'widened = '
(004)     print 10
(005)     print 'truncated = '
(006)     print 3
(007)     return
(008) func end shuru
```

---

## 6. Optimization Trace on Canonical Reference Program (`reference.zbn`)

Running `python3 -m zubaan.cli examples/reference.zbn --show-opt`:

```text
=== Optimization Pipeline Summary ===
Initial Instructions: 67
Final Instructions:   52
Total Reduction:      15 (22.4%)
Iterations to Convergence: 3
+-----------+------------------------------+--------+-------+---------+
| Iteration | Pass Name                    | Before | After | Removed |
+-----------+------------------------------+--------+-------+---------+
| 1         | Constant Folding             | 67     | 67    | 0       |
| 1         | Copy Propagation             | 67     | 67    | 0       |
| 1         | Peephole Optimization        | 67     | 63    | 4       |
| 1         | Unreachable Code Elimination | 63     | 57    | 6       |
| 2         | Constant Propagation         | 57     | 57    | 0       |
| 2         | Dead Code Elimination        | 57     | 52    | 5       |
+-----------+------------------------------+--------+-------+---------+
```

### Key Optimizations Observed:
1. **Array Element Initialization**: Constant folding and propagation converted byte offset computations `t1 = 0 * 4; nums[t1] = 4; t2 = 1 * 4; nums[t2] = 8` into direct constant address writes `nums[0] = 4; nums[4] = 8; nums[8] = 15; nums[12] = 16; nums[16] = 23;`. The temporaries $t_1 \dots t_5$ were completely purged by dead-code elimination.
2. **Peephole Branch Inversion**: Transformed loop condition `if i < 5 goto L1; goto L3; L1:` into a single inverted conditional jump `if i >= 5 goto L3;`, eliminating the redundant jump and the unreferenced label `L1:`.
3. **Boolean Short-Circuit Simplification**: Simplified `total > 50 aur ulta (total == 0)` into direct cascaded jumps, removing redundant intermediary labels.

---

## 7. Verification and Test Suite

Phase 6 adds 16 comprehensive unit and integration tests in `tests/test_optimizer.py`, bringing the total project test suite to **105 tests**:

| Test Function | Category | Compiler Concept Verified |
|---|---|---|
| `test_basic_block_identification` | Control Flow | Dragon Book Algorithm 8.5 leader rules |
| `test_cfg_construction_and_mermaid` | Graph Theory | Edges, successors, predecessors, Mermaid and DOT export |
| `test_dominator_tree_and_natural_loops` | Graph Theory | Dominator fixed-point equation, back-edges, loop detection |
| `test_dataflow_reaching_definitions` | Data-flow | Forward reaching definitions solver (GEN / KILL / IN / OUT) |
| `test_dataflow_live_variables` | Data-flow | Backward live variables solver (USE / DEF / IN / OUT) |
| `test_pass_constant_folding` | Transformation | Arithmetic, relational, logical, and cast constant folding |
| `test_pass_constant_propagation` | Transformation | Propagation of literals into operand uses |
| `test_pass_copy_propagation` | Transformation | Propagation of copies $x = y$ |
| `test_pass_local_cse` | Transformation | Value numbering / DAG common subexpression elimination |
| `test_pass_algebraic_simplification` | Transformation | Identities ($x+0, x*1, x-x$) and strength reduction ($x*2 \to x+x$) |
| `test_pass_dead_code_elimination` | Transformation | Purges dead definitions and self-copies |
| `test_pass_unreachable_code_elimination` | Transformation | Strips dead branches, unreachable blocks, and orphaned labels |
| `test_pass_licm` | Transformation | Hoists loop-invariant computations out of loop body into pre-header |
| `test_pass_peephole_optimization` | Transformation | Sliding window jump-over-jump condition inversion |
| `test_optimizer_pipeline_fixed_point` | Pipeline | Iterative driver to fixed-point convergence with diff auditing |
| `test_all_five_valid_programs_optimize_cleanly` | End-to-End | Validates optimization pipeline across all 5 catalog programs |

### Live Pytest Execution
```text
$ pytest -v
============================= 105 passed in 0.44s ==============================
```
