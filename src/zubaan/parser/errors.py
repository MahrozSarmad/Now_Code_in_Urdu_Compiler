"""Syntax error definitions and reporting for the Zubaan parser.

Compiler Construction Concept:
Syntax errors represent structural violations of the language's Context-Free Grammar.
Each diagnostic preserves source coordinates (line and column) and the offending token,
enabling precise diagnostics with source-line pointer visualization.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from zubaan.lexer.tokens import Token


@dataclass
class SyntaxDiagnostic(Exception):
    """Represents a syntax analysis error with coordinate tracking."""
    message: str
    line: int
    column: int
    token_lexeme: str = ""
    category: str = "Syntax"
    source_line: Optional[str] = None

    def __str__(self) -> str:
        base = f"[{self.category} Error] Line {self.line}, Column {self.column}: {self.message}"
        if self.source_line:
            pointer = " " * (self.column - 1) + "^"
            return f"{base}\n    {self.source_line}\n    {pointer}"
        return base

    def format_diagnostic(self, source_text: Optional[str] = None) -> str:
        """Format the error diagnostic with source code line context if available."""
        if source_text and not self.source_line:
            lines = source_text.splitlines()
            if 0 < self.line <= len(lines):
                self.source_line = lines[self.line - 1]
        return str(self)
