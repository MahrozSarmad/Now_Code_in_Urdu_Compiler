"""Control Flow Graph (CFG) representation and analysis.

Compiler Construction Concepts:
1. Control Flow Graph:
   A directed graph G = (V, E) where vertices V are basic blocks and directed
   edges E represent transfers of control between basic blocks.
2. Dominator Trees and Dominance Frontiers:
   A node d dominates node n (d dom n) if every path from the entry node to n must go through d.
   Used for loop detection, loop-invariant code motion, and SSA form construction.
3. Natural Loops:
   Identified by back-edges (edges A -> B where B dominates A).
4. Visualization:
   Mermaid and Graphviz DOT graph export for compiler debugging and academic review.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp
from zubaan.optimizer.basic_blocks import BasicBlock, JUMP_OPS, TERMINATOR_OPS, split_into_basic_blocks
from zubaan.ir.tac import TACProgram


@dataclass
class NaturalLoop:
    """Represents a natural loop identified by a back-edge header -> tail."""
    header: int
    tail: int
    blocks: Set[int] = field(default_factory=set)


class CFG:
    """Control Flow Graph constructed from a sequence of BasicBlocks."""

    def __init__(self, blocks: List[BasicBlock], func_name: Optional[str] = None):
        self.func_name = func_name or "main"
        self.blocks: List[BasicBlock] = blocks
        self.block_map: Dict[int, BasicBlock] = {b.id: b for b in blocks}
        self.label_to_block_id: Dict[str, int] = {}

        # Edges
        self.successors: Dict[int, List[int]] = {b.id: [] for b in blocks}
        self.predecessors: Dict[int, List[int]] = {b.id: [] for b in blocks}
        self.edge_labels: Dict[Tuple[int, int], str] = {}

        self._build_edges()
        self.dominators: Dict[int, Set[int]] = {}
        self.immediate_dominators: Dict[int, Optional[int]] = {}
        self._compute_dominators()

    def _build_edges(self) -> None:
        """Construct control flow edges based on jump instructions and fallthroughs."""
        # Index labels to blocks
        for b in self.blocks:
            for q in b.instructions:
                if q.op == TACOp.LABEL and q.result:
                    self.label_to_block_id[q.result] = b.id

        for i, b in enumerate(self.blocks):
            if not b.instructions:
                if i + 1 < len(self.blocks):
                    self._add_edge(b.id, self.blocks[i + 1].id, "fallthrough")
                continue

            last = b.instructions[-1]

            if last.op == TACOp.RETURN:
                # Terminal block, no successors inside function
                pass

            elif last.op == TACOp.JMP:
                # Unconditional jump
                if last.result and last.result in self.label_to_block_id:
                    target_id = self.label_to_block_id[last.result]
                    self._add_edge(b.id, target_id, "jump")

            elif last.op in JUMP_OPS:
                # Conditional jump: one edge to target, one fallthrough
                if last.result and last.result in self.label_to_block_id:
                    target_id = self.label_to_block_id[last.result]
                    self._add_edge(b.id, target_id, "true")

                if i + 1 < len(self.blocks):
                    self._add_edge(b.id, self.blocks[i + 1].id, "false")

            else:
                # Straight fallthrough
                if i + 1 < len(self.blocks):
                    self._add_edge(b.id, self.blocks[i + 1].id, "fallthrough")

    def _add_edge(self, src: int, dst: int, kind: str) -> None:
        if dst not in self.successors[src]:
            self.successors[src].append(dst)
        if src not in self.predecessors[dst]:
            self.predecessors[dst].append(src)
        self.edge_labels[(src, dst)] = kind

    def _compute_dominators(self) -> None:
        """Iterative algorithm for computing dominators: D(n) = {n} U (intersection of D(p) for p in preds)."""
        if not self.blocks:
            return

        entry_id = self.blocks[0].id
        all_blocks = {b.id for b in self.blocks}

        self.dominators = {b.id: set(all_blocks) for b in self.blocks}
        self.dominators[entry_id] = {entry_id}

        changed = True
        while changed:
            changed = False
            for b in self.blocks:
                if b.id == entry_id:
                    continue
                preds = self.predecessors[b.id]
                if preds:
                    new_dom = set(all_blocks)
                    for p in preds:
                        new_dom &= self.dominators[p]
                    new_dom.add(b.id)
                else:
                    new_dom = {b.id}

                if new_dom != self.dominators[b.id]:
                    self.dominators[b.id] = new_dom
                    changed = True

        # Compute immediate dominators (idom)
        for b_id in all_blocks:
            strict_doms = self.dominators[b_id] - {b_id}
            if not strict_doms:
                self.immediate_dominators[b_id] = None
                continue
            # The immediate dominator dominates b_id and does not dominate any other strict dominator of b_id
            for candidate in strict_doms:
                other_doms = strict_doms - {candidate}
                if all(candidate not in self.dominators[other] for other in other_doms):
                    self.immediate_dominators[b_id] = candidate
                    break

    def find_natural_loops(self) -> List[NaturalLoop]:
        """Identify natural loops using back-edges (u -> v where v dominates u)."""
        loops: List[NaturalLoop] = []
        for src, dsts in self.successors.items():
            for dst in dsts:
                if dst in self.dominators.get(src, set()):
                    # Back-edge found: src -> dst (header is dst, tail is src)
                    header = dst
                    tail = src
                    loop_blocks = {header, tail}
                    stack = []
                    if tail != header:
                        stack.append(tail)

                    while stack:
                        m = stack.pop()
                        for p in self.predecessors.get(m, []):
                            if p not in loop_blocks:
                                loop_blocks.add(p)
                                stack.append(p)

                    loops.append(NaturalLoop(header=header, tail=tail, blocks=loop_blocks))
        return loops

    def to_mermaid(self) -> str:
        """Render CFG as a Mermaid diagram flowchart."""
        lines = ["flowchart TD"]
        for b in self.blocks:
            # Build short instruction preview
            preview_lines = []
            for q in b.instructions[:4]:
                escaped = str(q).replace('"', "'")
                preview_lines.append(escaped)
            if len(b.instructions) > 4:
                preview_lines.append(f"... (+{len(b.instructions) - 4} more)")
            content = "<br/>".join(preview_lines) if preview_lines else "empty"
            lines.append(f'    B{b.id}["<b>{b.name}</b><br/>{content}"]')

        for (src, dst), kind in self.edge_labels.items():
            if kind == "true":
                lines.append(f"    B{src} -->|true| B{dst}")
            elif kind == "false":
                lines.append(f"    B{src} -->|false| B{dst}")
            elif kind == "jump":
                lines.append(f"    B{src} -->|jump| B{dst}")
            else:
                lines.append(f"    B{src} --> B{dst}")

        return "\n".join(lines)

    def to_dot(self) -> str:
        """Render CFG as Graphviz DOT format."""
        lines = [f'digraph CFG_{self.func_name} {{', '    node [shape=box, fontname="Courier"];']
        for b in self.blocks:
            code = "\\n".join(str(q).replace('"', '\\"') for q in b.instructions)
            label = f"{b.name}:\\n{code}"
            lines.append(f'    B{b.id} [label="{label}"];')

        for (src, dst), kind in self.edge_labels.items():
            if kind in ("true", "false", "jump"):
                lines.append(f'    B{src} -> B{dst} [label="{kind}"];')
            else:
                lines.append(f'    B{src} -> B{dst};')

        lines.append("}")
        return "\n".join(lines)


def build_cfg_for_program(program: TACProgram) -> Dict[str, CFG]:
    """Build CFGs partitioned per function from a TACProgram."""
    blocks = split_into_basic_blocks(program)
    funcs: Dict[str, List[BasicBlock]] = {}

    current_func = "global"
    for b in blocks:
        if b.func_name:
            current_func = b.func_name
        if current_func not in funcs:
            funcs[current_func] = []
        funcs[current_func].append(b)

    return {fname: CFG(fblocks, func_name=fname) for fname, fblocks in funcs.items()}
