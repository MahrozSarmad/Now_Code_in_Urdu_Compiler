"""Abstract Syntax Tree (AST) node definitions for the Zubaan compiler.

Compiler Construction Concept:
The Abstract Syntax Tree (AST) is an intermediate representation that condenses
the concrete parse tree by discarding syntactic noise (delimiters, parentheses,
colons, commas) while preserving the hierarchical semantic structure of the program.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class ASTNode:
    """Base class for all Abstract Syntax Tree nodes."""
    line: int = 0
    column: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert AST node to dictionary for JSON export."""
        res: dict[str, Any] = {"node_type": self.__class__.__name__}
        for k, v in self.__dict__.items():
            if isinstance(v, ASTNode):
                res[k] = v.to_dict()
            elif isinstance(v, list):
                res[k] = [item.to_dict() if isinstance(item, ASTNode) else item for item in v]
            elif isinstance(v, tuple):
                res[k] = [item.to_dict() if isinstance(item, ASTNode) else item for item in v]
            else:
                res[k] = v
        return res

    def pretty_str(self, indent: int = 0) -> str:
        """Pretty-print the AST as an indented tree."""
        prefix = "  " * indent
        name = self.__class__.__name__
        attrs = []
        children: list[tuple[str, Any]] = []

        for k, v in self.__dict__.items():
            if k in ("line", "column"):
                continue
            if isinstance(v, ASTNode) or (isinstance(v, list) and v and isinstance(v[0], ASTNode)):
                children.append((k, v))
            elif isinstance(v, list) and v and isinstance(v[0], tuple):
                children.append((k, v))
            else:
                attrs.append(f"{k}={v!r}")

        attr_str = f" ({', '.join(attrs)})" if attrs else ""
        lines = [f"{prefix}{name}{attr_str}"]

        for child_name, child in children:
            if isinstance(child, ASTNode):
                lines.append(child.pretty_str(indent + 1))
            elif isinstance(child, list):
                for item in child:
                    if isinstance(item, ASTNode):
                        lines.append(item.pretty_str(indent + 1))
                    elif isinstance(item, tuple) and len(item) == 2:
                        cond, blk = item
                        lines.append(f"{prefix}  ElseIf:")
                        if isinstance(cond, ASTNode):
                            lines.append(cond.pretty_str(indent + 2))
                        if isinstance(blk, ASTNode):
                            lines.append(blk.pretty_str(indent + 2))
        return "\n".join(lines)


# ==============================================================================
# Program & Declarations
# ==============================================================================

@dataclass
class Program(ASTNode):
    name: str = ""
    declarations: List[ASTNode] = field(default_factory=list)


@dataclass
class Param(ASTNode):
    param_type: str = ""
    name: str = ""
    is_array: bool = False


@dataclass
class FunctionDecl(ASTNode):
    name: str = ""
    params: List[Param] = field(default_factory=list)
    return_type: str = "khali"
    body: Optional[Block] = None


@dataclass
class VarDecl(ASTNode):
    var_type: str = ""
    name: str = ""
    array_size: Optional[int] = None
    init: Optional[ASTNode] = None


@dataclass
class ArrayLiteral(ASTNode):
    elements: List[ASTNode] = field(default_factory=list)


# ==============================================================================
# Statements
# ==============================================================================

@dataclass
class Block(ASTNode):
    statements: List[ASTNode] = field(default_factory=list)


@dataclass
class AssignmentStmt(ASTNode):
    target: ASTNode = field(default_factory=ASTNode)
    op: str = "="  # =, +=, -=, *=, /=
    value: ASTNode = field(default_factory=ASTNode)


@dataclass
class IfStmt(ASTNode):
    condition: ASTNode = field(default_factory=ASTNode)
    then_block: Block = field(default_factory=Block)
    else_ifs: List[Tuple[ASTNode, Block]] = field(default_factory=list)
    else_block: Optional[Block] = None


@dataclass
class CaseClause(ASTNode):
    value: ASTNode = field(default_factory=ASTNode)
    statements: List[ASTNode] = field(default_factory=list)


@dataclass
class SwitchStmt(ASTNode):
    expr: ASTNode = field(default_factory=ASTNode)
    cases: List[CaseClause] = field(default_factory=list)
    default_block: Optional[Block] = None


@dataclass
class ForStmt(ASTNode):
    init: Optional[ASTNode] = None
    cond: Optional[ASTNode] = None
    step: Optional[ASTNode] = None
    body: Block = field(default_factory=Block)


@dataclass
class WhileStmt(ASTNode):
    cond: ASTNode = field(default_factory=ASTNode)
    body: Block = field(default_factory=Block)


@dataclass
class DoWhileStmt(ASTNode):
    body: Block = field(default_factory=Block)
    cond: ASTNode = field(default_factory=ASTNode)


@dataclass
class BreakStmt(ASTNode):
    pass


@dataclass
class ReturnStmt(ASTNode):
    expr: Optional[ASTNode] = None


@dataclass
class PrintStmt(ASTNode):
    args: List[ASTNode] = field(default_factory=list)


@dataclass
class InputStmt(ASTNode):
    target: ASTNode = field(default_factory=ASTNode)


@dataclass
class ExprStmt(ASTNode):
    expr: ASTNode = field(default_factory=ASTNode)


# ==============================================================================
# Expressions
# ==============================================================================

@dataclass
class BinaryExpr(ASTNode):
    left: ASTNode = field(default_factory=ASTNode)
    op: str = ""
    right: ASTNode = field(default_factory=ASTNode)


@dataclass
class UnaryExpr(ASTNode):
    op: str = ""
    operand: ASTNode = field(default_factory=ASTNode)


@dataclass
class CastExpr(ASTNode):
    target_type: str = ""
    expr: ASTNode = field(default_factory=ASTNode)


@dataclass
class CallExpr(ASTNode):
    callee: str = ""
    args: List[ASTNode] = field(default_factory=list)


@dataclass
class ArrayAccess(ASTNode):
    array: str = ""
    index: ASTNode = field(default_factory=ASTNode)


@dataclass
class Identifier(ASTNode):
    name: str = ""


@dataclass
class IntLiteral(ASTNode):
    value: int = 0


@dataclass
class FloatLiteral(ASTNode):
    value: float = 0.0


@dataclass
class CharLiteral(ASTNode):
    value: str = ""


@dataclass
class StringLiteral(ASTNode):
    value: str = ""


@dataclass
class BoolLiteral(ASTNode):
    value: bool = False
