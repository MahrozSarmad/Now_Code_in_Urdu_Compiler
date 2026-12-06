# Phase 8: Web Visualizer, JSON Exporter & Project Wrap-Up

## 1. Architectural Overview & Compiler Concept

### The Role of Intermediate State Serialization in Modern Compilers
In production and research compilers (e.g., LLVM, GCC, Roslyn, Clang), compiler stages are typically black boxes unless explicitly instrumented. To debug complex optimization passes, explain compiler decisions, or power Language Server Protocol (LSP) and interactive IDE tools, modern compilers provide **Intermediate State Serialization**.

Phase 8 implements a full compiler state exporter and an interactive web visualizer for the **Zubaan** compiler:
1. **JSON Pipeline Exporter (`--export-json`)**: Captures the exact programmatic state of all compiler data structures across all eight phases into a unified, machine-readable JSON schema.
2. **Visualizer Web UI (`visualizer/`)**: A client-side, zero-dependency interactive dashboard enabling instructors, students, and viva examiners to inspect:
   - Token stream with lexical coordinates and categories.
   - Abstract Syntax Tree (AST) with interactive node folding.
   - Scoped Symbol Table across nested lexical environments.
   - Three-Address Code (TAC) in Quadruples, Triples, and Indirect Triples.
   - Control Flow Graphs (CFG) with natural loop detection and dominator trees rendered via Mermaid.js.
   - Fixed-point optimization pass diffs and instruction reduction metrics.
   - Target machine code (Zubaan ISA) and Poletto & Sarkar linear scan register allocation tables.
   - Live Virtual Machine (VM) execution stepper with register and memory inspection.

```mermaid
flowchart LR
    ZBN["Source (.zbn)"] --> CLI["zubaan.cli"]
    CLI --> Exp["zubaan.exporter"]
    Exp --> JSON["compiler_state.json"]
    JSON --> WebUI["Visualizer Dashboard (visualizer/)"]
    WebUI --> T1["Tokens Table"]
    WebUI --> T2["Collapsible AST"]
    WebUI --> T3["Scoped Symbol Table"]
    WebUI --> T4["TAC & Triples"]
    WebUI --> T5["CFG & Dominators"]
    WebUI --> T6["Optimizer Diffs"]
    WebUI --> T7["Target Assembly"]
    WebUI --> T8["Interactive VM Stepper"]
```

---

## 2. JSON Schema Specification

The `--export-json <output.json>` command writes a single JSON object containing nine root sections:

| Root Key | Type | Description |
|---|---|---|
| `metadata` | `Object` | Compiler version, source filename, absolute path, line count, export timestamp. |
| `source` | `Object` | Raw source code string and array of lines. |
| `tokens` | `Object` | Array of serialized `Token` objects (index, type, lexeme, literal, line, column, category). |
| `ast` | `Object` | Hierarchical JSON dictionary representing the AST root node, plus formatted pretty text. |
| `symbol_table` | `Object` | Lexical scopes hierarchy, list of recorded symbols (name, kind, type, signature, coordinates), and aligned ASCII table. |
| `tac` | `Object` | Unoptimized TAC quadruples, formatted numbered TAC, Triples table, Indirect Triples table, and CFG graphs per function. |
| `optimizations` | `Object` | Pass reports, before/after counts, instructions removed, percentage reduction, pass diffs, optimized TAC, and optimized CFG. |
| `assembly` | `Object` | Target assembly instructions (PC, opcode, operands, static cycles, comments), total static cycles, and linear scan register allocation tables. |
| `vm_simulation` | `Object` | Pre-simulated execution trace steps, register values per cycle, memory stack samples, and terminal output. |

### Example JSON Schema Snippet
```json
{
  "metadata": {
    "compiler": "Zubaan Compiler v1.0",
    "source_filename": "reference.zbn",
    "source_path": "/home/.../examples/reference.zbn",
    "lines_of_code": 22,
    "exported_at": "2026-11-14T06:42:36.795642+00:00"
  },
  "tokens": {
    "count": 174,
    "token_list": [
      {
        "index": 0,
        "type": "ZUBAAN",
        "lexeme": "zubaan",
        "literal": null,
        "line": 1,
        "column": 1,
        "length": 6,
        "category": "Keyword"
      }
    ]
  },
  "ast": {
    "root": {
      "node_type": "Program",
      "line": 1,
      "column": 1,
      "name": "Demo",
      "declarations": [...]
    }
  },
  "tac": {
    "instruction_count": 67,
    "instructions": [...],
    "cfg": {
      "shuru": {
        "function_name": "shuru",
        "mermaid": "flowchart TD\n...",
        "blocks": [...],
        "loops": [{"header": 4, "tail": 8, "blocks": [4, 5, 6, 7, 8]}]
      }
    }
  },
  "optimizations": {
    "initial_count": 67,
    "final_count": 52,
    "instructions_removed": 15,
    "reduction_percentage": 22.39,
    "iterations": 2,
    "reports": [...]
  },
  "assembly": {
    "instruction_count": 108,
    "total_cycles": 158,
    "register_allocations": {
      "shuru": {
        "frame_size": 20,
        "spill_count": 5,
        "var_locations": {"nums": "[FP - 4]", "total": "R1", "i": "R2"}
      }
    }
  },
  "vm_simulation": {
    "total_steps": 289,
    "total_cycles": 412,
    "stdout": "Total: 66\nOne\n",
    "steps": [...]
  }
}
```

---

## 3. Web Visualizer Dashboard Architecture

The visualizer located in `visualizer/` is a self-contained web application:
- `index.html`: Responsive HTML5 layout with dark-mode GitHub-themed styling.
- `style.css`: Clean CSS using flexbox, CSS grid, and high-contrast accessibility colors.
- `app.js`: Pure JavaScript frontend engine managing data loading, tab views, filtering, tree rendering, and the step debugger.
- `samples.js`: Auto-bundled pre-compiled JSON snapshots of all 5 catalog valid programs (`01_reference`, `02_arithmetic_casts`, `03_functions_overload`, `04_control_flow`, `05_arrays_io`) allowing immediate offline inspection without requiring an HTTP server.

### Visualizer Features by Phase

#### Tab 1: Source Code
- Syntax-highlighted Zubaan code.
- Line numbers with line-by-line inspection.
- Keywords highlighted in coral red, strings in light blue, comments in gray.

#### Tab 2: Lexical Analysis (Phase 2)
- Interactive token table (Index, Category, Token Type, Lexeme, Literal, Line:Col).
- Real-time search filter by lexeme or token type.
- Category pills filter (All, Keywords, Identifiers, Literals, Operators, Delimiters).

#### Tab 3: Abstract Syntax Tree (Phase 3a)
- Interactive collapsible node tree: click any node to expand or collapse subtrees.
- Displays node types (`Program`, `FunctionDecl`, `ForLoop`, `BinaryOp`), source line coordinates, and attributes.
- Toggle between interactive tree view and indented plaintext view.

#### Tab 4: Scoped Symbol Table (Phase 4)
- Filter by scope level (Global scope, function scopes, nested block scopes).
- Table showing identifier name, kind badge (`VARIABLE`, `PARAMETER`, `FUNCTION`, `ARRAY`), formal type signature, and source coordinates.
- Aligned ASCII table export.

#### Tab 5: Intermediate Code (TAC) (Phase 5)
- View selector for the three standard intermediate forms:
  1. **Quadruples (Numbered TAC)**: Explicit `(op, arg1, arg2, result)` format.
  2. **Triples Table**: Position-referenced `(op, arg1, arg2)` format.
  3. **Indirect Triples**: Pointer array indexing into triple table.

#### Tab 6: Control Flow Graph & Dominators (Phase 6)
- Function dropdown selector (`shuru`, `jama`, etc.).
- Mermaid.js flowchart rendering basic blocks, true/false conditional branch edges, and jump edges.
- Basic block inspector: Leader instruction, block instructions, predecessors, successors, dominators, and immediate dominator ($idom$).
- Natural loop detector identifying back-edges ($tail \to header$) and loop body block sets.

#### Tab 7: Code Optimization Pipeline (Phase 6)
- Summary KPI cards: Initial instructions, optimized instructions, delta removed, percentage reduction, and fixed-point iterations.
- Optimization Summary Table.
- Pass-by-pass diff viewer: unified red/green diffs showing instructions folded, propagated, or eliminated by each pass.
- Side-by-side comparison of unoptimized vs optimized TAC.

#### Tab 8: Target Assembly & Register Allocation (Phase 7)
- Complete target machine code listing with PC, opcode, operands, static cycle costs, and instruction comments.
- Poletto & Sarkar Linear Scan Register Allocation table showing variable live intervals $[start, end]$, length, assigned register (`R0`–`R5`) or stack spill slot (`[FP - offset]`), frame size, and spill count.

#### Tab 9: Virtual Machine Execution Stepper & Debugger (Phase 7)
- Interactive runtime debugger:
  - **Play / Pause**: Automated execution stepping at configurable speed (Slow: 600ms, Normal: 300ms, Fast: 100ms).
  - **Step Forward / Step Back**: Cycle-by-cycle manual stepper.
  - **Reset**: Return to initial state.
- Live architectural register display: `R0`–`R7`, `SP`, `FP`, `PC`, `CMP` condition flag.
- Instruction pointer sync: highlights the active instruction in the Assembly tab matching current `PC`.
- Simulated console output: real-time terminal display showing `likho()` output.
- Memory inspector: dynamic view of stack memory slots around `SP` and `FP`.

---

## 4. Usage Instructions

### 1. Exporting Any Zubaan Program to JSON
```bash
python -m zubaan.cli examples/reference.zbn --export-json visualizer/my_program.json
```

### 2. Launching the Web Visualizer
You can view the visualizer in any web browser using either of two methods:

#### Method A: Direct File Open (Offline, Zero Setup)
Simply open `visualizer/index.html` in your browser (e.g. Chrome, Firefox, Safari, Edge):
```bash
xdg-open visualizer/index.html
# or
google-chrome visualizer/index.html
```
The pre-bundled `samples.js` immediately loads all 5 catalog programs in the dropdown menu without CORS restrictions. To inspect a newly compiled file, click **"Load State JSON"** and choose your exported `.json` file.

#### Method B: Local HTTP Server
```bash
cd visualizer
python3 -m http.server 8000
```
Then navigate to `http://localhost:8000` in your web browser.

---

## 5. Verification & Test Suite

The visualizer and exporter are verified by `tests/test_visualizer.py`:
- `test_visualizer_assets_exist`: Confirms all HTML, CSS, JS, and sample assets are present.
- `test_exporter_complete_schema_on_reference_program`: Verifies that all 9 root sections conform strictly to the specification and contain live data.
- `test_cli_export_json_flag`: Confirms CLI invocation creates the expected JSON artifact.
- `test_export_all_catalog_valid_programs`: Parametrized test asserting that all 5 catalog valid programs compile and serialize cleanly to JSON.

All 132 tests pass cleanly across the compiler test suite.
