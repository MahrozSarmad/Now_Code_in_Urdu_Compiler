"""Iterative data-flow analysis framework: Reaching Definitions and Live Variables.

Compiler Construction Concepts:
Dragon Book §9.2 & §9.3:
1. Reaching Definitions (Forward, Any-Path / Union Framework):
   Determines for each program point which variable definitions may reach that point.
   - GEN[B]: Definitions generated in B that reach the end of B.
   - KILL[B]: Definitions killed in B (definitions of the same variables anywhere in the function).
   - IN[B] = Union_{P in Pred[B]} OUT[P]
   - OUT[B] = GEN[B] U (IN[B] - KILL[B])

2. Live Variables (Backward, Any-Path / Union Framework):
   Determines for each variable whether its current value might be read along some future path.
   - DEF[B]: Variables assigned in B before any use in B.
   - USE[B]: Variables read in B before any assignment in B.
   - OUT[B] = Union_{S in Succ[B]} IN[S]
   - IN[B] = USE[B] U (OUT[B] - DEF[B])
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from zubaan.ir.tac import Quadruple, TACOp
from zubaan.optimizer.basic_blocks import BasicBlock
from zubaan.optimizer.cfg import CFG


def is_variable_name(name: Optional[str]) -> bool:
    """Return True if the operand name represents a named variable or compiler temporary."""
    if not name:
        return False
    # Exclude numeric literals, strings, booleans, labels
    if name.startswith(("'", '"')) or name.isdigit() or name in ("true", "false"):
        return False
    try:
        float(name)
        return False
    except ValueError:
        pass
    return True


def get_instruction_def(q: Quadruple) -> Optional[str]:
    """Return the variable defined by a Quadruple, if any."""
    if q.op in (
        TACOp.ASSIGN,
        TACOp.ADD,
        TACOp.SUB,
        TACOp.MUL,
        TACOp.DIV,
        TACOp.MOD,
        TACOp.NEG,
        TACOp.NOT,
        TACOp.CAST,
        TACOp.ALLOC_ARRAY,
        TACOp.ARRAY_READ,
        TACOp.READ,
    ):
        return q.result if is_variable_name(q.result) else None

    if q.op == TACOp.CALL and q.result:
        return q.result if is_variable_name(q.result) else None

    if q.op == TACOp.ARRAY_WRITE:
        # Array contents are modified, not the base array pointer variable itself
        return None

    return None


def get_instruction_uses(q: Quadruple) -> List[str]:
    """Return the variables used/read by a Quadruple."""
    uses: List[str] = []

    if q.op in (TACOp.ASSIGN, TACOp.NEG, TACOp.NOT, TACOp.CAST, TACOp.PARAM, TACOp.PRINT, TACOp.RETURN):
        if is_variable_name(q.arg1):
            uses.append(q.arg1)

    elif q.op in (
        TACOp.ADD,
        TACOp.SUB,
        TACOp.MUL,
        TACOp.DIV,
        TACOp.MOD,
        TACOp.IF_EQ,
        TACOp.IF_NE,
        TACOp.IF_LT,
        TACOp.IF_LE,
        TACOp.IF_GT,
        TACOp.IF_GE,
    ):
        if is_variable_name(q.arg1):
            uses.append(q.arg1)
        if is_variable_name(q.arg2):
            uses.append(q.arg2)

    elif q.op in (TACOp.IF_TRUE, TACOp.IF_FALSE):
        if is_variable_name(q.arg1):
            uses.append(q.arg1)

    elif q.op == TACOp.ARRAY_READ:
        if is_variable_name(q.arg1):
            uses.append(q.arg1)
        if is_variable_name(q.arg2):
            uses.append(q.arg2)

    elif q.op == TACOp.ARRAY_WRITE:
        if is_variable_name(q.result):
            uses.append(q.result)
        if is_variable_name(q.arg1):
            uses.append(q.arg1)
        if is_variable_name(q.arg2):
            uses.append(q.arg2)

    return uses


# ------------------------------------------------------------------------------
# 1. Reaching Definitions Data-Flow Analysis
# ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Definition:
    """Represents a specific definition instruction site: def_id: var = expr."""
    id: int
    var: str
    instr: Quadruple = field(hash=False, compare=False)


class ReachingDefinitionsAnalysis:
    """Computes reaching definitions across the CFG using fixed-point iteration."""

    def __init__(self, cfg: CFG):
        self.cfg = cfg
        self.definitions: List[Definition] = []
        self.var_to_defs: Dict[str, Set[Definition]] = {}
        self._collect_definitions()

        self.gen: Dict[int, Set[Definition]] = {}
        self.kill: Dict[int, Set[Definition]] = {}
        self._compute_gen_kill()

        self.in_defs: Dict[int, Set[Definition]] = {b.id: set() for b in cfg.blocks}
        self.out_defs: Dict[int, Set[Definition]] = {b.id: set() for b in cfg.blocks}
        self._solve()

    def _collect_definitions(self) -> None:
        def_id = 0
        for b in self.cfg.blocks:
            for q in b.instructions:
                defined_var = get_instruction_def(q)
                if defined_var:
                    d = Definition(id=def_id, var=defined_var, instr=q)
                    def_id += 1
                    self.definitions.append(d)
                    if defined_var not in self.var_to_defs:
                        self.var_to_defs[defined_var] = set()
                    self.var_to_defs[defined_var].add(d)

    def _compute_gen_kill(self) -> None:
        for b in self.cfg.blocks:
            gen_b: Set[Definition] = set()
            kill_b: Set[Definition] = set()

            for q in b.instructions:
                defined_var = get_instruction_def(q)
                if defined_var:
                    # Find definition record
                    for d in self.var_to_defs.get(defined_var, set()):
                        if d.instr is q:
                            # Current def kills previous defs of same var in B
                            gen_b = {g for g in gen_b if g.var != defined_var}
                            gen_b.add(d)
                            # Kills all other defs of this variable
                            kill_b.update(self.var_to_defs[defined_var] - {d})

            self.gen[b.id] = gen_b
            self.kill[b.id] = kill_b

    def _solve(self) -> None:
        """Fixed-point iteration: IN[B] = Union OUT[P], OUT[B] = GEN[B] U (IN[B] - KILL[B])."""
        changed = True
        while changed:
            changed = False
            for b in self.cfg.blocks:
                new_in: Set[Definition] = set()
                for p_id in self.cfg.predecessors[b.id]:
                    new_in.update(self.out_defs[p_id])

                self.in_defs[b.id] = new_in
                new_out = self.gen[b.id] | (new_in - self.kill[b.id])

                if new_out != self.out_defs[b.id]:
                    self.out_defs[b.id] = new_out
                    changed = True


# ------------------------------------------------------------------------------
# 2. Live Variables Data-Flow Analysis
# ------------------------------------------------------------------------------

class LiveVariablesAnalysis:
    """Computes live variables across the CFG using backward fixed-point iteration."""

    def __init__(self, cfg: CFG):
        self.cfg = cfg
        self.use: Dict[int, Set[str]] = {}
        self.def_set: Dict[int, Set[str]] = {}
        self._compute_use_def()

        self.in_live: Dict[int, Set[str]] = {b.id: set() for b in cfg.blocks}
        self.out_live: Dict[int, Set[str]] = {b.id: set() for b in cfg.blocks}
        self._solve()

    def _compute_use_def(self) -> None:
        for b in self.cfg.blocks:
            use_b: Set[str] = set()
            def_b: Set[str] = set()

            for q in b.instructions:
                uses = get_instruction_uses(q)
                for u in uses:
                    if u not in def_b:
                        use_b.add(u)

                d = get_instruction_def(q)
                if d and d not in use_b:
                    def_b.add(d)

            self.use[b.id] = use_b
            self.def_set[b.id] = def_b

    def _solve(self) -> None:
        """Backward fixed-point iteration: OUT[B] = Union IN[S], IN[B] = USE[B] U (OUT[B] - DEF[B])."""
        changed = True
        while changed:
            changed = False
            # Iterate in reverse topological order / reverse block list for faster convergence
            for b in reversed(self.cfg.blocks):
                new_out: Set[str] = set()
                for s_id in self.cfg.successors[b.id]:
                    new_out.update(self.in_live[s_id])

                self.out_live[b.id] = new_out
                new_in = self.use[b.id] | (new_out - self.def_set[b.id])

                if new_in != self.in_live[b.id]:
                    self.in_live[b.id] = new_in
                    changed = True
