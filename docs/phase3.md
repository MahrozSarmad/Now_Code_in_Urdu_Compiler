# Phase 3: Syntax Analysis & Parsing Theory

## 1. Overview & Scope
Phase 3 establishes the syntactic verification and AST generation pipeline for Zubaan. In accordance with university compiler construction curricula, this phase is partitioned into two distinct components:

1. **Phase 3a: Real Front-End Parser**:
   A hand-written, predictive **recursive-descent parser** for the complete Zubaan language defined in `grammar.bnf`. It builds a strongly typed Abstract Syntax Tree (AST), implements panic-mode error recovery with synchronization tokens, and reports multiple syntax errors in a single pass.
2. **Phase 3b: Parsing Theory Engine**:
   A general-purpose formal language toolkit running on arbitrary BNF grammars. It implements and demonstrates:
   - Left-recursion elimination and left-factoring.
   - Fixed-point FIRST and FOLLOW set computation.
   - LL(1) parsing table construction, conflict detection, and table-driven stack traces.
   - Operator-precedence parsing with relation matrices ($\lessdot, \doteq, \gtrdot$) and traces.
   - Shift-reduce parsing engine.
   - LR(0) canonical items, automaton generation (Mermaid), and ACTION/GOTO tables.
   - SLR(1), CLR(1), and LALR(1) table construction with conflict detection.
   - Classic conflict resolution benchmarks and empirical state-count comparisons.

---

## 2. Phase 3a: Real Front-End (Parser & AST)

### 2.1 Predictive Recursive-Descent Parsing
The parser (`src/zubaan/parser/recursive_descent.py`) is structured as a collection of mutually recursive procedures where every non-terminal in `grammar.bnf` maps directly to a parsing method.

- **Lookahead**: 1 token of lookahead (`_curr()`, `_peek()`) is sufficient to make deterministic branching decisions because Zubaan's grammar is left-factored and LL(1)-compatible.
- **Operator Precedence Stratification**: Expressions descend through strict precedence tiers (`logical_or` $\to$ `logical_and` $\to$ `equality` $\to$ `relational` $\to$ `additive` $\to$ `multiplicative` $\to$ `unary` $\to$ `postfix` $\to$ `primary`), guaranteeing that operator binding matches language specifications.

### 2.2 Panic-Mode Error Recovery
When an unexpected token is encountered, the parser records a `SyntaxDiagnostic` (with line and column coordinates) and initiates **panic-mode synchronization**:
1. It discards tokens until encountering a member of the **synchronization set**:
   $$\text{SYNC} = \{ ;, \}, \text{banao}, \text{kaam}, \text{agar}, \text{warna}, \text{chuno}, \text{surat}, \text{baaqi}, \text{dohrao}, \text{jabtak}, \text{karo}, \text{likho}, \text{pucho}, \text{roko}, \text{wapis}, \text{EOF} \}$$
2. Semicolons `;` are consumed, while statement-initiating keywords are preserved so the parser can resume analyzing the next statement cleanly.
3. This prevents cascading spurious errors and enables reporting multiple syntax faults in a single compilation run.

### 2.3 AST Architecture & Worked Example on Reference Program
Running `python -m zubaan.cli examples/reference.zbn --ast` parses the reference program and outputs the hierarchical AST:

```text
Program (name='Demo')
  FunctionDecl (name='jama', return_type='poora')
    Param (param_type='poora', name='a', is_array=False)
    Param (param_type='poora', name='b', is_array=False)
    Block
      ReturnStmt
        BinaryExpr (op='+')
          Identifier (name='a')
          Identifier (name='b')
  FunctionDecl (name='shuru', params=[], return_type='khali')
    Block
      VarDecl (var_type='poora', name='nums', array_size=5)
        ArrayLiteral
          IntLiteral (value=4)
          IntLiteral (value=8)
          IntLiteral (value=15)
          IntLiteral (value=16)
          IntLiteral (value=23)
      VarDecl (var_type='poora', name='total', array_size=None)
        IntLiteral (value=0)
      ForStmt
        VarDecl (var_type='poora', name='i', array_size=None)
          IntLiteral (value=0)
        BinaryExpr (op='<')
          Identifier (name='i')
          IntLiteral (value=5)
        AssignmentStmt (op='=')
          Identifier (name='i')
          BinaryExpr (op='+')
            Identifier (name='i')
            IntLiteral (value=1)
        Block
          AssignmentStmt (op='=')
            Identifier (name='total')
            CallExpr (callee='jama')
              Identifier (name='total')
              ArrayAccess (array='nums')
                Identifier (name='i')
      IfStmt (else_ifs=[])
        BinaryExpr (op='aur')
          BinaryExpr (op='>')
            Identifier (name='total')
            IntLiteral (value=50)
          UnaryExpr (op='ulta')
            BinaryExpr (op='==')
              Identifier (name='total')
              IntLiteral (value=0)
        Block
          PrintStmt
            StringLiteral (value='Total: ')
            Identifier (name='total')
        Block
          PrintStmt
            StringLiteral (value='Small')
      VarDecl (var_type='poora', name='choice', array_size=None, init=None)
      InputStmt
        Identifier (name='choice')
      SwitchStmt
        Identifier (name='choice')
        CaseClause
          IntLiteral (value=1)
          PrintStmt
            StringLiteral (value='One')
          BreakStmt
        CaseClause
          IntLiteral (value=2)
          PrintStmt
            StringLiteral (value='Two')
          BreakStmt
        Block
          PrintStmt
            StringLiteral (value='Other')
      DoWhileStmt
        Block
          AssignmentStmt (op='=')
            Identifier (name='total')
            BinaryExpr (op='-')
              Identifier (name='total')
              IntLiteral (value=10)
        BinaryExpr (op='>')
          Identifier (name='total')
          IntLiteral (value=0)
```

---

## 3. Phase 3b: Parsing Theory Engine

### 3.1 Grammar Transformations

#### 3.1.1 Left-Recursion Elimination
Left-recursion ($A \to A \alpha \mid \beta$) causes top-down LL parsers to loop infinitely. The algorithm rewrites it as:
$$A \to \beta A' \qquad A' \to \alpha A' \mid \varepsilon$$

**Demonstration on Expression Grammar**:
```text
Original Left-Recursive Grammar:
  E -> E + T | T
  T -> T * F | F
  F -> ( E ) | id

Rewritten Grammar (LL(1) compatible):
  E  -> T E'
  E' -> + T E' | ε
  T  -> F T'
  T' -> * F T' | ε
  F  -> ( E ) | id
```

#### 3.1.2 Left-Factoring
When two productions share a common prefix ($A \to \alpha \beta_1 \mid \alpha \beta_2$), the parser cannot decide which production to choose with 1 lookahead token. Left-factoring defers the decision:
$$A \to \alpha A' \qquad A' \to \beta_1 \mid \beta_2$$

**Demonstration on Statement Grammar**:
```text
Original Grammar:
  S -> agar ( E ) S warna S | agar ( E ) S | likho id

Left-Factored Grammar:
  S  -> agar ( E ) S S' | likho id
  S' -> warna S | ε
```

---

### 3.2 FIRST and FOLLOW Set Computation
Computed via iterative fixed-point analysis over the production rules:
- $\text{FIRST}(X)$ collects terminals that can initiate derivations from $X$.
- $\text{FOLLOW}(A)$ collects terminals that can immediately follow non-terminal $A$ in any valid sentential form.

**Table Output for Expression Grammar**:
```text
+--------------+-------------+--------------------+
| Non-Terminal | FIRST Set   | FOLLOW Set         |
+--------------+-------------+--------------------+
| <E>          | {"(", "id"} | {")", "+", $}      |
| <F>          | {"(", "id"} | {")", "*", "+", $} |
| <T>          | {"(", "id"} | {")", "*", "+", $} |
+--------------+-------------+--------------------+
```

---

### 3.3 LL(1) Table-Driven Predictive Parser
The LL(1) parsing table maps $(A, a)$ to the unique production $A \to \alpha$ to expand:
- If $a \in \text{FIRST}(\alpha)$, add $A \to \alpha$ to $M[A, a]$.
- If $\varepsilon \in \text{FIRST}(\alpha)$, add $A \to \alpha$ to $M[A, b]$ for each $b \in \text{FOLLOW}(A)$.

**Step-by-Step LL(1) Parse Trace for `"id + id * id"`**:
```text
+------+---------------------+--------------------------+-----------------------------+
| Step | Stack               | Input                    | Action                      |
+------+---------------------+--------------------------+-----------------------------+
| 1    | $ <E>               | "id" "+" "id" "*" "id" $ | Output <E> -> <T> <E>'      |
| 2    | $ <E>' <T>          | "id" "+" "id" "*" "id" $ | Output <T> -> <F> <T>'      |
| 3    | $ <E>' <T>' <F>     | "id" "+" "id" "*" "id" $ | Output <F> -> "id"          |
| 4    | $ <E>' <T>' "id"    | "id" "+" "id" "*" "id" $ | Match '"id"'                |
| 5    | $ <E>' <T>'         | "+" "id" "*" "id" $      | Output <T>' -> ε            |
| 6    | $ <E>'              | "+" "id" "*" "id" $      | Output <E>' -> "+" <T> <E>' |
| 7    | $ <E>' <T> "+"      | "+" "id" "*" "id" $      | Match '"+"'                 |
| 8    | $ <E>' <T>          | "id" "*" "id" $          | Output <T> -> <F> <T>'      |
| 9    | $ <E>' <T>' <F>     | "id" "*" "id" $          | Output <F> -> "id"          |
| 10   | $ <E>' <T>' "id"    | "id" "*" "id" $          | Match '"id"'                |
| 11   | $ <E>' <T>'         | "*" "id" $               | Output <T>' -> "*" <F> <T>' |
| 12   | $ <E>' <T>' <F> "*" | "*" "id" $               | Match '"*"'                 |
| 13   | $ <E>' <T>' <F>     | "id" $                   | Output <F> -> "id"          |
| 14   | $ <E>' <T>' "id"    | "id" $                   | Match '"id"'                |
| 15   | $ <E>' <T>'         | $                        | Output <T>' -> ε            |
| 16   | $ <E>'              | $                        | Output <E>' -> ε            |
| 17   | $                   | $                        | Accept                      |
+------+---------------------+--------------------------+-----------------------------+
```

---

### 3.4 Operator-Precedence Parsing
Operator precedence defines relations between adjacent terminals:
- $a \lessdot b$: $a$ yields precedence to $b$ (Shift)
- $a \doteq b$: $a$ has equal precedence to $b$
- $a \gtrdot b$: $a$ takes precedence over $b$ (Reduce handle)

**Operator Relation Matrix**:
```text
+----+---+---+---+---+----+---+---+---+
| Op | + | - | * | / | id | ( | ) | $ |
+----+---+---+---+---+----+---+---+---+
| +  | ⋗ | ⋗ | ⋖ | ⋖ | ⋖  | ⋖ | ⋗ | ⋗ |
| -  | ⋗ | ⋗ | ⋖ | ⋖ | ⋖  | ⋖ | ⋗ | ⋗ |
| *  | ⋗ | ⋗ | ⋗ | ⋗ | ⋖  | ⋖ | ⋗ | ⋗ |
| /  | ⋗ | ⋗ | ⋗ | ⋗ | ⋖  | ⋖ | ⋗ | ⋗ |
| id | ⋗ | ⋗ | ⋗ | ⋗ |    |   | ⋗ | ⋗ |
| (  | ⋖ | ⋖ | ⋖ | ⋖ | ⋖  | ⋖ | ≐ |   |
| )  | ⋗ | ⋗ | ⋗ | ⋗ |    |   | ⋗ | ⋗ |
| $  | ⋖ | ⋖ | ⋖ | ⋖ | ⋖  | ⋖ |   |   |
+----+---+---+---+---+----+---+---+---+
```

---

### 3.5 Bottom-Up Shift-Reduce Parsing & LR Automaton

```mermaid
stateDiagram-v2
    [*] --> I0
    I0: State 0\n[E' -> • <E>]\n[<E> -> • <E> "+" <T>]\n[<E> -> • <T>]
    I1: State 1\n[<F> -> "(" • <E> ")"]
    I2: State 2\n[<F> -> "id" •]
    I3: State 3\n[E' -> <E> •]\n[<E> -> <E> • "+" <T>]
    I4: State 4\n[<T> -> <F> •]
    I5: State 5\n[<E> -> <T> •]\n[<T> -> <T> • "*" <F>]
    I0 --> I1: "("
    I0 --> I2: "id"
    I0 --> I3: <E>
    I0 --> I4: <F>
    I0 --> I5: <T>
    I3 --> I7: "+"
    I5 --> I8: "*"
```

**SLR(1) Shift-Reduce Trace on `"id + id * id"`**:
```text
+------+-------------------------------------+--------------------------+------------------------------+
| Step | Stack State                         | Input                    | Action                       |
+------+-------------------------------------+--------------------------+------------------------------+
| 1    | (0)                                 | "id" "+" "id" "*" "id" $ | Shift '"id"' -> State 2      |
| 2    | 0 "id" (2)                          | "+" "id" "*" "id" $      | Reduce by <F> -> "id"        |
| 3    | 0 <F> (4)                           | "+" "id" "*" "id" $      | Reduce by <T> -> <F>         |
| 4    | 0 <T> (5)                           | "+" "id" "*" "id" $      | Reduce by <E> -> <T>         |
| 5    | 0 <E> (3)                           | "+" "id" "*" "id" $      | Shift '"+"' -> State 7       |
| 6    | 0 <E> 3 "+" (7)                     | "id" "*" "id" $          | Shift '"id"' -> State 2      |
| 7    | 0 <E> 3 "+" 7 "id" (2)              | "*" "id" $               | Reduce by <F> -> "id"        |
| 8    | 0 <E> 3 "+" 7 <F> (4)               | "*" "id" $               | Reduce by <T> -> <F>         |
| 9    | 0 <E> 3 "+" 7 <T> (10)              | "*" "id" $               | Shift '"*"' -> State 8       |
| 10   | 0 <E> 3 "+" 7 <T> 10 "*" (8)        | "id" $                   | Shift '"id"' -> State 2      |
| 11   | 0 <E> 3 "+" 7 <T> 10 "*" 8 "id" (2) | $                        | Reduce by <F> -> "id"        |
| 12   | 0 <E> 3 "+" 7 <T> 10 "*" 8 <F> (11) | $                        | Reduce by <T> -> <T> "*" <F> |
| 13   | 0 <E> 3 "+" 7 <T> (10)              | $                        | Reduce by <E> -> <E> "+" <T> |
| 14   | 0 <E> (3)                           | $                        | Accept                       |
+------+-------------------------------------+--------------------------+------------------------------+
```

---

### 3.6 Comparative Parser Power & Conflict Benchmarks

#### 1. LR(0) Conflict Resolved by SLR(1)
Consider the grammar:
$$S \to A a \mid B b \qquad A \to c \qquad B \to c$$
- **In LR(0)**: After seeing $c$, the state contains $[A \to c \cdot]$ and $[B \to c \cdot]$. LR(0) blindly reduces on all terminals, causing a **Reduce/Reduce conflict** on all symbols.
- **In SLR(1)**: $\text{FOLLOW}(A) = \{a\}$ and $\text{FOLLOW}(B) = \{b\}$. Because $\{a\} \cap \{b\} = \emptyset$, on seeing $a$ it reduces by $A \to c$, and on seeing $b$ it reduces by $B \to c$. **Zero conflicts**.

#### 2. SLR(1) Conflict Resolved by LALR(1) and CLR(1)
Consider the classic Dragon Book Example 4.48:
$$S \to L = R \mid R \qquad L \to * R \mid \text{id} \qquad R \to L$$
- **In SLR(1)**: In State 2 ($[S \to L \cdot = R]$ and $[R \to L \cdot]$), because $=\ \in \text{FOLLOW}(R)$, SLR cannot decide whether to shift $=$ or reduce $R \to L$, producing a **Shift/Reduce conflict**.
- **In CLR(1) and LALR(1)**: The exact lookahead for $[R \to L \cdot]$ is strictly $\{\$\}$, whereas $[S \to L \cdot = R]$ shifts on $=$. Because $\{\$\} \cap \{=\} = \emptyset$, **zero conflicts occur**.

#### 3. Empirical State Count Comparison
$$\mathbf{|Q_{LR(0)}| = |Q_{SLR(1)}| = |Q_{LALR(1)}| \le |Q_{CLR(1)}|}$$

```text
+-----------------------+--------------+---------------+----------------+---------------+
| Grammar               | LR(0) States | SLR(1) States | LALR(1) States | CLR(1) States |
+-----------------------+--------------+---------------+----------------+---------------+
| Expression Grammar    | 12           | 12            | 12             | 22            |
| LR(0) Fail / SLR Pass | 7            | 7             | 7              | 7             |
| SLR Fail / LALR Pass  | 10           | 10            | 10             | 14            |
+-----------------------+--------------+---------------+----------------+---------------+
```

---

## 4. Verification and Test Results

The comprehensive test suite in `tests/test_parser.py`, `tests/test_theory.py`, `tests/test_lexer.py`, and `tests/test_grammar.py` was executed with `pytest -v`:

- **Total Test Cases**: 55
- **Passing**: 55
- **Failing**: 0
- **Execution Time**: 0.26s

All 5 valid catalog programs parse into complete ASTs, and all 5 invalid syntax programs trigger descriptive diagnostics with source coordinates and recovery.
