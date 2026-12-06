"""Hand-written Scanner with Two-Buffer Input Scheme and Sentinel for Zubaan.

Compiler Construction Concepts:
1. Input Buffering (Dragon Book §3.2):
   Uses a pair of N-character buffers alternating with a sentinel EOF character.
   This minimizes I/O overhead and cleanly decouples scanning from memory limits.
2. Maximal Munch (Longest Match):
   The lexer greedily matches the longest sequence of characters that forms a valid token.
3. Keyword Reservation:
   Identifiers that match reserved language words are mapped to dedicated TokenTypes
   and never classified as user identifiers.
4. Lexical Error Recovery:
   When an illegal character or malformed token is encountered, the scanner records
   a detailed diagnostic (with line and column) and continues scanning to surface all
   lexical faults in a single compilation pass.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from zubaan.lexer.errors import (
    IdentifierTooLongError,
    IllegalCharacterError,
    LexicalError,
    MalformedNumberError,
    UnterminatedBlockCommentError,
    UnterminatedCharError,
    UnterminatedStringError,
)
from zubaan.lexer.tokens import KEYWORDS, Token, TokenType


SENTINEL = "\0"
DEFAULT_BUFFER_SIZE = 4096
MAX_IDENTIFIER_LENGTH = 128


class TwoBufferStream:
    """Two-buffer scheme with sentinels for compiler input streams.

    Layout:
      [ Buffer 1 (N characters) | SENTINEL ] [ Buffer 2 (N characters) | SENTINEL ]

    The stream alternates loading into buffer 1 and buffer 2 as the forward pointer
    advances across buffer boundaries.
    """

    def __init__(self, source_text: str, buffer_size: int = DEFAULT_BUFFER_SIZE):
        self.source = source_text
        self.buffer_size = max(4, buffer_size)
        self.source_len = len(source_text)
        self.source_pos = 0  # Position in original source

        # Allocate two buffers, each of size (buffer_size + 1) for the sentinel
        self.buffer_1: list[str] = [""] * (self.buffer_size + 1)
        self.buffer_2: list[str] = [""] * (self.buffer_size + 1)
        self.buffer_1[self.buffer_size] = SENTINEL
        self.buffer_2[self.buffer_size] = SENTINEL

        self.active_buffer: int = 1
        self.forward_idx: int = 0
        self.is_eof: bool = False

        # Pre-fill buffer 1
        self._load_buffer(1)

    def _load_buffer(self, buf_num: int) -> None:
        """Read the next chunk of source text into the specified buffer."""
        target_buf = self.buffer_1 if buf_num == 1 else self.buffer_2
        chunk = self.source[self.source_pos : self.source_pos + self.buffer_size]
        self.source_pos += len(chunk)

        for i, ch in enumerate(chunk):
            target_buf[i] = ch
        for i in range(len(chunk), self.buffer_size):
            target_buf[i] = SENTINEL

    def next_char(self) -> str:
        """Advance and return the character at the forward pointer.

        Handles buffer boundary crossing and sentinel checks.
        """
        if self.is_eof:
            return SENTINEL

        curr_buf = self.buffer_1 if self.active_buffer == 1 else self.buffer_2
        ch = curr_buf[self.forward_idx]

        if ch == SENTINEL:
            # Check if this sentinel is at the end of the current buffer
            if self.forward_idx == self.buffer_size:
                # Switch to other buffer
                if self.active_buffer == 1:
                    self.active_buffer = 2
                    self._load_buffer(2)
                else:
                    self.active_buffer = 1
                    self._load_buffer(1)
                self.forward_idx = 0
                return self.next_char()
            else:
                # Sentinel before end of buffer indicates true EOF
                self.is_eof = True
                return SENTINEL

        self.forward_idx += 1
        return ch

    def peek_char(self) -> str:
        """Look at the current character without advancing."""
        if self.is_eof:
            return SENTINEL
        curr_buf = self.buffer_1 if self.active_buffer == 1 else self.buffer_2
        ch = curr_buf[self.forward_idx]
        if ch == SENTINEL:
            if self.forward_idx == self.buffer_size:
                # Peek into the other buffer
                next_buf = self.buffer_2 if self.active_buffer == 1 else self.buffer_1
                # If next buffer isn't loaded with current source chunk, inspect source directly
                if self.source_pos < self.source_len:
                    return self.source[self.source_pos]
                return SENTINEL
            return SENTINEL
        return ch


class Lexer:
    """Hand-written lexical analyzer for the Zubaan programming language.

    Features:
      - Two-buffer streaming with sentinel.
      - Line and column tracking for every token and error.
      - Reserved keyword resolution.
      - Panic-mode error accumulation and recovery.
    """

    def __init__(
        self,
        source: str,
        buffer_size: int = DEFAULT_BUFFER_SIZE,
        max_id_length: int = MAX_IDENTIFIER_LENGTH,
    ):
        self.source = source
        self.stream = TwoBufferStream(source, buffer_size=buffer_size)
        self.max_id_length = max_id_length

        self.line: int = 1
        self.column: int = 1
        self.tokens: list[Token] = []
        self.errors: list[LexicalError] = []

        self._current_char: str = self.stream.next_char()

    def _advance(self) -> str:
        """Consume current character, update (line, column), and fetch next."""
        prev = self._current_char
        if prev == "\n":
            self.line += 1
            self.column = 1
        elif prev != SENTINEL:
            self.column += 1

        self._current_char = self.stream.next_char()
        return prev

    def _peek(self) -> str:
        """Return the next character without consuming."""
        return self._current_char

    def _get_source_line(self, line_num: int) -> Optional[str]:
        """Fetch the source code line for diagnostics."""
        lines = self.source.splitlines()
        if 0 < line_num <= len(lines):
            return lines[line_num - 1]
        return None

    def tokenize(self) -> tuple[list[Token], list[LexicalError]]:
        """Tokenize the entire source text, returning (tokens, errors)."""
        while self._peek() != SENTINEL:
            ch = self._peek()

            # 1. Skip whitespace
            if ch in (" ", "\t", "\r", "\n"):
                self._advance()
                continue

            # 2. Comments (# line or #* block *#)
            if ch == "#":
                self._handle_comment()
                continue

            # 3. String literals ("...")
            if ch == '"':
                self._handle_string()
                continue

            # 4. Character literals ('...')
            if ch == "'":
                self._handle_char()
                continue

            # 5. Numeric literals ([0-9]+ or [0-9]+.[0-9]+)
            if ch.isdigit():
                self._handle_number()
                continue

            # 6. Identifiers and Keywords ([A-Za-z_][A-Za-z0-9_]*)
            if ch.isalpha() or ch == "_":
                self._handle_identifier_or_keyword()
                continue

            # 7. Operators and Delimiters
            if self._handle_operator_or_delimiter():
                continue

            # 8. Unrecognized illegal character
            start_line, start_col = self.line, self.column
            bad_char = self._advance()
            src_line = self._get_source_line(start_line)
            self.errors.append(
                IllegalCharacterError(bad_char, start_line, start_col, source_line=src_line)
            )

        # Append EOF token
        self.tokens.append(
            Token(
                type=TokenType.EOF,
                lexeme="",
                literal=None,
                line=self.line,
                column=self.column,
                length=0,
            )
        )
        return self.tokens, self.errors

    def _handle_comment(self) -> None:
        """Handle line comments (# ...) and block comments (#* ... *#)."""
        start_line, start_col = self.line, self.column
        self._advance()  # Consume '#'

        if self._peek() == "*":
            # Block comment: #* ... *#
            self._advance()  # Consume '*'
            closed = False
            while self._peek() != SENTINEL:
                if self._peek() == "*":
                    self._advance()
                    if self._peek() == "#":
                        self._advance()
                        closed = True
                        break
                else:
                    self._advance()

            if not closed:
                src_line = self._get_source_line(start_line)
                self.errors.append(
                    UnterminatedBlockCommentError(
                        start_line, start_col, source_line=src_line
                    )
                )
        else:
            # Line comment: # up to newline or EOF
            while self._peek() not in ("\n", SENTINEL):
                self._advance()

    def _handle_string(self) -> None:
        """Handle string literals enclosed in double quotes."""
        start_line, start_col = self.line, self.column
        self._advance()  # Consume opening '"'

        chars: list[str] = []
        raw_chars: list[str] = ['"']
        terminated = False

        while self._peek() != SENTINEL:
            ch = self._peek()

            if ch == "\n":
                # Newline inside string without close
                break

            if ch == '"':
                self._advance()  # Consume closing '"'
                raw_chars.append('"')
                terminated = True
                break

            if ch == "\\":
                self._advance()
                raw_chars.append("\\")
                esc = self._peek()
                if esc == SENTINEL:
                    break
                self._advance()
                raw_chars.append(esc)
                escape_map = {
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    "\\": "\\",
                    '"': '"',
                    "'": "'",
                    "0": "\0",
                }
                chars.append(escape_map.get(esc, "\\" + esc))
            else:
                raw_chars.append(ch)
                chars.append(self._advance())

        raw_lexeme = "".join(raw_chars)
        if not terminated:
            src_line = self._get_source_line(start_line)
            self.errors.append(
                UnterminatedStringError(
                    raw_lexeme, start_line, start_col, source_line=src_line
                )
            )
        else:
            decoded_val = "".join(chars)
            self.tokens.append(
                Token(
                    type=TokenType.STRING_LITERAL,
                    lexeme=raw_lexeme,
                    literal=decoded_val,
                    line=start_line,
                    column=start_col,
                    length=len(raw_lexeme),
                )
            )

    def _handle_char(self) -> None:
        """Handle character literals enclosed in single quotes."""
        start_line, start_col = self.line, self.column
        self._advance()  # Consume opening "'"

        raw_chars: list[str] = ["'"]
        chars: list[str] = []
        terminated = False

        while self._peek() != SENTINEL:
            ch = self._peek()

            if ch in ("\n", "\r"):
                break

            if ch == "'":
                self._advance()
                raw_chars.append("'")
                terminated = True
                break

            if ch == "\\":
                self._advance()
                raw_chars.append("\\")
                esc = self._peek()
                if esc == SENTINEL:
                    break
                self._advance()
                raw_chars.append(esc)
                escape_map = {
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    "\\": "\\",
                    "'": "'",
                    '"': '"',
                    "0": "\0",
                }
                chars.append(escape_map.get(esc, "\\" + esc))
            else:
                raw_chars.append(ch)
                chars.append(self._advance())

        raw_lexeme = "".join(raw_chars)
        src_line = self._get_source_line(start_line)

        if not terminated:
            self.errors.append(
                UnterminatedCharError(
                    "Unterminated character literal; expected closing quote",
                    start_line,
                    start_col,
                    lexeme=raw_lexeme,
                    source_line=src_line,
                )
            )
        elif len(chars) == 0:
            self.errors.append(
                UnterminatedCharError(
                    "Empty character literal '' is invalid",
                    start_line,
                    start_col,
                    lexeme=raw_lexeme,
                    source_line=src_line,
                )
            )
        elif len(chars) > 1:
            self.errors.append(
                UnterminatedCharError(
                    f"Multi-character constant '{raw_lexeme}'; char literals hold exactly 1 character",
                    start_line,
                    start_col,
                    lexeme=raw_lexeme,
                    source_line=src_line,
                )
            )
        else:
            self.tokens.append(
                Token(
                    type=TokenType.CHAR_LITERAL,
                    lexeme=raw_lexeme,
                    literal=chars[0],
                    line=start_line,
                    column=start_col,
                    length=len(raw_lexeme),
                )
            )

    def _handle_number(self) -> None:
        """Handle integers and floating-point literals."""
        start_line, start_col = self.line, self.column
        digits: list[str] = []

        while self._peek().isdigit():
            digits.append(self._advance())

        # Check for decimal point
        is_float = False
        if self._peek() == ".":
            # Peek past the '.' to check if next char is a digit
            # We look ahead in the stream
            self._advance()  # Consume '.'
            digits.append(".")

            if not self._peek().isdigit():
                # Malformed float like '12.' or '12.abc'
                while self._peek().isalnum() or self._peek() == ".":
                    digits.append(self._advance())
                bad_lexeme = "".join(digits)
                src_line = self._get_source_line(start_line)
                self.errors.append(
                    MalformedNumberError(
                        bad_lexeme,
                        start_line,
                        start_col,
                        reason="Floating-point number requires digits after '.'",
                        source_line=src_line,
                    )
                )
                return

            is_float = True
            while self._peek().isdigit():
                digits.append(self._advance())

        # Check for multiple decimal points or illegal alphanumeric suffix (e.g., 12.34.56 or 12abc)
        if self._peek() == "." or self._peek().isalpha():
            while self._peek().isalnum() or self._peek() == ".":
                digits.append(self._advance())
            bad_lexeme = "".join(digits)
            src_line = self._get_source_line(start_line)
            self.errors.append(
                MalformedNumberError(
                    bad_lexeme,
                    start_line,
                    start_col,
                    reason="Multiple decimal points or invalid trailing characters in numeric literal",
                    source_line=src_line,
                )
            )
            return

        lexeme = "".join(digits)
        if is_float:
            self.tokens.append(
                Token(
                    type=TokenType.FLOAT_LITERAL,
                    lexeme=lexeme,
                    literal=float(lexeme),
                    line=start_line,
                    column=start_col,
                    length=len(lexeme),
                )
            )
        else:
            self.tokens.append(
                Token(
                    type=TokenType.INT_LITERAL,
                    lexeme=lexeme,
                    literal=int(lexeme),
                    line=start_line,
                    column=start_col,
                    length=len(lexeme),
                )
            )

    def _handle_identifier_or_keyword(self) -> None:
        """Handle identifiers and match against reserved keywords."""
        start_line, start_col = self.line, self.column
        chars: list[str] = []

        while self._peek().isalnum() or self._peek() == "_":
            chars.append(self._advance())

        lexeme = "".join(chars)

        # Check length constraint
        if len(lexeme) > self.max_id_length:
            src_line = self._get_source_line(start_line)
            self.errors.append(
                IdentifierTooLongError(
                    lexeme,
                    self.max_id_length,
                    start_line,
                    start_col,
                    source_line=src_line,
                )
            )
            return

        # Check reserved keywords
        if lexeme in KEYWORDS:
            kw_type = KEYWORDS[lexeme]
            literal_val: Optional[Any] = None
            if kw_type == TokenType.SAHI:
                literal_val = True
            elif kw_type == TokenType.GHALAT:
                literal_val = False

            self.tokens.append(
                Token(
                    type=kw_type,
                    lexeme=lexeme,
                    literal=literal_val,
                    line=start_line,
                    column=start_col,
                    length=len(lexeme),
                )
            )
        else:
            self.tokens.append(
                Token(
                    type=TokenType.IDENTIFIER,
                    lexeme=lexeme,
                    literal=None,
                    line=start_line,
                    column=start_col,
                    length=len(lexeme),
                )
            )

    def _handle_operator_or_delimiter(self) -> bool:
        """Match operators and delimiters using maximal munch."""
        start_line, start_col = self.line, self.column
        ch = self._peek()

        # Two-character operators
        # +=, -=, *=, /=, ==, !=, <=, >=, ->
        if ch == "+":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.PLUS_ASSIGN, "+=", start_line, start_col)
            else:
                self._emit_token(TokenType.PLUS, "+", start_line, start_col)
            return True

        if ch == "-":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.MINUS_ASSIGN, "-=", start_line, start_col)
            elif self._peek() == ">":
                self._advance()
                self._emit_token(TokenType.ARROW, "->", start_line, start_col)
            else:
                self._emit_token(TokenType.MINUS, "-", start_line, start_col)
            return True

        if ch == "*":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.STAR_ASSIGN, "*=", start_line, start_col)
            else:
                self._emit_token(TokenType.STAR, "*", start_line, start_col)
            return True

        if ch == "/":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.SLASH_ASSIGN, "/=", start_line, start_col)
            else:
                self._emit_token(TokenType.SLASH, "/", start_line, start_col)
            return True

        if ch == "%":
            self._advance()
            self._emit_token(TokenType.PERCENT, "%", start_line, start_col)
            return True

        if ch == "=":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.EQ_EQ, "==", start_line, start_col)
            else:
                self._emit_token(TokenType.ASSIGN, "=", start_line, start_col)
            return True

        if ch == "!":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.NOT_EQ, "!=", start_line, start_col)
                return True
            else:
                # Standalone '!' is illegal (Zubaan uses 'ulta' for logical NOT)
                src_line = self._get_source_line(start_line)
                self.errors.append(
                    IllegalCharacterError("!", start_line, start_col, source_line=src_line)
                )
                return True

        if ch == "<":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.LESS_EQ, "<=", start_line, start_col)
            else:
                self._emit_token(TokenType.LESS, "<", start_line, start_col)
            return True

        if ch == ">":
            self._advance()
            if self._peek() == "=":
                self._advance()
                self._emit_token(TokenType.GREATER_EQ, ">=", start_line, start_col)
            else:
                self._emit_token(TokenType.GREATER, ">", start_line, start_col)
            return True

        # Single-character delimiters
        single_delims = {
            "(": TokenType.LPAREN,
            ")": TokenType.RPAREN,
            "{": TokenType.LBRACE,
            "}": TokenType.RBRACE,
            "[": TokenType.LBRACKET,
            "]": TokenType.RBRACKET,
            ";": TokenType.SEMICOLON,
            ":": TokenType.COLON,
            ",": TokenType.COMMA,
        }
        if ch in single_delims:
            self._advance()
            self._emit_token(single_delims[ch], ch, start_line, start_col)
            return True

        return False

    def _emit_token(self, token_type: TokenType, lexeme: str, line: int, col: int) -> None:
        """Create and append a token to the token list."""
        self.tokens.append(
            Token(
                type=token_type,
                lexeme=lexeme,
                literal=None,
                line=line,
                column=col,
                length=len(lexeme),
            )
        )


def format_tokens_table(tokens: list[Token]) -> str:
    """Format token list as an aligned text table for --tokens CLI flag."""
    headers = ("Token Type", "Lexeme", "Line", "Column", "Literal Value")
    rows: list[tuple[str, str, str, str, str]] = []

    for t in tokens:
        val_str = repr(t.literal) if t.literal is not None else "-"
        # Escape newlines or tabs in lexemes for clean display
        lex_display = repr(t.lexeme) if any(c in t.lexeme for c in ("\n", "\t", "\r")) else t.lexeme
        rows.append((t.type.value, lex_display, str(t.line), str(t.column), val_str))

    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    # Build formatted table
    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    header_str = "| " + " | ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers)) + " |"

    lines = [sep, header_str, sep]
    for row in rows:
        line_str = "| " + " | ".join(cell.ljust(col_widths[i]) for i, cell in enumerate(row)) + " |"
        lines.append(line_str)
    lines.append(sep)

    return "\n".join(lines)
