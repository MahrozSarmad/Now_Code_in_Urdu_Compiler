"""Grammar representation and BNF parser for Zubaan.

This module defines formal grammar data structures (Productions, Grammar)
and provides tools to parse Backus-Naur Form (BNF) definitions. It serves as
the foundation for grammar validation in Phase 1 and for parsing theory
(FIRST/FOLLOW, LL(1), LR items, SLR/CLR/LALR) in Phase 3b.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple


EPSILON = "ε"


@dataclass(frozen=True)
class Production:
    """Represents a single context-free grammar production rule: Head -> Body."""
    head: str
    body: Tuple[str, ...]

    def __repr__(self) -> str:
        body_str = " ".join(self.body) if self.body else EPSILON
        return f"{self.head} -> {body_str}"


@dataclass
class Grammar:
    """Formal representation of a Context-Free Grammar G = (V, Σ, R, S).

    Attributes:
        non_terminals: Set of non-terminal symbols (V)
        terminals: Set of terminal symbols (Σ)
        productions: List of production rules (R)
        start_symbol: The designated start non-terminal (S)
    """
    start_symbol: str
    non_terminals: Set[str] = field(default_factory=set)
    terminals: Set[str] = field(default_factory=set)
    productions: List[Production] = field(default_factory=list)
    rules_by_head: Dict[str, List[Tuple[str, ...]]] = field(default_factory=dict)

    def add_production(self, head: str, body: Tuple[str, ...]) -> None:
        """Add a production rule to the grammar."""
        self.non_terminals.add(head)
        prod = Production(head=head, body=body)
        self.productions.append(prod)
        if head not in self.rules_by_head:
            self.rules_by_head[head] = []
        self.rules_by_head[head].append(body)
        for sym in body:
            if (sym.startswith('"') and sym.endswith('"')) or (
                sym.startswith("'") and sym.endswith("'")
            ):
                self.terminals.add(sym)

    def validate(self, lexical_terminals: Set[str] | None = None) -> List[str]:
        """Validate grammar integrity.

        Checks:
        1. Start symbol exists and is in non_terminals.
        2. Every symbol used in any production body is either:
           - A defined non-terminal
           - A recognized lexical terminal
           - A quoted literal terminal ("zubaan", ";", etc.)
           - EPSILON
        Returns a list of error diagnostic messages (empty if valid).
        """
        errors: List[str] = []
        if self.start_symbol not in self.non_terminals:
            errors.append(f"Start symbol '{self.start_symbol}' is not defined as a non-terminal.")

        known_lexical = lexical_terminals or set()

        for prod in self.productions:
            for symbol in prod.body:
                if symbol == EPSILON:
                    continue
                # Quoted terminal literal like "zubaan" or ";"
                if (symbol.startswith('"') and symbol.endswith('"')) or (
                    symbol.startswith("'") and symbol.endswith("'")
                ):
                    self.terminals.add(symbol)
                    continue
                # Named lexical token like <identifier>
                if symbol in known_lexical:
                    self.terminals.add(symbol)
                    continue
                # Non-terminal
                if symbol in self.non_terminals:
                    continue
                errors.append(
                    f"Undefined symbol '{symbol}' used in production: {prod}"
                )

        return errors


def parse_bnf_file(file_path: str | Path) -> Grammar:
    """Parse a BNF file into a Grammar object."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"BNF file not found: {file_path}")
    return parse_bnf_text(path.read_text(encoding="utf-8"))


def parse_bnf_text(text: str) -> Grammar:
    """Parse BNF text into a Grammar object.

    Format expected:
        # Comments start with #
        <head> ::= symbol1 symbol2 | symbol3 ...
                 | /* empty */
    """
    lines = text.splitlines()
    clean_lines: List[str] = []

    for line in lines:
        # Strip line comments starting with #
        # Ensure we don't strip # inside quotes
        stripped = ""
        in_quote = False
        quote_char = ""
        for i, ch in enumerate(line):
            if ch in ('"', "'"):
                if not in_quote:
                    in_quote = True
                    quote_char = ch
                elif quote_char == ch:
                    in_quote = False
            elif ch == "#" and not in_quote:
                break
            stripped += ch

        stripped = stripped.strip()
        if stripped:
            clean_lines.append(stripped)

    # Join multi-line productions into complete statements
    combined = " ".join(clean_lines)

    # Split by non-terminal heads: <...> ::=
    pattern = re.compile(r"(<[a-zA-Z0-9_]+>)\s*::=")
    matches = list(pattern.finditer(combined))

    if not matches:
        raise ValueError("No BNF productions found in text.")

    start_symbol = matches[0].group(1)
    grammar = Grammar(start_symbol=start_symbol)

    for i, match in enumerate(matches):
        head = match.group(1)
        start_idx = match.end()
        end_idx = matches[i + 1].start() if i + 1 < len(matches) else len(combined)
        body_text = combined[start_idx:end_idx].strip()

        # Split alternatives by '|'
        alternatives = _split_alternatives(body_text)
        for alt in alternatives:
            symbols = _tokenize_production_body(alt)
            grammar.add_production(head, tuple(symbols))

    return grammar


def _split_alternatives(text: str) -> List[str]:
    """Split production body by '|' outside of quoted strings."""
    alts: List[str] = []
    current: List[str] = []
    in_quote = False
    quote_char = ""

    for ch in text:
        if ch in ('"', "'"):
            if not in_quote:
                in_quote = True
                quote_char = ch
            elif quote_char == ch:
                in_quote = False
            current.append(ch)
        elif ch == "|" and not in_quote:
            alts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)

    if current:
        alts.append("".join(current).strip())

    return alts


def _tokenize_production_body(body_str: str) -> List[str]:
    """Tokenize the right-hand side of a production into symbols.

    Handles:
    - /* empty */ or empty string -> EPSILON
    - Non-terminals: <name>
    - Quoted literals: "..." or '...'
    """
    body_str = body_str.strip()
    if not body_str or "/* empty */" in body_str or "/* epsilon */" in body_str:
        return []

    tokens: List[str] = []
    i = 0
    n = len(body_str)

    while i < n:
        if body_str[i].isspace():
            i += 1
            continue

        if body_str[i] in ('"', "'"):
            q = body_str[i]
            j = i + 1
            while j < n and body_str[j] != q:
                if body_str[j] == "\\" and j + 1 < n:
                    j += 2
                else:
                    j += 1
            if j < n:
                j += 1
            tokens.append(body_str[i:j])
            i = j
        elif body_str[i] == "<":
            j = body_str.find(">", i)
            if j == -1:
                tokens.append(body_str[i:])
                break
            tokens.append(body_str[i : j + 1])
            i = j + 1
        elif body_str.startswith("/*", i):
            j = body_str.find("*/", i)
            if j != -1:
                i = j + 2
            else:
                break
        else:
            # Bare symbol if any
            j = i
            while j < n and not body_str[j].isspace() and body_str[j] not in ('"', "'", "<"):
                j += 1
            tokens.append(body_str[i:j])
            i = j

    return tokens
