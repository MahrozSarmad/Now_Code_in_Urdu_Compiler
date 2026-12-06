# Phase 4: Syntax-Directed Translation and Semantic Analysis

## 1. Overview & Scope
Semantic analysis bridges the syntactic representation (AST) with intermediate code generation. While the grammar guarantees valid phrasing, semantic analysis enforces language invariants that cannot be captured by context-free grammars (such as declare-before-use, type consistency, and scope isolation).

In Phase 4, we implemented:
1. **Scoped Symbol Table (Stack of Hash Tables)**: Full lexical scoping with nesting, shadowing, and `--sym` output.
2. **Static Type Checker**: Name equivalence for primitives, structural equivalence for arrays, implicit widening (`poora` $\to$ `asharia`), explicit casts, operator rules, and function signature verification.
3. **Function Overloading**: Overloading disambiguated by parameter type signatures with exact and widening resolution.
4. **Context-Sensitive Error Enforcement**: Detection of undeclared variables, duplicates in the same scope, invalid array indices, static bounds violations, break outside loops, and duplicate case labels.
5. **Directed Acyclic Graph (DAG) for Expressions**: Value numbering / hash-consing for Common Subexpression Elimination (CSE), with Mermaid rendering and tabular export.
6. **Syntax-Directed Definitions (SDD) & SDT Schemes**: S-attributed expression evaluation, L-attributed type declaration propagation with annotated parse trees, and embedded semantic translation actions.

---

## 2. Scoped Symbol Table Architecture

The symbol table (`src/zubaan/semantic/symbol_table.py`) manages symbols across nested lexical environments:
- **Scope 0 (Global)**: Holds global variable declarations and function signatures.
- **Scope 1 (Function)**: Holds formal parameters and top-level function local variables.
- **Scope 2+ (Block)**: Holds local variables inside `{ ... }` blocks (such as `for` loop variable initializers, `agar` branches, and nested scopes).

```
[ Global Scope (Level 0) ]
       ^
       | parent pointer
[ Function Scope: func_shuru (Level 1) ]
       ^
       | parent pointer
[ Block Scope: for_loop (Level 2) ]
```

### Symbol Record Attributes
Every symbol records:
- `name`: Identifier string.
- `symbol_type`: Formal `ZubaanType` (`poora`, `asharia`, `harf`, `lafz`, `sach`, `khali`, or array `T[N]`).
- `kind`: `VARIABLE`, `PARAMETER`, `FUNCTION`, or `ARRAY`.
- `scope_level`: Nesting depth integer.
- `line` & `column`: Source coordinates.
- `param_types` & `return_type`: Complete function signature.

### Symbol Table Dump on Canonical Reference Program
Running `python -m zubaan.cli examples/reference.zbn --sym`:

```text
+----------------------------+-------+------------+-----------+-----------------------------+----------+
| Scope                      | Level | Identifier | Kind      | Type / Signature            | Line:Col |
+----------------------------+-------+------------+-----------+-----------------------------+----------+
| global                     | 0     | jama       | FUNCTION  | (poora a, poora b) -> poora | 2:5      |
| global                     | 0     | shuru      | FUNCTION  | () -> khali                 | 4:5      |
| global.func_jama           | 1     | a          | PARAMETER | poora                       | 2:15     |
| global.func_jama           | 1     | b          | PARAMETER | poora                       | 2:24     |
| global.func_shuru          | 1     | nums       | ARRAY     | poora[5]                    | 5:9      |
| global.func_shuru          | 1     | total      | VARIABLE  | poora                       | 6:9      |
| global.func_shuru          | 1     | choice     | VARIABLE  | poora                       | 13:9     |
| global.func_shuru.for_loop | 2     | i          | VARIABLE  | poora                       | 7:17     |
+----------------------------+-------+------------+-----------+-----------------------------+----------+
```

---

## 3. Type Checking & Language Invariants

### 3.1 Type Equivalence and Conversions
1. **Primitive Types**: Name equivalence (`poora` == `poora`).
2. **Array Types**: Structural equivalence. An array expression `arr[i]` requires element type compatibility, and static initializers cannot exceed declared bounds.
3. **Implicit Widening**:
   $$\text{poora} \longrightarrow \text{asharia} \quad (\text{int} \to \text{float})$$
   Permitted automatically in assignments, function calls, and binary arithmetic expressions.
4. **Explicit Casting**:
   $$\text{poora}(expr), \quad \text{asharia}(expr), \quad \text{harf}(expr), \quad \text{lafz}(expr), \quad \text{sach}(expr)$$
   Narrowing (float $\to$ int) strictly requires explicit cast `poora(x)`.

### 3.2 Function Overloading Resolution
Functions can share the same name provided their formal parameter types differ:
1. **Pass 1**: The symbol table stores a list of overloaded `Symbol` entries under the same identifier name.
2. **Call-Site Resolution**:
   - **Step 1 (Exact Match)**: Look for candidate whose parameter types match the argument types exactly.
   - **Step 2 (Widened Match)**: If no exact match exists, look for a candidate where argument types can be widened (e.g. passing `poora` to `asharia`).
   - **Step 3 (Ambiguity / Error Check)**: If multiple candidates match or none match, report a descriptive diagnostic displaying available candidate signatures.

**Demonstration (`tests/valid/03_functions_overload.zbn`)**:
```zubaan
kaam hisab(poora x) -> poora { wapis x * 2; }
kaam hisab(asharia x) -> asharia { wapis x * 2.5; }
```
When invoked with `hisab(5)`, resolves to `(poora) -> poora`. When invoked with `hisab(4.0)`, resolves to `(asharia) -> asharia`.

---

## 4. Directed Acyclic Graphs (DAG) for Expressions

In compiler construction, expressions are represented as Directed Acyclic Graphs (DAGs) to identify and eliminate common subexpressions (CSE).

### Value Numbering & Hash-Consing
The DAG builder (`src/zubaan/semantic/dag.py`) maintains a hash map $\text{lookup}: (\text{operator}, \text{left\_id}, \text{right\_id}) \to \text{node\_id}$. When a recurring subexpression is encountered, the existing node is returned instead of allocating a duplicate.

### Example: Common Subexpression Sharing
For the expression:
$$(a + b * c) + (b * c)$$

```mermaid
---
title: Expression DAG (Common Subexpression Sharing)
---
graph TD
    N0["a (Node 0)"]
    N1["b (Node 1)"]
    N2["c (Node 2)"]
    N3["* (Node 3)"]
    N4["+ (Node 4)"]
    N5["+ (Node 5)"]
    N3 --> N1
    N3 --> N2
    N4 --> N0
    N4 --> N3
    N5 --> N4
    N5 --> N3
```

**DAG Node Table**:
```text
+---------+-------+------------+-------------+
| Node ID | Label | Left Child | Right Child |
+---------+-------+------------+-------------+
| 0       | a     | -          | -           |
| 1       | b     | -          | -           |
| 2       | c     | -          | -           |
| 3       | *     | 1          | 2           |
| 4       | +     | 0          | 3           |
| 5       | +     | 4          | 3           |
+---------+-------+------------+-------------+
```
Notice that **Node 3** ($b * c$) is computed once and referenced by both Node 4 and Node 5, eliminating redundant computation.

---

## 5. Syntax-Directed Definitions (SDD) & SDT Schemes

### 5.1 S-Attributed Definition (Synthesized Attributes)
An S-attributed SDD relies exclusively on synthesized attributes, permitting evaluation during a single bottom-up (post-order) traversal.

**Expression Evaluation SDD Table**:
```text
+-------------+-----------------------+---------------------+
| Production  | Semantic Rule         | Attribute Category  |
+-------------+-----------------------+---------------------+
| E -> E1 + T | E.val = E1.val + T.val | Synthesized (E.val) |
| E -> E1 - T | E.val = E1.val - T.val | Synthesized (E.val) |
| E -> T      | E.val = T.val         | Synthesized (E.val) |
| T -> T1 * F | T.val = T1.val * F.val | Synthesized (T.val) |
| T -> T1 / F | T.val = T1.val / F.val | Synthesized (T.val) |
| T -> F      | T.val = F.val         | Synthesized (T.val) |
| F -> ( E )  | F.val = E.val         | Synthesized (F.val) |
| F -> num    | F.val = num.lexval    | Synthesized (F.val) |
+-------------+-----------------------+---------------------+
```

**Annotated Parse Tree & Bottom-Up Evaluation Order for `"3 + 4 * 5"`**:
```text
 E [val=23] (Step 13)
  E [val=3] (Step 4)
    T [val=3] (Step 3)
      F [val=3] (Step 2)
        num [lexval=3, val=3] (Step 1)
  + (Step 5)
  T [val=20] (Step 12)
    T [val=4] (Step 8)
      F [val=4] (Step 7)
        num [lexval=4, val=4] (Step 6)
    * (Step 9)
    F [val=5] (Step 11)
      num [lexval=5, val=5] (Step 10)
```
- **Evaluation Order**: Step 1 $\to$ Step 2 $\to$ Step 3 $\to$ Step 4 $\to$ Step 6 $\to$ Step 7 $\to$ Step 8 $\to$ Step 10 $\to$ Step 11 $\to$ Step 12 $\to$ Step 13.

---

### 5.2 L-Attributed Definition (Inherited + Synthesized Attributes)
An L-attributed SDD permits inherited attributes that depend only on parent attributes or symbols to their left, evaluated in depth-first left-to-right order.

**Type Declaration SDD Table**:
```text
+--------------+-----------------------------------------+-----------------------------------+
| Production   | Semantic Rules                          | Attribute Categories              |
+--------------+-----------------------------------------+-----------------------------------+
| D -> T L     | L.in = T.type                           | L.in (Inherited)                  |
| T -> poora   | T.type = integer                        | T.type (Synthesized)              |
| T -> asharia | T.type = float                          | T.type (Synthesized)              |
| L -> L1 , id | L1.in = L.in; addType(id.entry, L.in)   | L1.in (Inherited), id.type (Action)|
| L -> id      | addType(id.entry, L.in)                 | id.type (Action)                  |
+--------------+-----------------------------------------+-----------------------------------+
```

**Annotated Parse Tree & Propagation Order for `"banao poora x, y, z"`**:
```text
 D
  T [lexeme=poora, type=poora] (Step 1)
  L [in=poora] (Step 2)
    L [in=poora] (Step 3)
      L [in=poora] (Step 4)
        id [name=x, type=poora] (Step 5)
      ,
      id [name=y, type=poora] (Step 6)
    ,
    id [name=z, type=poora] (Step 7)
```
- **Evaluation Sequence**:
  - Step 1: Synthesize `T.type = 'poora'`
  - Steps 2–4: Inherit `L.in = 'poora'` down the left spine
  - Steps 5–7: Execute `SymbolTable.addType(...)` for each variable identifier in left-to-right sequence.

---

### 5.3 SDT Scheme with Embedded Semantic Actions
```text
SDT Translation Scheme (Postfix Translation / AST Construction):
----------------------------------------------------------------
  E  -> T E'
  E' -> + T { print('+') } E'1
  E' -> - T { print('-') } E'1
  E' -> ε
  T  -> F T'
  T' -> * F { print('*') } T'1
  T' -> / F { print('/') } T'1
  T' -> ε
  F  -> ( E )
  F  -> id   { print(id.name) }
  F  -> num  { print(num.val) }
```

---

## 6. Verification and Test Results

The comprehensive test suite in `tests/test_semantic.py`, `tests/test_parser.py`, `tests/test_theory.py`, `tests/test_lexer.py`, and `tests/test_grammar.py` was executed with `pytest -v`:

- **Total Test Cases**: 74
- **Passing**: 74
- **Failing**: 0
- **Execution Time**: 0.35s

All 5 valid catalog programs pass semantic verification, and all 7 invalid semantic programs trigger descriptive diagnostics with line and column coordinates.
