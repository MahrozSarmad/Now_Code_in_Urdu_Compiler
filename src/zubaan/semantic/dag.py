"""Directed Acyclic Graph (DAG) for Expression Common Subexpression Elimination.

Compiler Construction Concept:
A Directed Acyclic Graph (DAG) is an intermediate representation for expressions
where common subexpressions (CSE) are identified and shared rather than duplicated.
Nodes are constructed via hash-consing (value numbering), ensuring identical subtrees
point to the same unique node in the graph.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from zubaan.parser.ast_nodes import (
    ASTNode,
    BinaryExpr,
    BoolLiteral,
    CastExpr,
    CharLiteral,
    FloatLiteral,
    Identifier,
    IntLiteral,
    StringLiteral,
    UnaryExpr,
)


@dataclass
class DAGNode:
    """A single node in an expression DAG."""
    node_id: int
    label: str
    left: Optional[int] = None
    right: Optional[int] = None

    def signature(self) -> Tuple[str, Optional[int], Optional[int]]:
        return (self.label, self.left, self.right)


class ExpressionDAG:
    """Constructs and renders a Directed Acyclic Graph for arithmetic and boolean expressions."""

    def __init__(self):
        self.nodes: List[DAGNode] = []
        self._lookup: Dict[Tuple[str, Optional[int], Optional[int]], int] = {}

    def get_or_create_leaf(self, label: str) -> int:
        """Fetch existing leaf or create a new leaf node."""
        sig = (label, None, None)
        if sig in self._lookup:
            return self._lookup[sig]
        node_id = len(self.nodes)
        node = DAGNode(node_id=node_id, label=label)
        self.nodes.append(node)
        self._lookup[sig] = node_id
        return node_id

    def get_or_create_interior(self, label: str, left: int, right: Optional[int] = None) -> int:
        """Fetch existing interior node or create a new interior node."""
        sig = (label, left, right)
        if sig in self._lookup:
            return self._lookup[sig]
        node_id = len(self.nodes)
        node = DAGNode(node_id=node_id, label=label, left=left, right=right)
        self.nodes.append(node)
        self._lookup[sig] = node_id
        return node_id

    def build_from_ast(self, expr: ASTNode) -> int:
        """Construct DAG nodes from an AST expression, returning root node ID."""
        if isinstance(expr, IntLiteral):
            return self.get_or_create_leaf(str(expr.value))
        if isinstance(expr, FloatLiteral):
            return self.get_or_create_leaf(str(expr.value))
        if isinstance(expr, CharLiteral):
            return self.get_or_create_leaf(f"'{expr.value}'")
        if isinstance(expr, StringLiteral):
            return self.get_or_create_leaf(f'"{expr.value}"')
        if isinstance(expr, BoolLiteral):
            return self.get_or_create_leaf("sahi" if expr.value else "ghalat")
        if isinstance(expr, Identifier):
            return self.get_or_create_leaf(expr.name)

        if isinstance(expr, UnaryExpr):
            child_id = self.build_from_ast(expr.operand)
            return self.get_or_create_interior(expr.op, child_id)

        if isinstance(expr, CastExpr):
            child_id = self.build_from_ast(expr.expr)
            return self.get_or_create_interior(f"cast_{expr.target_type}", child_id)

        if isinstance(expr, BinaryExpr):
            left_id = self.build_from_ast(expr.left)
            right_id = self.build_from_ast(expr.right)
            return self.get_or_create_interior(expr.op, left_id, right_id)

        return self.get_or_create_leaf(expr.__class__.__name__)

    def format_table(self) -> str:
        """Format DAG nodes into an aligned ASCII table."""
        headers = ("Node ID", "Label", "Left Child", "Right Child")
        rows: List[Tuple[str, str, str, str]] = []

        for n in self.nodes:
            left_s = str(n.left) if n.left is not None else "-"
            right_s = str(n.right) if n.right is not None else "-"
            rows.append((str(n.node_id), n.label, left_s, right_s))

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

    def to_mermaid(self) -> str:
        """Render DAG as a Mermaid flowchart showing shared common subexpressions."""
        lines = [
            "---",
            "title: Expression DAG (Common Subexpression Sharing)",
            "---",
            "graph TD",
        ]

        for n in self.nodes:
            safe_label = n.label.replace('"', '\\"')
            lines.append(f'    N{n.node_id}["{safe_label} (Node {n.node_id})"]')

        for n in self.nodes:
            if n.left is not None:
                lines.append(f"    N{n.node_id} --> N{n.left}")
            if n.right is not None:
                lines.append(f"    N{n.node_id} --> N{n.right}")

        return "\n".join(lines)
