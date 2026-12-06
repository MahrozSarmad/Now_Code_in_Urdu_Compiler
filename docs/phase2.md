# Phase 2: Lexical Analysis

## 1. Overview & Scope
Lexical analysis (scanning) is the first phase of the Zubaan compiler. Its primary objective is to transform an unstructured sequence of source code characters into a discrete stream of atomic, syntactically meaningful units called **Tokens**.

In this phase, we implemented:
1. Formal regular expression specifications for every lexical token class.
2. A generic **Table-Driven DFA engine** and formal automata for identifiers, numbers, strings, characters, operators, and comments.
3. A hand-written scanner utilizing the classical **two-buffer scheme with sentinels** (Dragon Book §3.2) for efficient input streaming.
4. Robust source coordinate tracking (`line`, `column`) for all tokens and diagnostics.
5. Strict **keyword reservation** (keywords are never classified as identifiers).
6. Comprehensive **lexical error reporting and recovery**, covering illegal characters, unterminated literals/comments, malformed numbers, and oversized identifiers.
7. CLI integration with the `--tokens` flag producing an aligned tabular dump.

---

## 2. Token Class Specifications & Regular Expressions

The table below lists all token classes in Zubaan with their formal regular expressions:

| Token Category | Token Type | Formal Regular Expression (POSIX-style) | Example Lexemes | Description / Semantic Interpretation |
|---|---|---|---|---|
| **Program Wrapper** | `ZUBAAN` | `zubaan` | `zubaan` | Program/module declaration keyword |
| **Declaration** | `BANAO` | `banao` | `banao` | Variable/array declaration |
| **Functions** | `KAAM` | `kaam` | `kaam` | Function declaration |
| | `WAPIS` | `wapis` | `wapis` | Return statement |
| | `KHALI` | `khali` | `khali` | Void type return specifier |
| **Type Keywords** | `POORA` | `poora` | `poora` | 32-bit signed integer type |
| | `ASHARIA` | `asharia` | `asharia` | IEEE 754 floating-point type |
| | `HARF` | `harf` | `harf` | Character type |
| | `LAFZ` | `lafz` | `lafz` | String type |
| | `SACH` | `sach` | `sach` | Boolean type |
| **Boolean Literals** | `SAHI` | `sahi` | `sahi` | Boolean `true` literal |
| | `GHALAT` | `ghalat` | `ghalat` | Boolean `false` literal |
| **Conditionals** | `AGAR` | `agar` | `agar` | If-conditional keyword |
| | `WARNA` | `warna` | `warna` | Else / Else-if keyword |
| **Switch-Case** | `CHUNO` | `chuno` | `chuno` | Switch selection construct |
| | `SURAT` | `surat` | `surat` | Case label |
| | `BAAQI` | `baaqi` | `baaqi` | Default label |
| | `ROKO` | `roko` | `roko` | Break statement |
| **Loops** | `DOHRAO` | `dohrao` | `dohrao` | For-loop construct |
| | `JABTAK` | `jabtak` | `jabtak` | While condition keyword |
| | `KARO` | `karo` | `karo` | Do-while loop keyword |
| **I/O Builtins** | `LIKHO` | `likho` | `likho` | Standard output (print) |
| | `PUCHO` | `pucho` | `pucho` | Standard input (scan) |
| **Logical Keywords** | `AUR` | `aur` | `aur` | Logical AND (`&&`) |
| | `YA` | `ya` | `ya` | Logical OR (`\|\|`) |
| | `ULTA` | `ulta` | `ulta` | Logical NOT (`!`) |
| **Identifiers** | `IDENTIFIER` | `[A-Za-z_][A-Za-z0-9_]*` | `total`, `jama`, `nums` | User-defined variable/function names (max 128 chars) |
| **Numeric Literals** | `INT_LITERAL` | `[0-9]+` | `0`, `42`, `1000` | Signed/unsigned integers |
| | `FLOAT_LITERAL` | `[0-9]+\.[0-9]+` | `3.14`, `0.5`, `100.0` | Floating-point decimal constants |
| **Character Literals** | `CHAR_LITERAL` | `'([^'\\\n\r] \| \\ [nrt\\'"0])'` | `'a'`, `'\n'`, `'\\'` | Single-character literal |
| **String Literals** | `STRING_LITERAL` | `"([^"\\\n\r] \| \\ [nrt\\'"0])*"` | `"Total: "`, `"One"` | Double-quoted character strings |
| **Arithmetic Operators**| `PLUS`, `MINUS`, `STAR`, `SLASH`, `PERCENT` | `\+`, `-`, `\*`, `/`, `%` | `+`, `-`, `*`, `/`, `%` | Arithmetic operations |
| **Relational Operators**| `EQ_EQ`, `NOT_EQ`, `LESS`, `LESS_EQ`, `GREATER`, `GREATER_EQ` | `==`, `!=`, `<`, `<=`, `>`, `>=` | `==`, `<=`, `>` | Relational comparison operations |
| **Assignment Operators**| `ASSIGN`, `PLUS_ASSIGN`, `MINUS_ASSIGN`, `STAR_ASSIGN`, `SLASH_ASSIGN` | `=`, `\+=`, `-=`, `\*=`, `/=` | `=`, `+=`, `-=` | Simple and compound assignment |
| **Function Arrow** | `ARROW` | `->` | `->` | Return type indicator |
| **Delimiters** | `LPAREN`, `RPAREN`, `LBRACE`, `RBRACE`, `LBRACKET`, `RBRACKET`, `SEMICOLON`, `COLON`, `COMMA` | `\(`, `\)`, `\{`, `\}`, `\[`, `\]`, `;`, `:`, `,` | `{`, `}`, `[`, `]`, `;` | Syntax delimiters and grouping |
| **Comments (Ignored)** | - | Line: `#[^\n]*`<br>Block: `\#\*.*?\*\#` | `# comment`<br>`#* block *#` | Discarded by lexer; coordinates preserved |

---

## 3. Finite Automata & DFA State Diagrams

In compiler construction, regular languages are recognized by Deterministic Finite Automata $M = (Q, \Sigma, \delta, q_0, F)$. The table-driven DFA module (`src/zubaan/lexer/dfa.py`) encapsulates this formal model.

### 3.1 Identifiers and Reserved Keywords DFA
Matches `[A-Za-z_][A-Za-z0-9_]*`. Upon reaching state $S_1$, a hash-table lookup against the reserved keyword dictionary determines whether the token is a keyword or an `IDENTIFIER`.

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: letter, _
    S1 --> S1: letter, digit, _
    S1 --> [*]: accept (IDENTIFIER)
```

### 3.2 Integers and Floats DFA
Enforces that a decimal point `.` must be preceded and immediately followed by at least one digit.

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: digit
    S1 --> S1: digit
    S1 --> S2: .
    S2 --> S3: digit
    S3 --> S3: digit
    S1 --> [*]: accept (INT_LITERAL)
    S3 --> [*]: accept (FLOAT_LITERAL)
```

### 3.3 String Literals DFA
Handles escape sequences like `\n`, `\t`, `\"`. Non-terminated strings (hitting newline or EOF before `"`) trigger a lexical error.

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: \"
    S1 --> S1: char
    S1 --> S2: \
    S2 --> S1: esc_char
    S1 --> S3: \"
    S3 --> [*]: accept (STRING_LITERAL)
```

### 3.4 Character Literals DFA
Requires exactly one character or a single valid escape sequence between single quotes `'`.

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: '
    S1 --> S2: char
    S1 --> S3: \
    S3 --> S2: esc_char
    S2 --> S4: '
    S4 --> [*]: accept (CHAR_LITERAL)
```

### 3.5 Operators and Delimiters DFA
Implements **maximal munch** to distinguish between single-character operators and multi-character operators (e.g. `+` vs `+=`, `-` vs `->` vs `-=`, `=` vs `==`).

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S10: +
    S10 --> S11: =
    S0 --> S20: -
    S20 --> S21: =
    S20 --> S22: >
    S0 --> S30: *
    S30 --> S31: =
    S0 --> S40: /
    S40 --> S41: =
    S0 --> S50: %
    S0 --> S60: =
    S60 --> S61: =
    S0 --> S70: !
    S70 --> S71: =
    S0 --> S80: <
    S80 --> S81: =
    S0 --> S90: >
    S90 --> S91: =
    S10 --> [*]: accept (PLUS)
    S11 --> [*]: accept (PLUS_ASSIGN)
    S20 --> [*]: accept (MINUS)
    S21 --> [*]: accept (MINUS_ASSIGN)
    S22 --> [*]: accept (ARROW)
    S30 --> [*]: accept (STAR)
    S31 --> [*]: accept (STAR_ASSIGN)
    S40 --> [*]: accept (SLASH)
    S41 --> [*]: accept (SLASH_ASSIGN)
    S50 --> [*]: accept (PERCENT)
    S60 --> [*]: accept (ASSIGN)
    S61 --> [*]: accept (EQ_EQ)
    S71 --> [*]: accept (NOT_EQ)
    S80 --> [*]: accept (LESS)
    S81 --> [*]: accept (LESS_EQ)
    S90 --> [*]: accept (GREATER)
    S91 --> [*]: accept (GREATER_EQ)
```

### 3.6 Comments DFA
Differentiates between line comments (`# ... \n`) and multi-line block comments (`#* ... *#`).

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: #
    S1 --> S2: *
    S1 --> S5: other
    S5 --> S5: non_newline
    S5 --> S6: \n
    S2 --> S2: non_star
    S2 --> S3: *
    S3 --> S2: non_hash_non_star
    S3 --> S3: *
    S3 --> S4: #
    S4 --> [*]: accept (BLOCK_COMMENT)
    S6 --> [*]: accept (LINE_COMMENT)
```

---

## 4. Input Buffering Architecture (Dragon Book §3.2)

Compilers frequently process multi-megabyte source files where individual system calls to read single characters would introduce significant I/O latency. To resolve this, Zubaan implements a **Two-Buffer Scheme with Sentinels**.

```
+-----------------------------------+---+-----------------------------------+---+
|       Buffer 1 (N chars)          |EOF|       Buffer 2 (N chars)          |EOF|
+-----------------------------------+---+-----------------------------------+---+
                                      ^                                       ^
                                  Sentinel 1                              Sentinel 2
```

### Operational Algorithm:
1. Two contiguous memory blocks of size $N + 1$ are allocated (`buffer_1` and `buffer_2`).
2. The final character of each buffer is permanently initialized to the sentinel character (`\0`).
3. The forward pointer advances through the active buffer until it hits a sentinel (`\0`):
   - **Case A**: Sentinel is at index $N$ in `buffer_1` $\implies$ switch active buffer to `buffer_2`, asynchronously load the next $N$ characters of source text into `buffer_2`, and reset the pointer to index 0 of `buffer_2`.
   - **Case B**: Sentinel is at index $N$ in `buffer_2` $\implies$ switch active buffer to `buffer_1`, load the next $N$ characters into `buffer_1`, and reset pointer to 0.
   - **Case C**: Sentinel is reached before index $N$ $\implies$ the input stream has reached true `EOF`.
4. This ensures that the inner loop of the scanner performs only **one test per character** (checking for the sentinel) rather than two tests (checking buffer bounds and checking character values).

---

## 5. Lexical Error Handling & Recovery

Lexical errors are categorized with exact line and column numbers. The compiler does not abort upon the first error; instead, it logs the diagnostic and resumes scanning from the next character:

1. **Illegal Character**: Detects symbols not in the Zubaan alphabet (e.g. `$`, `@`, `~`).
2. **Unterminated String Literal**: Triggered when a newline or EOF occurs before a closing `"`.
3. **Unterminated Character Literal**: Triggered by unclosed `'`, empty `''`, or multi-character literals.
4. **Unterminated Block Comment**: Triggered when `#*` reaches EOF without a matching `*#`.
5. **Malformed Numeric Literal**: Detects trailing decimal points (`99.`) and multiple decimal points (`12.34.56`).
6. **Identifier Too Long**: Enforces the architectural limit of 128 characters per identifier.

### Sample Diagnostic Output:
```text
[Lexical Error] Line 4, Column 21: Illegal character '$' (ASCII 36)
    banao poora $price = 100;
                ^
```

---

## 6. Worked Example: Tokenizing the Canonical Reference Program

Running `python -m zubaan.cli examples/reference.zbn --tokens` produces 174 tokens. Below is an excerpt:

```text
--- Lexical Token Stream: reference.zbn (174 tokens) ---
+----------------+-----------+------+--------+---------------+
| Token Type     | Lexeme    | Line | Column | Literal Value |
+----------------+-----------+------+--------+---------------+
| ZUBAAN         | zubaan    | 1    | 1      | -             |
| IDENTIFIER     | Demo      | 1    | 8      | -             |
| LBRACE         | {         | 1    | 13     | -             |
| KAAM           | kaam      | 2    | 5      | -             |
| IDENTIFIER     | jama      | 2    | 10     | -             |
| LPAREN         | (         | 2    | 14     | -             |
| POORA          | poora     | 2    | 15     | -             |
| IDENTIFIER     | a         | 2    | 21     | -             |
| COMMA          | ,         | 2    | 22     | -             |
| POORA          | poora     | 2    | 24     | -             |
| IDENTIFIER     | b         | 2    | 30     | -             |
| RPAREN         | )         | 2    | 31     | -             |
| ARROW          | ->        | 2    | 33     | -             |
| POORA          | poora     | 2    | 36     | -             |
| LBRACE         | {         | 2    | 42     | -             |
| WAPIS          | wapis     | 2    | 44     | -             |
| IDENTIFIER     | a         | 2    | 50     | -             |
| PLUS           | +         | 2    | 52     | -             |
| IDENTIFIER     | b         | 2    | 54     | -             |
| SEMICOLON      | ;         | 2    | 55     | -             |
| RBRACE         | }         | 2    | 57     | -             |
| ...            | ...       | ...  | ...    | ...           |
| EOF            |           | 23   | 1      | -             |
+----------------+-----------+------+--------+---------------+
```

---

## 7. Verification and Test Results

A full test suite in `tests/test_lexer.py` and `tests/test_grammar.py` was executed with `pytest -v`:

- **Total Test Cases**: 33
- **Passed**: 33
- **Failed**: 0
- **Warnings**: 0

All 5 valid programs pass tokenization with 0 errors, and all 6 invalid lexical test programs are correctly flagged with descriptive diagnostics and source location pointers.
