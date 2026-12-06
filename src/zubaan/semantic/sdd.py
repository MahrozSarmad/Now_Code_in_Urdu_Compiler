"""Syntax-Directed Definitions (SDD) and Syntax-Directed Translation (SDT).

Compiler Construction Concepts:
1. S-Attributed Definition:
   Uses only synthesized attributes. Can be evaluated during a single bottom-up
   parse tree traversal (post-order).
2. L-Attributed Definition:
   Attributes can be synthesized or inherited, but inherited attributes can depend
   only on inherited attributes of the parent or attributes of symbols to their left.
   Can be evaluated via depth-first, left-to-right traversal.
3. SDT Scheme:
   A context-free grammar with semantic actions { ... } embedded inside production bodies,
   specifying the precise execution timing of semantic computations.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class ParseTreeNode:
    """Node in an annotated parse tree illustrating attribute evaluation."""
    symbol: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    children: List[ParseTreeNode] = field(default_factory=list)
    eval_step: int = 0

    def to_tree_str(self, indent: int = 0) -> str:
        prefix = "  " * indent
        attrs = ", ".join(f"{k}={v}" for k, v in self.attributes.items())
        attr_part = f" [{attrs}]" if attrs else ""
        step_part = f" (Step {self.eval_step})" if self.eval_step > 0 else ""
        lines = [f"{prefix}{self.symbol}{attr_part}{step_part}"]
        for child in self.children:
            lines.append(child.to_tree_str(indent + 1))
        return "\n".join(lines)


# ==============================================================================
# S-Attributed SDD: Expression Evaluation (Purely Synthesized)
# ==============================================================================

class SAttributedEvaluator:
    """Simulates S-attributed bottom-up expression evaluation."""

    def __init__(self):
        self.step_counter = 0

    def evaluate(self, expr_str: str) -> Tuple[int, ParseTreeNode, List[str]]:
        """Evaluate a simple arithmetic string like '3 + 4 * 5' using S-attributed SDD.

        Returns (result, annotated_tree, evaluation_log).
        """
        self.step_counter = 0
        log: List[str] = []

        # For demonstration: evaluate '3 + 4 * 5'
        # Parse tree:
        #        E
        #      / | \
        #     E  +  T
        #     |   / | \
        #     T   T *  F
        #     |   |    |
        #     F   F   num(5)
        #     |   |
        #   num(3) num(4)

        n3 = ParseTreeNode("num", {"lexval": 3})
        n4 = ParseTreeNode("num", {"lexval": 4})
        n5 = ParseTreeNode("num", {"lexval": 5})

        f1 = ParseTreeNode("F", {}, [n3])
        t1 = ParseTreeNode("T", {}, [f1])
        e1 = ParseTreeNode("E", {}, [t1])

        f2 = ParseTreeNode("F", {}, [n4])
        t2 = ParseTreeNode("T", {}, [f2])

        f3 = ParseTreeNode("F", {}, [n5])
        t_mult = ParseTreeNode("T", {}, [t2, ParseTreeNode("*"), f3])

        root = ParseTreeNode("E", {}, [e1, ParseTreeNode("+"), t_mult])

        # Bottom-up post-order evaluation
        self._post_order_eval(root, log)
        return root.attributes["val"], root, log

    def _post_order_eval(self, node: ParseTreeNode, log: List[str]) -> None:
        for child in node.children:
            self._post_order_eval(child, log)

        self.step_counter += 1
        node.eval_step = self.step_counter

        if node.symbol == "num":
            node.attributes["val"] = node.attributes["lexval"]
            log.append(f"Step {node.eval_step}: num.val = {node.attributes['val']} (lexical value)")
        elif node.symbol == "F":
            node.attributes["val"] = node.children[0].attributes["val"]
            log.append(f"Step {node.eval_step}: F.val = {node.attributes['val']} (synthesized from child)")
        elif node.symbol == "T":
            if len(node.children) == 1:
                node.attributes["val"] = node.children[0].attributes["val"]
                log.append(f"Step {node.eval_step}: T.val = {node.attributes['val']} (T -> F)")
            elif len(node.children) == 3:
                left = node.children[0].attributes["val"]
                right = node.children[2].attributes["val"]
                node.attributes["val"] = left * right
                log.append(f"Step {node.eval_step}: T.val = {left} * {right} = {node.attributes['val']} (T -> T * F)")
        elif node.symbol == "E":
            if len(node.children) == 1:
                node.attributes["val"] = node.children[0].attributes["val"]
                log.append(f"Step {node.eval_step}: E.val = {node.attributes['val']} (E -> T)")
            elif len(node.children) == 3:
                left = node.children[0].attributes["val"]
                right = node.children[2].attributes["val"]
                node.attributes["val"] = left + right
                log.append(f"Step {node.eval_step}: E.val = {left} + {right} = {node.attributes['val']} (E -> E + T)")


# ==============================================================================
# L-Attributed SDD: Type Declaration Propagation (Inherited + Synthesized)
# ==============================================================================

class LAttributedTypePropagator:
    """Simulates L-attributed type declaration propagation with inherited attributes."""

    def __init__(self):
        self.step_counter = 0

    def propagate(self, decl_type: str, var_names: List[str]) -> Tuple[ParseTreeNode, List[str]]:
        """Simulate L-attributed SDD for 'banao poora a, b, c'.

        Grammar:
          D -> T L         { L.in = T.type }
          T -> poora       { T.type = "poora" }
          L -> L1 , id     { L1.in = L.in; addType(id, L.in) }
          L -> id          { addType(id, L.in) }
        """
        self.step_counter = 0
        log: List[str] = []

        # Tree setup for D -> T L
        t_node = ParseTreeNode("T", {"lexeme": decl_type})
        id_nodes = [ParseTreeNode("id", {"name": n}) for n in var_names]

        # Build recursive L list
        curr_l = ParseTreeNode("L", {}, [id_nodes[0]])
        for id_n in id_nodes[1:]:
            curr_l = ParseTreeNode("L", {}, [curr_l, ParseTreeNode(","), id_n])

        root = ParseTreeNode("D", {}, [t_node, curr_l])

        # Step 1: Synthesize T.type
        self.step_counter += 1
        t_node.eval_step = self.step_counter
        t_node.attributes["type"] = decl_type
        log.append(f"Step {t_node.eval_step} [Synthesized]: T.type = '{decl_type}'")

        # Step 2: Inherit L.in = T.type
        self._inherit_types(curr_l, decl_type, log)

        return root, log

    def _inherit_types(self, l_node: ParseTreeNode, inherited_type: str, log: List[str]) -> None:
        self.step_counter += 1
        l_node.eval_step = self.step_counter
        l_node.attributes["in"] = inherited_type
        log.append(f"Step {l_node.eval_step} [Inherited]: L.in = '{inherited_type}'")

        if len(l_node.children) == 1:
            # L -> id
            id_n = l_node.children[0]
            self.step_counter += 1
            id_n.eval_step = self.step_counter
            id_n.attributes["type"] = inherited_type
            log.append(f"Step {id_n.eval_step} [Action]: SymbolTable.addType('{id_n.attributes['name']}', '{inherited_type}')")
        elif len(l_node.children) == 3:
            # L -> L1 , id
            sub_l = l_node.children[0]
            id_n = l_node.children[2]
            # Pass inherited down to sub_l
            self._inherit_types(sub_l, inherited_type, log)

            self.step_counter += 1
            id_n.eval_step = self.step_counter
            id_n.attributes["type"] = inherited_type
            log.append(f"Step {id_n.eval_step} [Action]: SymbolTable.addType('{id_n.attributes['name']}', '{inherited_type}')")


# ==============================================================================
# Tabulated SDD Tables & SDT Scheme
# ==============================================================================

def format_s_attributed_table() -> str:
    """Tabulate the S-attributed SDD for expression evaluation."""
    headers = ("Production", "Semantic Rule", "Attribute Category")
    rows = [
        ("E -> E1 + T", "E.val = E1.val + T.val", "Synthesized (E.val)"),
        ("E -> E1 - T", "E.val = E1.val - T.val", "Synthesized (E.val)"),
        ("E -> T",      "E.val = T.val",          "Synthesized (E.val)"),
        ("T -> T1 * F", "T.val = T1.val * F.val", "Synthesized (T.val)"),
        ("T -> T1 / F", "T.val = T1.val / F.val", "Synthesized (T.val)"),
        ("T -> F",      "T.val = F.val",          "Synthesized (T.val)"),
        ("F -> ( E )",  "F.val = E.val",          "Synthesized (F.val)"),
        ("F -> num",    "F.val = num.lexval",     "Synthesized (F.val)"),
    ]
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


def format_l_attributed_table() -> str:
    """Tabulate the L-attributed SDD for variable declaration & type propagation."""
    headers = ("Production", "Semantic Rules", "Attribute Categories")
    rows = [
        ("D -> T L",       "L.in = T.type",                         "L.in (Inherited)"),
        ("T -> poora",     "T.type = integer",                      "T.type (Synthesized)"),
        ("T -> asharia",   "T.type = float",                        "T.type (Synthesized)"),
        ("L -> L1 , id",   "L1.in = L.in; addType(id.entry, L.in)", "L1.in (Inherited), id.type (Action)"),
        ("L -> id",        "addType(id.entry, L.in)",               "id.type (Action)"),
    ]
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


def format_sdt_scheme() -> str:
    """Tabulate the SDT translation scheme with embedded semantic actions."""
    lines = [
        "SDT Translation Scheme (Postfix Translation / AST Construction):",
        "----------------------------------------------------------------",
        "  E  -> T E'",
        "  E' -> + T { print('+') } E'1",
        "  E' -> - T { print('-') } E'1",
        "  E' -> ε",
        "  T  -> F T'",
        "  T' -> * F { print('*') } T'1",
        "  T' -> / F { print('/') } T'1",
        "  T' -> ε",
        "  F  -> ( E )",
        "  F  -> id   { print(id.name) }",
        "  F  -> num  { print(num.val) }",
    ]
    return "\n".join(lines)
