"""Lexical error definitions and reporting for the Zubaan compiler.

Compiler Construction Concept:
Error reporting in compilers requires exact source coordinate tracking (line & column),
descriptive diagnostics, and categorization (Lexical vs Syntax vs Semantic).
Panic-mode and skipping strategies enable compilation to continue after recoverable
lexical errors, reporting all diagnostics in a single run.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class LexicalError(Exception):
    """Represents a lexical analysis error with line, column, and category."""
    message: str
    line: int
    column: int
    lexeme: str = ""
    category: str = "Lexical"
    source_line: Optional[str] = None

    def __str__(self) -> str:
        base = f"[{self.category} Error] Line {self.line}, Column {self.column}: {self.message}"
        if self.source_line:
            pointer = " " * (self.column - 1) + "^"
            return f"{base}\n    {self.source_line}\n    {pointer}"
        return base

    def format_diagnostic(self, source_text: Optional[str] = None) -> str:
        """Format the error diagnostic with source line context if available."""
        if source_text and not self.source_line:
            lines = source_text.splitlines()
            if 0 < self.line <= len(lines):
                self.source_line = lines[self.line - 1]
        return str(self)


class IllegalCharacterError(LexicalError):
    def __init__(self, char: str, line: int, column: int, source_line: Optional[str] = None):
        super().__init__(
            message=f"Illegal character '{char}' (ASCII {ord(char)})",
            line=line,
            column=column,
            lexeme=char,
            source_line=source_line,
        )


class UnterminatedStringError(LexicalError):
    def __init__(self, lexeme: str, line: int, column: int, source_line: Optional[str] = None):
        super().__init__(
            message="Unterminated string literal; expected closing '\"' before newline or EOF",
            line=line,
            column=column,
            lexeme=lexeme,
            source_line=source_line,
        )


class UnterminatedCharError(LexicalError):
    def __init__(self, message: str, line: int, column: int, lexeme: str = "", source_line: Optional[str] = None):
        super().__init__(
            message=message,
            line=line,
            column=column,
            lexeme=lexeme,
            source_line=source_line,
        )


class UnterminatedBlockCommentError(LexicalError):
    def __init__(self, line: int, column: int, source_line: Optional[str] = None):
        super().__init__(
            message="Unterminated block comment; expected closing '*#' before end of file",
            line=line,
            column=column,
            lexeme="#*",
            source_line=source_line,
        )


class MalformedNumberError(LexicalError):
    def __init__(self, lexeme: str, line: int, column: int, reason: str = "", source_line: Optional[str] = None):
        msg = f"Malformed numeric literal '{lexeme}'"
        if reason:
            msg += f": {reason}"
        super().__init__(
            message=msg,
            line=line,
            column=column,
            lexeme=lexeme,
            source_line=source_line,
        )


class IdentifierTooLongError(LexicalError):
    def __init__(self, lexeme: str, max_length: int, line: int, column: int, source_line: Optional[str] = None):
        super().__init__(
            message=f"Identifier '{lexeme}' length ({len(lexeme)}) exceeds maximum limit of {max_length} characters",
            line=line,
            column=column,
            lexeme=lexeme,
            source_line=source_line,
        )
