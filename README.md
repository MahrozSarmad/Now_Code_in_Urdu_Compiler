# Zubaan Compiler (زبان)
**An End-to-End Hand-Crafted Compiler & Academic Construction Toolkit in Python 3.11+**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Tests Passing](https://img.shields.io/badge/tests-132%20passed-brightgreen.svg)](#8-running-tests)
[![Zero Parser Generators](https://img.shields.io/badge/dependencies-standard%20library%20only-orange.svg)](#hard-rules--engineering-standards)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

---

## 1. Executive Summary

**Zubaan** (`.zbn`) is a statically typed programming language combining Roman-Urdu keywords with C-style structured block syntax. This project is a complete, production-grade educational compiler engineered strictly from first principles for a university Compiler Construction curriculum.

### Hard Rules & Engineering Standards
1. **Zero External Parser Generators**: Strictly **no** Lex, Flex, Yacc, Bison, PLY, or ANTLR. The lexer, recursive-descent parser, parsing theory engine, semantic analyzer, optimizer, register allocator, and target code generator are entirely hand-crafted using Python's standard library.
2. **Single Source of Truth**: [grammar.bnf](file:///home/mahroz-sarmad/Desktop/cc_project/grammar.bnf) is the absolute specification for the language syntax. The parser, parsing theory module, and documentation conform strictly to it.
3. **Rigorous Diagnostic Tracking**: Every lexical, syntax, and semantic error includes 1-based `line` and `column` numbers, offending source snippets with caret pointers, and explanatory error messages. Panic-mode recovery continues parsing to report multiple errors.
4. **Pedagogical Visibility**: Every phase is demonstrable via dedicated CLI switches, ASCII tables, diff audits, Graphviz DOT/Mermaid diagrams, and an interactive Web Visualizer.

---

## 2. Compiler Pipeline Architecture

```mermaid
flowchart TD
    SRC["Zubaan Source (.zbn)"] --> PH2["Phase 2: Lexical Analysis<br/>(TwoBufferStream + DFAs)"]
    PH2 --> TOKS["Token Stream<br/>(TokenType, Lexeme, Line, Col)"]
    TOKS --> PH3["Phase 3a: Recursive-Descent Parser<br/>(Panic-Mode Recovery)"]
    TOKS -.-> PH3B["Phase 3b: Parsing Theory Engine<br/>(LL(1), LR(0), SLR, CLR, LALR)"]
    PH3 --> AST["Abstract Syntax Tree (AST)<br/>(ast_nodes.py)"]
    AST --> PH4["Phase 4: Semantic Analysis<br/>(TypeChecker + Scoped SymbolTable)"]
    PH4 --> DAG["Expression DAG / Types Validated"]
    DAG --> PH5["Phase 5: Intermediate Code Gen<br/>(TAC Quadruples + Backpatching)"]
    PH5 --> TAC["Three-Address Code (TAC)<br/>(Quadruples, Triples, Indirect Triples)"]
    TAC --> PH6["Phase 6: Code Optimization<br/>(CFG + Fixed-Point Pass Pipeline)"]
    PH6 --> OPT_TAC["Optimized TAC<br/>(Dead code, CSE, Folded, LICM)"]
    OPT_TAC --> PH7A["Phase 7a: Code Generator<br/>(Linear Scan Register Allocator)"]
    PH7A --> ASM["Target Assembly<br/>(8-Register Zubaan ISA)"]
    ASM --> PH7B["Phase 7b: Zubaan VM<br/>(Bytecode/Assembly Runtime Engine)"]
    ASM --> PH8["Phase 8: Web Visualizer<br/>(--export-json & HTML5 Dashboard)"]
```

---

## 3. The Zubaan Language

Zubaan pairs Roman-Urdu keywords with rigorous C-like block semantics. Blocks **always require braces** (`{ ... }`), eliminating the classic dangling-else ambiguity by syntactic design.

### Syntax Quick Reference

| Language Feature | Zubaan Syntax | Description |
|---|---|---|
| **Program Wrapper** | `zubaan ProgramName { ... }` | Program namespace wrapper |
| **Data Types** | `poora`, `asharia`, `harf`, `lafz`, `sach`, `khali` | int, float, char, string, bool, void |
| **Boolean Literals** | `sahi`, `ghalat` | true, false |
| **Variable Declaration** | `banao poora count = 10;` | `banao Type name [= expr];` |
| **Fixed-Size Arrays** | `banao poora[5] arr = [1, 2, 3, 4, 5];` | 0-indexed contiguous array |
| **If / Else-If / Else** | `agar (x > 0) {} warna agar (x == 0) {} warna {}` | Mandatory braces |
| **Switch-Case** | `chuno (val) { surat 1: ... roko; baaqi: ... }` | Evaluates integer selector |
| **For Loop** | `dohrao (banao poora i = 0; i < 10; i = i + 1) {}` | `(init; cond; step)` |
| **While Loop** | `jabtak (cond) {}` | Entry-condition loop |
| **Do-While Loop** | `karo {} jabtak (cond);` | Exit-condition loop |
| **Functions** | `kaam add(poora a, poora b) -> poora { wapis a + b; }` | Statically typed parameters & return |
| **Entry Point** | `kaam shuru() { ... }` | Program execution entry point |
| **I/O Built-ins** | `likho(a, b, "text");` / `pucho(x);` | Print stream / console input |
| **Logical Operators** | `aur` (AND), `ya` (OR), `ulta` (NOT) | Short-circuit boolean semantics |
| **Arithmetic / Relational** | `+ - * / %`, `> < >= <= == !=` | Left-associative expressions |
| **Comments** | `# single line` and `#* multi line *#` | Stripped during scanning |

### Complete Reference Program (`examples/reference.zbn`)
```zubaan
zubaan Demo {
    kaam jama(poora a, poora b) -> poora {
        wapis a + b;
    }

    kaam shuru() {
        banao poora[5] nums = [4, 8, 15, 16, 23];
        banao poora total = 0;
        dohrao (banao poora i = 0; i < 5; i = i + 1) {
            total = jama(total, nums[i]);
        }
        agar (total > 50 aur ulta (total == 0)) {
            likho("Total: ", total);
        } warna {
            likho("Small");
        }

        banao poora choice;
        pucho(choice);
        chuno (choice) {
            surat 1: likho("One"); roko;
            surat 2: likho("Two"); roko;
            baaqi:   likho("Other");
        }
        karo {
            total = total - 10;
        } jabtak (total > 0);
    }
}
```

---

## 4. Repository Structure

```
cc_project/
├── grammar.bnf                        # Single source of truth: 64 non-terminals, 138 productions
├── README.md                          # Master project documentation
├── pyproject.toml                     # Pytest configuration
├── docs/                              # In-depth phase documentation
│   ├── phase1.md                      # Specification, grammar, Chomsky hierarchy, ambiguities
│   ├── phase2.md                      # Lexer, DFAs, Mermaid diagrams, buffer architecture
│   ├── phase3.md                      # Recursive-descent parser & Parsing Theory Engine
│   ├── phase4.md                      # Scoped symbol table, type checking, SDDs, DAG
│   ├── phase5.md                      # Intermediate code generation (TAC, Triples, Backpatching)
│   ├── phase6.md                      # CFG, natural loops, 10 optimization passes, diff audits
│   ├── phase7.md                      # 8-register target ISA, linear scan regalloc, Zubaan VM
│   └── phase8.md                      # JSON exporter schema & Visualizer Web UI
├── src/zubaan/
│   ├── lexer/                         # Phase 2: tokens.py, dfa.py, lexer.py, errors.py
│   ├── parser/                        # Phase 3a: recursive_descent.py, ast_nodes.py
│   ├── theory/                        # Phase 3b: first_follow.py, ll1.py, lr0.py, slr.py,
│   │                                  #   clr.py, lalr.py, shift_reduce.py, operator_precedence.py
│   ├── semantic/                      # Phase 4: symbol_table.py, type_checker.py, dag.py, sdd.py
│   ├── ir/                            # Phase 5: tac.py, tac_generator.py
│   ├── optimizer/                     # Phase 6: basic_blocks.py, cfg.py, dataflow.py, passes/*.py
│   ├── codegen/                       # Phase 7: isa.py, register_allocator.py, codegen.py
│   ├── vm/                            # Phase 7: vm.py (Register-based virtual machine runtime)
│   ├── exporter.py                    # Phase 8: Comprehensive compiler pipeline JSON serializer
│   └── cli.py                         # Unified compiler driver CLI
├── tests/                             # Comprehensive test suite (132 tests)
│   ├── valid/                         # Valid test catalog (.zbn)
│   ├── invalid/                       # Invalid programs testing error detection & reporting
│   ├── test_grammar.py                # BNF validation tests
│   ├── test_lexer.py                  # Lexical DFA and tokenization tests
│   ├── test_parser.py                 # Parsing and panic recovery tests
│   ├── test_theory.py                 # LL/LR/Precedence theory tests
│   ├── test_semantic.py               # Scope, type checking, overloading tests
│   ├── test_tac.py                    # TAC generation and backpatching tests
│   ├── test_optimizer.py              # CFG, data-flow, pass pipeline tests
│   ├── test_codegen.py                # Register allocation and assembly tests
│   ├── test_vm.py                     # VM execution and cycle cost tests
│   └── test_visualizer.py             # Phase 8 JSON export and asset tests
├── examples/                          # Sample Zubaan programs
│   ├── reference.zbn                  # Canonical language demonstration program
│   └── optimizations/                 # 9 specialized optimization test cases
└── visualizer/                        # Phase 8 Interactive Web Visualizer
    ├── index.html                     # Responsive single-page dashboard
    ├── style.css                      # Modern dark-mode stylesheet
    ├── app.js                         # Visualizer frontend engine & VM stepper
    ├── samples.js                     # Pre-bundled offline dataset of catalog programs
    └── data/                          # Standalone exported JSON states
```

---

## 5. Command-Line Interface (CLI)

The Zubaan compiler provides a unified CLI driver:

```bash
python -m zubaan.cli <file.zbn> [OPTIONS]
```

### Options & Phase Flags

| Flag | Phase | Description |
|---|---|---|
| `--tokens` | Phase 2 | Print the complete token table (Index, Type, Lexeme, Line:Col, Literal). |
| `--ast` | Phase 3a | Print the indented Abstract Syntax Tree. |
| `--sym` | Phase 4 | Print the scoped Symbol Table across all lexical environments. |
| `--tac` | Phase 5 | Print numbered Three-Address Code (TAC) Quadruples. |
| `--opt` | Phase 6 | Print optimized Three-Address Code after fixed-point passes. |
| `--show-opt` | Phase 6 | Print pass-by-pass before/after diffs and optimization summary table. |
| `--asm` | Phase 7 | Print target assembly instructions with static cycle costs. |
| `--run` | Phase 7 | Execute generated code on the register-based Zubaan VM. |
| `--trace` | Phase 7 | Print instruction-by-instruction execution trace of VM registers. |
| `--export-json <file>` | Phase 8 | Serialize complete compiler state into a structured JSON file. |

### CLI Usage Examples

#### 1. Compile and Run the Reference Program
```bash
python -m zubaan.cli examples/reference.zbn --run
```

#### 2. Inspect Scoped Symbol Table and Types
```bash
python -m zubaan.cli examples/reference.zbn --sym
```

#### 3. View Pass-by-Pass Optimization Diffs
```bash
python -m zubaan.cli examples/reference.zbn --show-opt
```

#### 4. View Generated Target Assembly Instructions
```bash
python -m zubaan.cli examples/reference.zbn --asm
```

#### 5. Step-by-Step Cycle Execution Trace
```bash
python -m zubaan.cli examples/reference.zbn --run --trace
```

#### 6. Export Full State for the Web Visualizer
```bash
python -m zubaan.cli examples/reference.zbn --export-json visualizer/reference.json
```

---

## 6. Parsing Theory Engine CLI

A dedicated module provides automated parsing theory algorithms on arbitrary context-free grammars:

```bash
python -m zubaan.theory <grammar_file> [OPTIONS]
```

### Available Theory Flags
- `--first-follow`: Compute and print FIRST and FOLLOW sets.
- `--left-recursion`: Eliminate immediate left-recursion.
- `--left-factor`: Perform left-factoring.
- `--ll1`: Construct LL(1) parsing table and detect conflicts.
- `--lr0`: Construct LR(0) canonical collection of item sets and automaton.
- `--slr`: Construct SLR(1) parsing table with FOLLOW-based lookaheads.
- `--clr`: Construct canonical CLR(1) parsing table with explicit lookahead propagation.
- `--lalr`: Merge compatible CLR(1) item cores to construct LALR(1) table.
- `--operator-precedence`: Generate operator precedence relations (`<·`, `·>`, `≐`).
- `--parse "<sentence>"`: Perform table-driven parse trace showing stack, input buffer, and actions.

```bash
# Example: Generate FIRST/FOLLOW and SLR(1) table for an expression grammar
python -m zubaan.theory examples/expr_grammar.txt --first-follow --slr --parse "id + id * id"
```

---

## 7. Interactive Web Visualizer (`visualizer/`)

The visualizer provides an interactive graphical interface for demonstrations and viva presentations.

### How to Launch

#### Method 1: Direct File Open (Offline, Zero Config)
Simply open `visualizer/index.html` in any browser:
```bash
xdg-open visualizer/index.html
```
The pre-bundled `samples.js` file allows immediate exploration of all five valid catalog programs with zero CORS restrictions.

#### Method 2: Local HTTP Server
```bash
cd visualizer
python3 -m http.server 8000
```
Navigate to `http://localhost:8000`.

### Visualizer Features
1. **Source Code**: Syntax-highlighted Zubaan code with line numbers.
2. **Lexer Tokens**: Filterable table with category pills (Keywords, Identifiers, Literals, Operators, Delimiters).
3. **AST Tree**: Collapsible hierarchical tree graph with node attributes and source coordinates.
4. **Symbol Table**: Scoped symbol table filterable by lexical environment.
5. **TAC & IR**: Numbered Quadruples, Triples table, and Indirect Triples table.
6. **CFG & Loops**: Visual control flow graph rendered with Mermaid.js, basic block inspector, dominators ($idom$), and natural loop detection.
7. **Optimizer Pipeline**: Fixed-point pass-by-pass diff viewer (red deletions, green additions) and reduction metrics.
8. **Target Assembly**: Generated Zubaan ISA assembly, cycle costs, and Poletto & Sarkar linear scan register allocation tables.
9. **VM Stepper**: Interactive debugger with Play/Pause, Step Forward/Back, live register inspection (`R0`–`R7`, `SP`, `FP`, `PC`, `CMP`), stack memory viewer, and simulated terminal console output.

---

## 8. Running Tests

The test suite includes **132 automated tests** across 10 test modules:

```bash
pytest -v
```

### Test Coverage Summary

```
============================= test session starts ==============================
collected 132 items

tests/test_grammar.py        12 passed  (BNF validation, Chomsky, ambiguities)
tests/test_lexer.py          21 passed  (DFAs, double buffer, tokens, errors)
tests/test_parser.py         10 passed  (Recursive-descent, panic recovery)
tests/test_theory.py         12 passed  (FIRST/FOLLOW, LL(1), LR(0), SLR, CLR, LALR)
tests/test_semantic.py       19 passed  (Type checking, overloading, SDD, DAG)
tests/test_tac.py            15 passed  (TAC generation, backpatching, triples)
tests/test_optimizer.py      16 passed  (CFG, dominators, dataflow, 10 passes)
tests/test_codegen.py         8 passed  (Linear scan regalloc, spills, ISA)
tests/test_vm.py             11 passed  (Execution, cycles, calling conventions)
tests/test_visualizer.py      8 passed  (JSON exporter, schema validation, assets)

============================= 132 passed in 0.93s ==============================
```

---

## 9. Viva Voce & Academic Defense Guide

### Core Conceptual Questions & Zubaan Implementations

#### 1. Why is Zubaan's syntax Context-Free, but the complete language Context-Sensitive?
- **Context-Free**: The syntactic structure (matching braces, expression precedence, statement nesting) is fully captured by the Context-Free Grammar in `grammar.bnf` and parsed by a pushdown automaton (or recursive-descent call stack).
- **Context-Sensitive**: Properties such as *declare-before-use*, *type compatibility*, *matching argument counts in function calls*, and *break statements inside loops* cannot be recognized by context-free grammars (pumping lemma for CFLs). These are enforced in Phase 4 Semantic Analysis via the `SymbolTable` and `TypeChecker`.

#### 2. How is the Dangling-Else Problem Solved?
In standard C/Pascal, `if (c1) if (c2) s1 else s2` is syntactically ambiguous. In Zubaan, **every block must be enclosed in braces** (`{ ... }`). The production `agar_bayan ::= "agar" "(" expr ")" block ("warna" "agar" "(" expr ")" block)* ("warna" block)?` is completely unambiguous.

#### 3. How Does Panic-Mode Error Recovery Work?
When the recursive-descent parser encounters an unexpected token:
1. It records a `SyntaxError` with line and column coordinates.
2. It enters panic mode, skipping tokens until it finds a **synchronization token** (e.g. `;`, `}`, `warna`, `kaam`, `banao`, `dohrao`, `jabtak`).
3. It resumes normal parsing from the enclosing statement or block, allowing the compiler to report multiple distinct syntax errors in a single pass.

#### 4. How Does Function Overloading Resolution Work?
Functions sharing an identifier are stored as overloaded symbol groups in `Scope`. When a call `name(arg1, arg2)` is analyzed:
1. Candidate functions with matching parameter counts are collected.
2. The compiler attempts an **exact parameter type match**.
3. If no exact match is found, it attempts a match via **implicit widening** (`poora` $\to$ `asharia`).
4. If multiple candidates widen equally, an `AmbiguousCallError` is reported.
5. In Phase 5 (TAC), overloaded functions undergo **name mangling** (e.g., `jama__poora_poora`) so that intermediate jumps and assembly calls are deterministic.

#### 5. How Does Boolean Backpatching Work in Phase 5?
Rather than allocating temporary variables and branch chains during boolean parsing, the compiler maintains `truelist` and `falselist` lists of unresolved jump instructions (Dragon Book §6.7). When the target label becomes known (e.g., upon entering the body block or following `warna`), the unresolved instruction targets are **backpatched** in a single pass.

#### 6. How Does the Linear Scan Register Allocator Work?
Zubaan implements Poletto & Sarkar's $O(V)$ Linear Scan algorithm:
1. Computes live intervals $[start, end]$ for all variables.
2. For variables referenced inside loops, extends intervals to the loop back-edge to avoid premature eviction.
3. For variables live across function `CALL` instructions, allocates stack spill locations `[FP - offset]` to protect caller values from callee clobbering.
4. Active intervals are sorted by start position; when all allocatable registers (`R1`–`R5`) are exhausted, the variable with the latest expiration date is spilled to the stack frame.

---

## 10. Authors & Acknowledgments

- **Author**: Mahroz Sarmad
- **Institution**: University Compiler Construction Course Project
- **Language**: Python 3.11+
- **References**:
  - Aho, Lam, Sethi, Ullman (*Compilers: Principles, Techniques, and Tools*, 2nd Edition - The Dragon Book)
  - Cooper and Torczon (*Engineering a Compiler*, 2nd Edition)
  - Poletto and Sarkar (*Linear Scan Register Allocation*, ACM TOPLAS 1999)
