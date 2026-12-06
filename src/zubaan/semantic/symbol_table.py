"""Scoped Symbol Table and Type Representation for the Zubaan compiler.

Compiler Construction Concepts:
1. Lexical Scoping (Stack of Hash Tables):
   Symbols are tracked across nested lexical environments (Global, Function, Block).
   Lookups ascend from the innermost scope toward the global scope.
2. Symbol Attributes:
   Each symbol record stores identifier name, type, kind (variable, parameter, function, array),
   lexical scope level, source coordinates, and metadata (array dimensions, function signatures).
3. Function Overloading:
   Functions sharing the same name are stored as overloaded symbol groups, resolved
   deterministically at call sites by matching argument type signatures.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class SymbolKind(Enum):
    VARIABLE = "VARIABLE"
    PARAMETER = "PARAMETER"
    FUNCTION = "FUNCTION"
    ARRAY = "ARRAY"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class ZubaanType:
    """Formal type representation in the Zubaan compiler."""
    name: str  # poora, asharia, harf, lafz, sach, khali
    array_size: Optional[int] = None
    is_array: bool = False

    def is_primitive(self) -> bool:
        return not self.is_array and self.name in ("poora", "asharia", "harf", "lafz", "sach", "khali")

    def is_numeric(self) -> bool:
        return not self.is_array and self.name in ("poora", "asharia")

    def is_void(self) -> bool:
        return not self.is_array and self.name == "khali"

    def is_compatible_with(self, target: ZubaanType) -> bool:
        """Check if this type can be assigned/passed to target type."""
        # Exact match
        if self == target:
            return True
        # Implicit widening: poora (int) -> asharia (float)
        if self.name == "poora" and not self.is_array and target.name == "asharia" and not target.is_array:
            return True
        # Array structural compatibility (same element type, size matches or target unsized)
        if self.is_array and target.is_array:
            if self.name == target.name:
                if target.array_size is None or self.array_size == target.array_size:
                    return True
        return False

    def __str__(self) -> str:
        if self.is_array:
            sz = str(self.array_size) if self.array_size is not None else ""
            return f"{self.name}[{sz}]"
        return self.name


# Standard primitive types singletons
TYPE_POORA = ZubaanType(name="poora")
TYPE_ASHARIA = ZubaanType(name="asharia")
TYPE_HARF = ZubaanType(name="harf")
TYPE_LAFZ = ZubaanType(name="lafz")
TYPE_SACH = ZubaanType(name="sach")
TYPE_KHALI = ZubaanType(name="khali")


@dataclass
class Symbol:
    """A single symbol entry in the symbol table."""
    name: str
    symbol_type: ZubaanType
    kind: SymbolKind
    scope_level: int
    line: int
    column: int
    details: str = ""

    # Function-specific metadata
    param_types: List[ZubaanType] = field(default_factory=list)
    param_names: List[str] = field(default_factory=list)
    return_type: ZubaanType = TYPE_KHALI

    def signature_str(self) -> str:
        if self.kind == SymbolKind.FUNCTION:
            params = ", ".join(f"{t} {n}" for t, n in zip(self.param_types, self.param_names))
            return f"({params}) -> {self.return_type}"
        return str(self.symbol_type)


class Scope:
    """Represents a single lexical scope environment."""

    def __init__(self, name: str, level: int, parent: Optional[Scope] = None):
        self.name = name
        self.level = level
        self.parent = parent
        self.symbols: Dict[str, Symbol | List[Symbol]] = {}
        self.all_recorded_symbols: List[Symbol] = []

    def define(self, sym: Symbol) -> bool:
        """Define a symbol in this scope.

        Returns False if a duplicate non-overloadable definition exists in the same scope.
        """
        self.all_recorded_symbols.append(sym)
        if sym.kind == SymbolKind.FUNCTION:
            if sym.name not in self.symbols:
                self.symbols[sym.name] = []
            group = self.symbols[sym.name]
            if isinstance(group, list):
                # Check for duplicate signature
                for existing in group:
                    if existing.param_types == sym.param_types:
                        return False
                group.append(sym)
                return True
            return False  # Collided with a non-function variable
        else:
            if sym.name in self.symbols:
                return False
            self.symbols[sym.name] = sym
            return True

    def lookup_local(self, name: str) -> Optional[Symbol | List[Symbol]]:
        return self.symbols.get(name)


class SymbolTable:
    """Scoped Symbol Table manager implementing lexical scope stack."""

    def __init__(self):
        self.global_scope = Scope("global", level=0)
        self.current_scope = self.global_scope
        self.all_scopes: List[Scope] = [self.global_scope]

    def enter_scope(self, name: str = "block") -> Scope:
        """Push a new scope onto the lexical scope stack."""
        new_scope = Scope(
            name=f"{self.current_scope.name}.{name}",
            level=self.current_scope.level + 1,
            parent=self.current_scope,
        )
        self.current_scope = new_scope
        self.all_scopes.append(new_scope)
        return new_scope

    def exit_scope(self) -> None:
        """Pop the current scope, restoring the enclosing parent scope."""
        if self.current_scope.parent is not None:
            self.current_scope = self.current_scope.parent

    def define(self, symbol: Symbol) -> bool:
        """Define symbol in the current active scope."""
        return self.current_scope.define(symbol)

    def lookup(self, name: str) -> Optional[Symbol | List[Symbol]]:
        """Look up identifier across scopes, ascending from innermost to global."""
        curr: Optional[Scope] = self.current_scope
        while curr is not None:
            res = curr.lookup_local(name)
            if res is not None:
                return res
            curr = curr.parent
        return None

    def lookup_current(self, name: str) -> Optional[Symbol | List[Symbol]]:
        """Look up identifier exclusively in the current scope."""
        return self.current_scope.lookup_local(name)

    def resolve_function(self, name: str, arg_types: List[ZubaanType]) -> Tuple[Optional[Symbol], str]:
        """Resolve overloaded function by parameter type signature matching.

        Returns (matching_symbol, error_reason).
        """
        entry = self.lookup(name)
        if entry is None:
            return None, f"Undeclared function '{name}'"

        if isinstance(entry, Symbol):
            if entry.kind != SymbolKind.FUNCTION:
                return None, f"'{name}' is a {entry.kind.value.lower()}, not a function"
            func_candidates = [entry]
        elif isinstance(entry, list):
            func_candidates = entry
        else:
            return None, f"'{name}' cannot be called as a function"

        # 1. Exact parameter match
        for cand in func_candidates:
            if len(cand.param_types) == len(arg_types):
                if all(p == a for p, a in zip(cand.param_types, arg_types)):
                    return cand, ""

        # 2. Widening parameter match (e.g. poora -> asharia)
        widened_matches: List[Symbol] = []
        for cand in func_candidates:
            if len(cand.param_types) == len(arg_types):
                if all(a.is_compatible_with(p) for p, a in zip(cand.param_types, arg_types)):
                    widened_matches.append(cand)

        if len(widened_matches) == 1:
            return widened_matches[0], ""
        elif len(widened_matches) > 1:
            return None, f"Ambiguous function call to '{name}' with argument types ({', '.join(str(t) for t in arg_types)})"

        # No match found: formulate helpful diagnostic
        sigs = "\n".join(f"  * {name}{c.signature_str()}" for c in func_candidates)
        actual_args = f"({', '.join(str(t) for t in arg_types)})"
        return None, f"No matching overload for '{name}{actual_args}'. Available candidates:\n{sigs}"

    def format_table(self) -> str:
        """Render complete symbol table across all scopes as an aligned ASCII table."""
        headers = ("Scope", "Level", "Identifier", "Kind", "Type / Signature", "Line:Col")
        rows: List[Tuple[str, str, str, str, str, str]] = []

        for sc in self.all_scopes:
            for sym in sc.all_recorded_symbols:
                coord = f"{sym.line}:{sym.column}"
                sig = sym.signature_str()
                rows.append((sc.name, str(sc.level), sym.name, sym.kind.value, sig, coord))

        if not rows:
            return "Symbol Table: Empty"

        col_w = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                col_w[i] = max(col_w[i], len(cell))

        sep = "+-" + "-+-".join("-" * w for w in col_w) + "-+"
        header_str = "| " + " | ".join(h.ljust(col_w[i]) for i, h in enumerate(headers)) + " |"

        res = [sep, header_str, sep]
        for row in rows:
            res.append("| " + " | ".join(cell.ljust(col_w[i]) for i, cell in enumerate(row)) + " |")
        res.append(sep)
        return "\n".join(res)
