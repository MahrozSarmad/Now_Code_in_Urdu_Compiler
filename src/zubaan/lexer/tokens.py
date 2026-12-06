"""Token definitions and TokenType enumeration for the Zubaan compiler.

Compiler Construction Concept:
Tokens represent the atomic lexical units produced by the scanner.
Each token carries its syntactic category (TokenType), the exact source text
(lexeme), source coordinates (line, column), and optional decoded literal value.
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any, Optional


class TokenType(Enum):
    # --- Program & Declarations ---
    ZUBAAN = "ZUBAAN"
    BANAO = "BANAO"
    KAAM = "KAAM"
    WAPIS = "WAPIS"
    KHALI = "KHALI"

    # --- Type Keywords ---
    POORA = "POORA"
    ASHARIA = "ASHARIA"
    HARF = "HARF"
    LAFZ = "LAFZ"
    SACH = "SACH"

    # --- Boolean Literals ---
    SAHI = "SAHI"
    GHALAT = "GHALAT"

    # --- Conditionals & Control Flow ---
    AGAR = "AGAR"
    WARNA = "WARNA"
    CHUNO = "CHUNO"
    SURAT = "SURAT"
    BAAQI = "BAAQI"
    ROKO = "ROKO"

    # --- Loops ---
    DOHRAO = "DOHRAO"
    JABTAK = "JABTAK"
    KARO = "KARO"

    # --- I/O Builtins ---
    LIKHO = "LIKHO"
    PUCHO = "PUCHO"

    # --- Logical Keywords ---
    AUR = "AUR"
    YA = "YA"
    ULTA = "ULTA"

    # --- Literals and Identifiers ---
    IDENTIFIER = "IDENTIFIER"
    INT_LITERAL = "INT_LITERAL"
    FLOAT_LITERAL = "FLOAT_LITERAL"
    CHAR_LITERAL = "CHAR_LITERAL"
    STRING_LITERAL = "STRING_LITERAL"

    # --- Arithmetic Operators ---
    PLUS = "PLUS"               # +
    MINUS = "MINUS"             # -
    STAR = "STAR"               # *
    SLASH = "SLASH"             # /
    PERCENT = "PERCENT"         # %

    # --- Relational Operators ---
    EQ_EQ = "EQ_EQ"             # ==
    NOT_EQ = "NOT_EQ"           # !=
    LESS = "LESS"               # <
    LESS_EQ = "LESS_EQ"         # <=
    GREATER = "GREATER"         # >
    GREATER_EQ = "GREATER_EQ"   # >=

    # --- Assignment Operators ---
    ASSIGN = "ASSIGN"               # =
    PLUS_ASSIGN = "PLUS_ASSIGN"     # +=
    MINUS_ASSIGN = "MINUS_ASSIGN"   # -=
    STAR_ASSIGN = "STAR_ASSIGN"     # *=
    SLASH_ASSIGN = "SLASH_ASSIGN"   # /=

    # --- Function Arrow ---
    ARROW = "ARROW"             # ->

    # --- Delimiters & Punctuation ---
    LPAREN = "LPAREN"           # (
    RPAREN = "RPAREN"           # )
    LBRACE = "LBRACE"           # {
    RBRACE = "RBRACE"           # }
    LBRACKET = "LBRACKET"       # [
    RBRACKET = "RBRACKET"       # ]
    SEMICOLON = "SEMICOLON"     # ;
    COLON = "COLON"             # :
    COMMA = "COMMA"             # ,

    # --- Special ---
    EOF = "EOF"

    def __str__(self) -> str:
        return self.value


# Reserved Keywords Mapping
KEYWORDS: dict[str, TokenType] = {
    "zubaan": TokenType.ZUBAAN,
    "banao": TokenType.BANAO,
    "kaam": TokenType.KAAM,
    "wapis": TokenType.WAPIS,
    "khali": TokenType.KHALI,
    "poora": TokenType.POORA,
    "asharia": TokenType.ASHARIA,
    "harf": TokenType.HARF,
    "lafz": TokenType.LAFZ,
    "sach": TokenType.SACH,
    "sahi": TokenType.SAHI,
    "ghalat": TokenType.GHALAT,
    "agar": TokenType.AGAR,
    "warna": TokenType.WARNA,
    "chuno": TokenType.CHUNO,
    "surat": TokenType.SURAT,
    "baaqi": TokenType.BAAQI,
    "roko": TokenType.ROKO,
    "dohrao": TokenType.DOHRAO,
    "jabtak": TokenType.JABTAK,
    "karo": TokenType.KARO,
    "likho": TokenType.LIKHO,
    "pucho": TokenType.PUCHO,
    "aur": TokenType.AUR,
    "ya": TokenType.YA,
    "ulta": TokenType.ULTA,
}


@dataclass(frozen=True)
class Token:
    """Represents a lexical token.

    Attributes:
        type: Token category (TokenType enum).
        lexeme: The exact character sequence in source.
        literal: The interpreted value (int, float, str, bool, or None).
        line: 1-based source line number.
        column: 1-based source column number.
        length: Number of characters in the lexeme.
    """
    type: TokenType
    lexeme: str
    literal: Optional[Any]
    line: int
    column: int
    length: int

    def __repr__(self) -> str:
        val_str = f", val={self.literal!r}" if self.literal is not None else ""
        return f"Token({self.type.value}, {self.lexeme!r}, {self.line}:{self.column}{val_str})"

    def to_row(self) -> tuple[str, str, int, int, str]:
        """Returns tuple suitable for formatted table output."""
        val = str(self.literal) if self.literal is not None else "-"
        return (self.type.value, self.lexeme, self.line, self.column, val)
