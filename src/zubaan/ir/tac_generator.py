"""Intermediate Code Generator producing Three-Address Code (TAC) Quadruples.

Compiler Construction Concepts:
1. Syntax-Directed Translation into Three-Address Code:
   Linearizes tree-structured AST representations into atomic Quadruple instructions
   with explicit temporaries and control flow labels.
2. Backpatching (Dragon Book §6.7):
   Maintains lists of jumps whose targets are unknown at creation time (truelist and falselist).
   When the target label is finally synthesized, backpatch() resolves all placeholder jumps
   in a single pass, implementing boolean short-circuit evaluation (aur, ya, ulta).
3. Array Address Calculation:
   Transforms high-level array accesses a[i] into address offset multiplications
   and low-level array read/write operations: t_off = i * 4; x = a[t_off].
4. Activation Record & Calling Conventions:
   Translates function declarations and calls into PARAM, CALL, and RETURN sequences.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from zubaan.parser.ast_nodes import (
    ArrayAccess,
    ArrayLiteral,
    AssignmentStmt,
    ASTNode,
    BinaryExpr,
    Block,
    BoolLiteral,
    BreakStmt,
    CallExpr,
    CaseClause,
    CastExpr,
    CharLiteral,
    DoWhileStmt,
    ExprStmt,
    FloatLiteral,
    ForStmt,
    FunctionDecl,
    Identifier,
    IfStmt,
    InputStmt,
    IntLiteral,
    Param,
    PrintStmt,
    Program,
    ReturnStmt,
    StringLiteral,
    SwitchStmt,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from zubaan.ir.tac import Quadruple, TACOp, TACProgram


@dataclass
class BoolExprResult:
    """Represents jump lists for backpatching boolean short-circuit expressions."""
    truelist: List[int] = field(default_factory=list)
    falselist: List[int] = field(default_factory=list)


class TACGenerator:
    """Generates Three-Address Code (TAC) Quadruples with backpatching from a validated AST."""

    def __init__(self):
        self.program = TACProgram()
        self.temp_count = 0
        self.label_count = 0
        self.break_stack: List[str] = []
        self.overloaded_funcs: Set[str] = set()

    def new_temp(self) -> str:
        t = f"t{self.temp_count}"
        self.temp_count += 1
        return t

    def new_label(self) -> str:
        lbl = f"L{self.label_count}"
        self.label_count += 1
        return lbl

    def emit(
        self,
        op: TACOp,
        arg1: Optional[str] = None,
        arg2: Optional[str] = None,
        result: Optional[str] = None,
    ) -> int:
        return self.program.add(Quadruple(op=op, arg1=arg1, arg2=arg2, result=result))

    def backpatch(self, jump_indices: List[int], target_label: str) -> None:
        """Patch the target label into every placeholder jump instruction in jump_indices."""
        for idx in jump_indices:
            if 0 <= idx < len(self.program.instructions):
                self.program.instructions[idx].result = target_label

    def generate(self, ast: Program) -> TACProgram:
        """Top-level entry point to generate TAC for the complete program."""
        func_counts: Dict[str, int] = {}
        for decl in ast.declarations:
            if isinstance(decl, FunctionDecl):
                func_counts[decl.name] = func_counts.get(decl.name, 0) + 1
        self.overloaded_funcs = {name for name, count in func_counts.items() if count > 1}

        for decl in ast.declarations:
            if isinstance(decl, VarDecl):
                self._gen_var_decl(decl)
            elif isinstance(decl, FunctionDecl):
                self._gen_function_decl(decl)
        return self.program

    # --------------------------------------------------------------------------
    # Declarations & Functions
    # --------------------------------------------------------------------------

    def _gen_var_decl(self, decl: VarDecl) -> None:
        if decl.array_size is not None:
            # Allocate array
            self.emit(TACOp.ALLOC_ARRAY, arg1=decl.var_type, arg2=str(decl.array_size), result=decl.name)
            if isinstance(decl.init, ArrayLiteral):
                for i, elem in enumerate(decl.init.elements):
                    elem_val = self._gen_expr(elem)
                    t_off = self.new_temp()
                    self.emit(TACOp.MUL, str(i), "4", t_off)
                    self.emit(TACOp.ARRAY_WRITE, t_off, elem_val, decl.name)
        elif decl.init is not None:
            val = self._gen_expr(decl.init)
            self.emit(TACOp.ASSIGN, val, None, decl.name)

    def _gen_function_decl(self, decl: FunctionDecl) -> None:
        func_name = decl.name
        if decl.name in self.overloaded_funcs:
            func_name = f"{decl.name}__{'_'.join(p.param_type for p in decl.params)}"
        params_str = ",".join(p.name for p in decl.params) if decl.params else None
        self.emit(TACOp.FUNC_BEGIN, arg1=func_name, arg2=params_str)

        if decl.body:
            for stmt in decl.body.statements:
                self._gen_stmt(stmt)

        # Fallback return for void functions
        if not self.program.instructions or self.program.instructions[-1].op != TACOp.RETURN:
            self.emit(TACOp.RETURN)

        self.emit(TACOp.FUNC_END, arg1=func_name)

    # --------------------------------------------------------------------------
    # Statements & Control Flow
    # --------------------------------------------------------------------------

    def _gen_stmt(self, stmt: ASTNode) -> None:
        if isinstance(stmt, VarDecl):
            self._gen_var_decl(stmt)
        elif isinstance(stmt, Block):
            for s in stmt.statements:
                self._gen_stmt(s)
        elif isinstance(stmt, AssignmentStmt):
            self._gen_assignment_stmt(stmt)
        elif isinstance(stmt, IfStmt):
            self._gen_if_stmt(stmt)
        elif isinstance(stmt, SwitchStmt):
            self._gen_switch_stmt(stmt)
        elif isinstance(stmt, ForStmt):
            self._gen_for_stmt(stmt)
        elif isinstance(stmt, WhileStmt):
            self._gen_while_stmt(stmt)
        elif isinstance(stmt, DoWhileStmt):
            self._gen_do_while_stmt(stmt)
        elif isinstance(stmt, BreakStmt):
            if self.break_stack:
                self.emit(TACOp.JMP, result=self.break_stack[-1])
        elif isinstance(stmt, ReturnStmt):
            if stmt.expr is not None:
                val = self._gen_expr(stmt.expr)
                self.emit(TACOp.RETURN, arg1=val)
            else:
                self.emit(TACOp.RETURN)
        elif isinstance(stmt, PrintStmt):
            for i, arg in enumerate(stmt.args):
                val = self._gen_expr(arg)
                is_last = (i == len(stmt.args) - 1)
                self.emit(TACOp.PRINT, arg1=val, arg2="last" if is_last else "more")
        elif isinstance(stmt, InputStmt):
            if isinstance(stmt.target, Identifier):
                self.emit(TACOp.READ, result=stmt.target.name)
            elif isinstance(stmt.target, ArrayAccess):
                t_in = self.new_temp()
                self.emit(TACOp.READ, result=t_in)
                idx = self._gen_expr(stmt.target.index)
                t_off = self.new_temp()
                self.emit(TACOp.MUL, idx, "4", t_off)
                self.emit(TACOp.ARRAY_WRITE, t_off, t_in, stmt.target.array)
        elif isinstance(stmt, ExprStmt):
            self._gen_expr(stmt.expr)

    def _gen_assignment_stmt(self, stmt: AssignmentStmt) -> None:
        val = self._gen_expr(stmt.value)

        # Compound assignment handling: x += y => x = x + y
        op_map = {"+=": TACOp.ADD, "-=": TACOp.SUB, "*=": TACOp.MUL, "/=": TACOp.DIV}

        if isinstance(stmt.target, Identifier):
            target_name = stmt.target.name
            if stmt.op in op_map:
                t = self.new_temp()
                self.emit(op_map[stmt.op], target_name, val, t)
                self.emit(TACOp.ASSIGN, t, None, target_name)
            else:
                self.emit(TACOp.ASSIGN, val, None, target_name)

        elif isinstance(stmt.target, ArrayAccess):
            idx = self._gen_expr(stmt.target.index)
            t_off = self.new_temp()
            self.emit(TACOp.MUL, idx, "4", t_off)

            if stmt.op in op_map:
                curr_val = self.new_temp()
                self.emit(TACOp.ARRAY_READ, stmt.target.array, t_off, curr_val)
                new_val = self.new_temp()
                self.emit(op_map[stmt.op], curr_val, val, new_val)
                self.emit(TACOp.ARRAY_WRITE, t_off, new_val, stmt.target.array)
            else:
                self.emit(TACOp.ARRAY_WRITE, t_off, val, stmt.target.array)

    def _gen_if_stmt(self, stmt: IfStmt) -> None:
        # Boolean condition with backpatching
        b_res = self._gen_bool_expr(stmt.condition)
        then_lbl = self.new_label()
        self.backpatch(b_res.truelist, then_lbl)
        self.emit(TACOp.LABEL, result=then_lbl)
        self._gen_stmt(stmt.then_block)

        exit_jumps: List[int] = []

        if not stmt.else_ifs and not stmt.else_block:
            end_lbl = self.new_label()
            self.backpatch(b_res.falselist, end_lbl)
            self.emit(TACOp.LABEL, result=end_lbl)
            return

        exit_jumps.append(self.emit(TACOp.JMP))
        current_false_list = b_res.falselist

        # Handle 'warna agar' ladder
        for else_cond, else_blk in stmt.else_ifs:
            ei_lbl = self.new_label()
            self.backpatch(current_false_list, ei_lbl)
            self.emit(TACOp.LABEL, result=ei_lbl)

            ei_b_res = self._gen_bool_expr(else_cond)
            ei_then_lbl = self.new_label()
            self.backpatch(ei_b_res.truelist, ei_then_lbl)
            self.emit(TACOp.LABEL, result=ei_then_lbl)
            self._gen_stmt(else_blk)
            exit_jumps.append(self.emit(TACOp.JMP))
            current_false_list = ei_b_res.falselist

        # Handle final 'warna' block
        if stmt.else_block:
            else_lbl = self.new_label()
            self.backpatch(current_false_list, else_lbl)
            self.emit(TACOp.LABEL, result=else_lbl)
            self._gen_stmt(stmt.else_block)
            end_lbl = self.new_label()
            self.backpatch(exit_jumps, end_lbl)
            self.emit(TACOp.LABEL, result=end_lbl)
        else:
            end_lbl = self.new_label()
            self.backpatch(exit_jumps, end_lbl)
            self.backpatch(current_false_list, end_lbl)
            self.emit(TACOp.LABEL, result=end_lbl)

    def _gen_switch_stmt(self, stmt: SwitchStmt) -> None:
        expr_val = self._gen_expr(stmt.expr)
        end_lbl = self.new_label()
        self.break_stack.append(end_lbl)

        case_lbls = [self.new_label() for _ in stmt.cases]
        default_lbl = self.new_label() if stmt.default_block else end_lbl

        # Emit comparisons
        for i, case in enumerate(stmt.cases):
            case_val = self._gen_expr(case.value)
            self.emit(TACOp.IF_EQ, expr_val, case_val, case_lbls[i])
        self.emit(TACOp.JMP, result=default_lbl)

        # Emit case blocks
        for i, case in enumerate(stmt.cases):
            self.emit(TACOp.LABEL, result=case_lbls[i])
            for s in case.statements:
                self._gen_stmt(s)

        # Emit default block
        if stmt.default_block:
            self.emit(TACOp.LABEL, result=default_lbl)
            for s in stmt.default_block.statements:
                self._gen_stmt(s)

        self.emit(TACOp.LABEL, result=end_lbl)
        self.break_stack.pop()

    def _gen_for_stmt(self, stmt: ForStmt) -> None:
        if stmt.init:
            self._gen_stmt(stmt.init)

        cond_lbl = self.new_label()
        body_lbl = self.new_label()
        step_lbl = self.new_label()
        end_lbl = self.new_label()
        self.break_stack.append(end_lbl)

        self.emit(TACOp.LABEL, result=cond_lbl)
        if stmt.cond:
            b_res = self._gen_bool_expr(stmt.cond)
            self.backpatch(b_res.truelist, body_lbl)
            self.backpatch(b_res.falselist, end_lbl)
        else:
            self.emit(TACOp.JMP, result=body_lbl)

        self.emit(TACOp.LABEL, result=body_lbl)
        self._gen_stmt(stmt.body)

        self.emit(TACOp.LABEL, result=step_lbl)
        if stmt.step:
            if isinstance(stmt.step, AssignmentStmt):
                self._gen_assignment_stmt(stmt.step)
            else:
                self._gen_expr(stmt.step)

        self.emit(TACOp.JMP, result=cond_lbl)
        self.emit(TACOp.LABEL, result=end_lbl)
        self.break_stack.pop()

    def _gen_while_stmt(self, stmt: WhileStmt) -> None:
        cond_lbl = self.new_label()
        body_lbl = self.new_label()
        end_lbl = self.new_label()
        self.break_stack.append(end_lbl)

        self.emit(TACOp.LABEL, result=cond_lbl)
        b_res = self._gen_bool_expr(stmt.cond)
        self.backpatch(b_res.truelist, body_lbl)
        self.backpatch(b_res.falselist, end_lbl)

        self.emit(TACOp.LABEL, result=body_lbl)
        self._gen_stmt(stmt.body)
        self.emit(TACOp.JMP, result=cond_lbl)

        self.emit(TACOp.LABEL, result=end_lbl)
        self.break_stack.pop()

    def _gen_do_while_stmt(self, stmt: DoWhileStmt) -> None:
        body_lbl = self.new_label()
        cond_lbl = self.new_label()
        end_lbl = self.new_label()
        self.break_stack.append(end_lbl)

        self.emit(TACOp.LABEL, result=body_lbl)
        self._gen_stmt(stmt.body)

        self.emit(TACOp.LABEL, result=cond_lbl)
        b_res = self._gen_bool_expr(stmt.cond)
        self.backpatch(b_res.truelist, body_lbl)
        self.backpatch(b_res.falselist, end_lbl)

        self.emit(TACOp.LABEL, result=end_lbl)
        self.break_stack.pop()

    # --------------------------------------------------------------------------
    # Expressions & Backpatching
    # --------------------------------------------------------------------------

    def _gen_expr(self, expr: ASTNode) -> str:
        if isinstance(expr, IntLiteral):
            return str(expr.value)
        if isinstance(expr, FloatLiteral):
            return str(expr.value)
        if isinstance(expr, CharLiteral):
            return repr(expr.value)
        if isinstance(expr, StringLiteral):
            return repr(expr.value)
        if isinstance(expr, BoolLiteral):
            return "1" if expr.value else "0"

        if isinstance(expr, Identifier):
            return expr.name

        if isinstance(expr, ArrayAccess):
            idx = self._gen_expr(expr.index)
            t_off = self.new_temp()
            self.emit(TACOp.MUL, idx, "4", t_off)
            t_val = self.new_temp()
            self.emit(TACOp.ARRAY_READ, expr.array, t_off, t_val)
            return t_val

        if isinstance(expr, CastExpr):
            inner = self._gen_expr(expr.expr)
            t = self.new_temp()
            self.emit(TACOp.CAST, inner, expr.target_type, t)
            return t

        if isinstance(expr, UnaryExpr):
            if expr.op == "ulta":
                # Convert bool expression to temporary value
                return self._materialize_bool_expr(expr)
            operand = self._gen_expr(expr.operand)
            t = self.new_temp()
            if expr.op == "-":
                self.emit(TACOp.NEG, operand, None, t)
            else:
                self.emit(TACOp.ASSIGN, operand, None, t)
            return t

        if isinstance(expr, BinaryExpr):
            if expr.op in ("aur", "ya", "==", "!=", "<", "<=", ">", ">="):
                return self._materialize_bool_expr(expr)

            l = self._gen_expr(expr.left)
            r = self._gen_expr(expr.right)
            t = self.new_temp()

            op_map = {
                "+": TACOp.ADD,
                "-": TACOp.SUB,
                "*": TACOp.MUL,
                "/": TACOp.DIV,
                "%": TACOp.MOD,
            }

            self.emit(op_map[expr.op], l, r, t)
            return t

        if isinstance(expr, CallExpr):
            callee_name = expr.callee
            if callee_name in self.overloaded_funcs and hasattr(expr, "resolved_params"):
                callee_name = f"{expr.callee}__{'_'.join(expr.resolved_params)}"
            arg_vals = [self._gen_expr(a) for a in expr.args]
            for val in arg_vals:
                self.emit(TACOp.PARAM, arg1=val)
            t_res = self.new_temp()
            self.emit(TACOp.CALL, callee_name, str(len(arg_vals)), t_res)
            return t_res

        return "0"

    def _gen_bool_expr(self, expr: ASTNode) -> BoolExprResult:
        """Backpatching evaluation for short-circuit boolean expressions."""
        if isinstance(expr, BinaryExpr):
            if expr.op == "aur":
                b1 = self._gen_bool_expr(expr.left)
                m_lbl = self.new_label()
                self.emit(TACOp.LABEL, result=m_lbl)
                self.backpatch(b1.truelist, m_lbl)
                b2 = self._gen_bool_expr(expr.right)
                return BoolExprResult(
                    truelist=b2.truelist,
                    falselist=b1.falselist + b2.falselist,
                )
            if expr.op == "ya":
                b1 = self._gen_bool_expr(expr.left)
                m_lbl = self.new_label()
                self.emit(TACOp.LABEL, result=m_lbl)
                self.backpatch(b1.falselist, m_lbl)
                b2 = self._gen_bool_expr(expr.right)
                return BoolExprResult(
                    truelist=b1.truelist + b2.truelist,
                    falselist=b2.falselist,
                )
            if expr.op in ("==", "!=", "<", "<=", ">", ">="):
                l = self._gen_expr(expr.left)
                r = self._gen_expr(expr.right)
                rel_map = {
                    "==": TACOp.IF_EQ, "!=": TACOp.IF_NE,
                    "<": TACOp.IF_LT, "<=": TACOp.IF_LE,
                    ">": TACOp.IF_GT, ">=": TACOp.IF_GE,
                }
                true_idx = self.emit(rel_map[expr.op], l, r, "")
                false_idx = self.emit(TACOp.JMP, None, None, "")
                return BoolExprResult(truelist=[true_idx], falselist=[false_idx])

        if isinstance(expr, UnaryExpr) and expr.op == "ulta":
            b1 = self._gen_bool_expr(expr.operand)
            return BoolExprResult(truelist=b1.falselist, falselist=b1.truelist)

        # Fallback: evaluate as value and jump if true
        v = self._gen_expr(expr)
        true_idx = self.emit(TACOp.IF_TRUE, v, None, "")
        false_idx = self.emit(TACOp.JMP, None, None, "")
        return BoolExprResult(truelist=[true_idx], falselist=[false_idx])

    def _materialize_bool_expr(self, expr: ASTNode) -> str:
        """Convert a boolean short-circuit jump structure into a numeric temporary (0 or 1)."""
        b_res = self._gen_bool_expr(expr)
        t = self.new_temp()
        true_lbl = self.new_label()
        false_lbl = self.new_label()
        end_lbl = self.new_label()

        self.backpatch(b_res.truelist, true_lbl)
        self.backpatch(b_res.falselist, false_lbl)

        self.emit(TACOp.LABEL, result=true_lbl)
        self.emit(TACOp.ASSIGN, "1", None, t)
        self.emit(TACOp.JMP, result=end_lbl)

        self.emit(TACOp.LABEL, result=false_lbl)
        self.emit(TACOp.ASSIGN, "0", None, t)

        self.emit(TACOp.LABEL, result=end_lbl)
        return t
