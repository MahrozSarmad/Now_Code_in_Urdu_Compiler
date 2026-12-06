"""Type Checker and Semantic Analysis Engine for the Zubaan compiler.

Compiler Construction Concepts:
1. Static Type Checking & Type Inference:
   Verifies type consistency across declarations, assignments, arithmetic, logic, and calls.
   Supports implicit widening (poora -> asharia) and explicit casting.
2. Context-Sensitive Verification:
   Enforces declare-before-use, scope-level duplicate prevention, loop/switch break context,
   function overloading resolution, and static array bounds checks on constant indices.
3. Diagnostic Accumulation:
   Maintains line and column accuracy, aggregating all semantic faults in a single pass.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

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
from zubaan.semantic.symbol_table import (
    Symbol,
    SymbolKind,
    SymbolTable,
    TYPE_ASHARIA,
    TYPE_HARF,
    TYPE_KHALI,
    TYPE_LAFZ,
    TYPE_POORA,
    TYPE_SACH,
    ZubaanType,
)


@dataclass
class SemanticDiagnostic(Exception):
    """Represents a semantic analysis error with coordinate tracking."""
    message: str
    line: int
    column: int
    category: str = "Semantic"
    source_line: Optional[str] = None

    def __str__(self) -> str:
        base = f"[{self.category} Error] Line {self.line}, Column {self.column}: {self.message}"
        if self.source_line:
            pointer = " " * (self.column - 1) + "^"
            return f"{base}\n    {self.source_line}\n    {pointer}"
        return base

    def format_diagnostic(self, source_text: Optional[str] = None) -> str:
        if source_text and not self.source_line:
            lines = source_text.splitlines()
            if 0 < self.line <= len(lines):
                self.source_line = lines[self.line - 1]
        return str(self)


class TypeChecker:
    """Performs static type checking and semantic analysis on Zubaan ASTs."""

    def __init__(self, source_text: str = ""):
        self.source_text = source_text
        self.symbol_table = SymbolTable()
        self.errors: List[SemanticDiagnostic] = []
        self.node_types: Dict[int, ZubaanType] = {}

        self.loop_depth = 0
        self.switch_depth = 0
        self.current_function: Optional[FunctionDecl] = None
        self.function_has_return = False

    def _error(self, message: str, node: ASTNode) -> None:
        src_line = None
        if self.source_text:
            lines = self.source_text.splitlines()
            if 0 < node.line <= len(lines):
                src_line = lines[node.line - 1]
        self.errors.append(
            SemanticDiagnostic(
                message=message,
                line=node.line,
                column=node.column,
                source_line=src_line,
            )
        )

    def check(self, program: Program) -> Tuple[SymbolTable, List[SemanticDiagnostic]]:
        """Run two-pass semantic analysis over the program AST."""
        self._pass1_collect_declarations(program)
        self._pass2_analyze_program(program)
        return self.symbol_table, self.errors

    # --------------------------------------------------------------------------
    # Pass 1: Forward Declarations Collection
    # --------------------------------------------------------------------------

    def _pass1_collect_declarations(self, program: Program) -> None:
        """Collect all global variables and function signatures."""
        for decl in program.declarations:
            if isinstance(decl, FunctionDecl):
                # Build parameter types
                param_types: List[ZubaanType] = []
                param_names: List[str] = []
                seen_names: Set[str] = set()

                for p in decl.params:
                    if p.name in seen_names:
                        self._error(f"Duplicate parameter name '{p.name}' in function '{decl.name}'", p)
                    seen_names.add(p.name)
                    p_type = ZubaanType(name=p.param_type, is_array=p.is_array)
                    param_types.append(p_type)
                    param_names.append(p.name)

                ret_type = ZubaanType(name=decl.return_type)
                func_sym = Symbol(
                    name=decl.name,
                    symbol_type=ret_type,
                    kind=SymbolKind.FUNCTION,
                    scope_level=0,
                    line=decl.line,
                    column=decl.column,
                    param_types=param_types,
                    param_names=param_names,
                    return_type=ret_type,
                )
                success = self.symbol_table.define(func_sym)
                if not success:
                    self._error(
                        f"Duplicate function definition for '{decl.name}' with identical signature ({', '.join(str(t) for t in param_types)})",
                        decl,
                    )

    # --------------------------------------------------------------------------
    # Pass 2: Semantic Analysis & Type Checking
    # --------------------------------------------------------------------------

    def _pass2_analyze_program(self, program: Program) -> None:
        for decl in program.declarations:
            if isinstance(decl, VarDecl):
                self._check_var_decl(decl)
            elif isinstance(decl, FunctionDecl):
                self._check_function_decl(decl)

        # Check that entry point 'kaam shuru()' exists
        shuru_entry = self.symbol_table.lookup("shuru")
        if shuru_entry is None:
            self._error("Missing required entry-point function 'kaam shuru()'", program)
        else:
            cand, _ = self.symbol_table.resolve_function("shuru", [])
            if cand is None:
                self._error("Entry-point 'kaam shuru()' must take 0 arguments", program)

    def _check_var_decl(self, decl: VarDecl) -> None:
        # Check for void variable type
        if decl.var_type == "khali":
            self._error("Cannot declare variable of type 'khali' (void)", decl)
            return

        is_arr = decl.array_size is not None
        vtype = ZubaanType(name=decl.var_type, array_size=decl.array_size, is_array=is_arr)

        if is_arr and decl.array_size <= 0:
            self._error(f"Array size must be positive integer, got {decl.array_size}", decl)

        # Check duplicate declaration in current scope
        if self.symbol_table.lookup_current(decl.name) is not None:
            self._error(f"Redeclared identifier '{decl.name}' in the same scope", decl)
            return

        # Check initializer if present
        if decl.init is not None:
            if is_arr:
                if isinstance(decl.init, ArrayLiteral):
                    # Check each element
                    if len(decl.init.elements) > (decl.array_size or 0):
                        self._error(
                            f"Array initializer has {len(decl.init.elements)} elements; declared size is {decl.array_size}",
                            decl.init,
                        )
                    for elem in decl.init.elements:
                        elem_type = self._check_expr(elem)
                        elem_base = ZubaanType(name=decl.var_type)
                        if not elem_type.is_compatible_with(elem_base):
                            self._error(
                                f"Type mismatch in array initializer: cannot convert '{elem_type}' to array element type '{elem_base}'",
                                elem,
                            )
                else:
                    init_t = self._check_expr(decl.init)
                    if not init_t.is_compatible_with(vtype):
                        self._error(f"Cannot initialize array '{decl.name}' with type '{init_t}'", decl.init)
            else:
                init_t = self._check_expr(decl.init)
                if not init_t.is_compatible_with(vtype):
                    self._error(
                        f"Type mismatch: cannot initialize variable '{decl.name}' of type '{vtype}' with expression of type '{init_t}'",
                        decl.init,
                    )

        sym = Symbol(
            name=decl.name,
            symbol_type=vtype,
            kind=SymbolKind.ARRAY if is_arr else SymbolKind.VARIABLE,
            scope_level=self.symbol_table.current_scope.level,
            line=decl.line,
            column=decl.column,
        )
        self.symbol_table.define(sym)

    def _check_function_decl(self, decl: FunctionDecl) -> None:
        self.current_function = decl
        self.function_has_return = False
        self.symbol_table.enter_scope(f"func_{decl.name}")

        # Define parameters
        for p in decl.params:
            ptype = ZubaanType(name=p.param_type, is_array=p.is_array)
            sym = Symbol(
                name=p.name,
                symbol_type=ptype,
                kind=SymbolKind.PARAMETER,
                scope_level=self.symbol_table.current_scope.level,
                line=p.line,
                column=p.column,
            )
            self.symbol_table.define(sym)

        # Check body block
        if decl.body:
            for stmt in decl.body.statements:
                self._check_stmt(stmt)

        # Check missing return on non-void functions
        if decl.return_type != "khali" and not self.function_has_return:
            self._error(f"Function '{decl.name}' declared to return '{decl.return_type}' is missing a return statement", decl)

        self.symbol_table.exit_scope()
        self.current_function = None

    def _check_stmt(self, stmt: ASTNode) -> None:
        if isinstance(stmt, VarDecl):
            self._check_var_decl(stmt)
        elif isinstance(stmt, Block):
            self.symbol_table.enter_scope("block")
            for s in stmt.statements:
                self._check_stmt(s)
            self.symbol_table.exit_scope()
        elif isinstance(stmt, AssignmentStmt):
            self._check_assignment_stmt(stmt)
        elif isinstance(stmt, IfStmt):
            self._check_if_stmt(stmt)
        elif isinstance(stmt, SwitchStmt):
            self._check_switch_stmt(stmt)
        elif isinstance(stmt, ForStmt):
            self._check_for_stmt(stmt)
        elif isinstance(stmt, WhileStmt):
            self._check_while_stmt(stmt)
        elif isinstance(stmt, DoWhileStmt):
            self._check_do_while_stmt(stmt)
        elif isinstance(stmt, BreakStmt):
            if self.loop_depth == 0 and self.switch_depth == 0:
                self._error("'roko' (break) statement is valid only inside loops or switch constructs", stmt)
        elif isinstance(stmt, ReturnStmt):
            self._check_return_stmt(stmt)
        elif isinstance(stmt, PrintStmt):
            for arg in stmt.args:
                t = self._check_expr(arg)
                if t.is_void():
                    self._error("Cannot pass void expression to 'likho'", arg)
        elif isinstance(stmt, InputStmt):
            t = self._check_expr(stmt.target)
            if t.is_void():
                self._error("Cannot read into void target in 'pucho'", stmt)
        elif isinstance(stmt, ExprStmt):
            self._check_expr(stmt.expr)

    def _check_assignment_stmt(self, stmt: AssignmentStmt) -> None:
        target_type = self._check_expr(stmt.target)
        val_type = self._check_expr(stmt.value)

        # Check if target is a function
        if isinstance(stmt.target, Identifier):
            sym = self.symbol_table.lookup(stmt.target.name)
            if sym is not None:
                if isinstance(sym, Symbol) and sym.kind == SymbolKind.FUNCTION:
                    self._error(f"Cannot assign to function '{stmt.target.name}'", stmt)
                    return
                elif isinstance(sym, list):
                    self._error(f"Cannot assign to function group '{stmt.target.name}'", stmt)
                    return

        # Check assignment operator compatibility
        if stmt.op in ("+=", "-=", "*=", "/="):
            if not target_type.is_numeric() or not val_type.is_numeric():
                if not (stmt.op == "+=" and target_type == TYPE_LAFZ):
                    self._error(
                        f"Operator '{stmt.op}' requires numeric operands, got '{target_type}' and '{val_type}'",
                        stmt,
                    )
                    return

        if not val_type.is_compatible_with(target_type):
            self._error(
                f"Type mismatch: cannot assign expression of type '{val_type}' to target of type '{target_type}'",
                stmt,
            )

    def _check_if_stmt(self, stmt: IfStmt) -> None:
        cond_t = self._check_expr(stmt.condition)
        if cond_t != TYPE_SACH:
            self._error(f"Condition in 'agar' must be boolean ('sach'), got '{cond_t}'", stmt.condition)

        self._check_stmt(stmt.then_block)
        for else_cond, else_blk in stmt.else_ifs:
            ei_t = self._check_expr(else_cond)
            if ei_t != TYPE_SACH:
                self._error(f"Condition in 'warna agar' must be boolean ('sach'), got '{ei_t}'", else_cond)
            self._check_stmt(else_blk)

        if stmt.else_block:
            self._check_stmt(stmt.else_block)

    def _check_switch_stmt(self, stmt: SwitchStmt) -> None:
        expr_t = self._check_expr(stmt.expr)
        if not expr_t.is_primitive():
            self._error(f"Switch expression must be a primitive scalar type, got '{expr_t}'", stmt.expr)

        self.switch_depth += 1
        seen_case_values: Set[Any] = set()

        for case in stmt.cases:
            val_t = self._check_expr(case.value)
            if not val_t.is_compatible_with(expr_t):
                self._error(
                    f"Case label type '{val_t}' incompatible with switch expression type '{expr_t}'",
                    case.value,
                )

            # Check for duplicate surat labels
            raw_val = getattr(case.value, "value", None)
            if raw_val is not None:
                if raw_val in seen_case_values:
                    self._error(f"Duplicate 'surat' label value '{raw_val}' in switch statement", case.value)
                seen_case_values.add(raw_val)

            for s in case.statements:
                self._check_stmt(s)

        if stmt.default_block:
            for s in stmt.default_block.statements:
                self._check_stmt(s)

        self.switch_depth -= 1

    def _check_for_stmt(self, stmt: ForStmt) -> None:
        self.symbol_table.enter_scope("for_loop")
        self.loop_depth += 1

        if stmt.init:
            self._check_stmt(stmt.init)
        if stmt.cond:
            c_t = self._check_expr(stmt.cond)
            if c_t != TYPE_SACH:
                self._error(f"Loop condition in 'dohrao' must be boolean ('sach'), got '{c_t}'", stmt.cond)
        if stmt.step:
            if isinstance(stmt.step, AssignmentStmt):
                self._check_assignment_stmt(stmt.step)
            else:
                self._check_expr(stmt.step)

        self._check_stmt(stmt.body)

        self.loop_depth -= 1
        self.symbol_table.exit_scope()

    def _check_while_stmt(self, stmt: WhileStmt) -> None:
        self.loop_depth += 1
        c_t = self._check_expr(stmt.cond)
        if c_t != TYPE_SACH:
            self._error(f"Loop condition in 'jabtak' must be boolean ('sach'), got '{c_t}'", stmt.cond)

        self._check_stmt(stmt.body)
        self.loop_depth -= 1

    def _check_do_while_stmt(self, stmt: DoWhileStmt) -> None:
        self.loop_depth += 1
        self._check_stmt(stmt.body)

        c_t = self._check_expr(stmt.cond)
        if c_t != TYPE_SACH:
            self._error(f"Condition in 'karo...jabtak' must be boolean ('sach'), got '{c_t}'", stmt.cond)
        self.loop_depth -= 1

    def _check_return_stmt(self, stmt: ReturnStmt) -> None:
        self.function_has_return = True
        if self.current_function is None:
            self._error("'wapis' (return) statement outside of any function", stmt)
            return

        expected_ret = ZubaanType(name=self.current_function.return_type)

        if expected_ret.is_void():
            if stmt.expr is not None:
                self._error(f"Function '{self.current_function.name}' is declared 'khali' (void) and cannot return a value", stmt)
        else:
            if stmt.expr is None:
                self._error(f"Function '{self.current_function.name}' declared to return '{expected_ret}' must return a value", stmt)
            else:
                ret_t = self._check_expr(stmt.expr)
                if not ret_t.is_compatible_with(expected_ret):
                    self._error(
                        f"Return type mismatch: expected '{expected_ret}', got expression of type '{ret_t}'",
                        stmt.expr,
                    )

    # --------------------------------------------------------------------------
    # Expression Type Inference
    # --------------------------------------------------------------------------

    def _check_expr(self, expr: ASTNode) -> ZubaanType:
        res = self._infer_expr(expr)
        self.node_types[id(expr)] = res
        return res

    def _infer_expr(self, expr: ASTNode) -> ZubaanType:
        if isinstance(expr, IntLiteral):
            return TYPE_POORA
        if isinstance(expr, FloatLiteral):
            return TYPE_ASHARIA
        if isinstance(expr, CharLiteral):
            return TYPE_HARF
        if isinstance(expr, StringLiteral):
            return TYPE_LAFZ
        if isinstance(expr, BoolLiteral):
            return TYPE_SACH

        if isinstance(expr, Identifier):
            sym = self.symbol_table.lookup(expr.name)
            if sym is None:
                self._error(f"Undeclared identifier '{expr.name}'", expr)
                return TYPE_POORA
            if isinstance(sym, Symbol):
                return sym.symbol_type
            elif isinstance(sym, list):
                # Function group reference without call
                return sym[0].symbol_type

        if isinstance(expr, CastExpr):
            inner_t = self._check_expr(expr.expr)
            if inner_t.is_void():
                self._error(f"Cannot cast void expression to '{expr.target_type}'", expr)
            return ZubaanType(name=expr.target_type)

        if isinstance(expr, UnaryExpr):
            inner_t = self._check_expr(expr.operand)
            if expr.op == "ulta":
                if inner_t != TYPE_SACH:
                    self._error(f"Logical 'ulta' operator requires boolean operand ('sach'), got '{inner_t}'", expr)
                return TYPE_SACH
            if expr.op in ("-", "+"):
                if not inner_t.is_numeric():
                    self._error(f"Unary '{expr.op}' requires numeric operand, got '{inner_t}'", expr)
                return inner_t

        if isinstance(expr, BinaryExpr):
            lt = self._check_expr(expr.left)
            rt = self._check_expr(expr.right)

            # Arithmetic
            if expr.op in ("+", "-", "*", "/"):
                if expr.op == "+" and (lt == TYPE_LAFZ or rt == TYPE_LAFZ):
                    return TYPE_LAFZ  # String concatenation
                if lt.is_numeric() and rt.is_numeric():
                    # If either is asharia, widened to asharia
                    if lt == TYPE_ASHARIA or rt == TYPE_ASHARIA:
                        return TYPE_ASHARIA
                    return TYPE_POORA
                self._error(f"Operator '{expr.op}' requires numeric operands, got '{lt}' and '{rt}'", expr)
                return TYPE_POORA

            if expr.op == "%":
                if lt == TYPE_POORA and rt == TYPE_POORA:
                    return TYPE_POORA
                self._error(f"Modulus operator '%' requires integer operands ('poora'), got '{lt}' and '{rt}'", expr)
                return TYPE_POORA

            # Relational
            if expr.op in ("<", "<=", ">", ">="):
                if lt.is_numeric() and rt.is_numeric():
                    return TYPE_SACH
                self._error(f"Comparison '{expr.op}' requires numeric operands, got '{lt}' and '{rt}'", expr)
                return TYPE_SACH

            # Equality
            if expr.op in ("==", "!="):
                if lt.is_compatible_with(rt) or rt.is_compatible_with(lt):
                    return TYPE_SACH
                self._error(f"Equality operator '{expr.op}' cannot compare incompatible types '{lt}' and '{rt}'", expr)
                return TYPE_SACH

            # Logical
            if expr.op in ("aur", "ya"):
                if lt == TYPE_SACH and rt == TYPE_SACH:
                    return TYPE_SACH
                self._error(f"Logical operator '{expr.op}' requires boolean operands ('sach'), got '{lt}' and '{rt}'", expr)
                return TYPE_SACH

        if isinstance(expr, ArrayAccess):
            sym = self.symbol_table.lookup(expr.array)
            if sym is None:
                self._error(f"Undeclared array identifier '{expr.array}'", expr)
                return TYPE_POORA
            if isinstance(sym, Symbol) and not sym.symbol_type.is_array:
                self._error(f"Identifier '{expr.array}' is not an array", expr)
                return sym.symbol_type

            # Check index type
            idx_t = self._check_expr(expr.index)
            if idx_t != TYPE_POORA:
                self._error(f"Array index must be of type 'poora' (integer), got '{idx_t}'", expr.index)

            # Static constant bounds check
            if isinstance(expr.index, IntLiteral) and isinstance(sym, Symbol):
                declared_size = sym.symbol_type.array_size
                if declared_size is not None:
                    if expr.index.value < 0 or expr.index.value >= declared_size:
                        self._error(
                            f"Array index out of bounds: index {expr.index.value} on array of size {declared_size}",
                            expr.index,
                        )

            elem_name = sym.symbol_type.name if isinstance(sym, Symbol) else "poora"
            return ZubaanType(name=elem_name)

        if isinstance(expr, CallExpr):
            arg_types = [self._check_expr(a) for a in expr.args]
            resolved_sym, err_msg = self.symbol_table.resolve_function(expr.callee, arg_types)
            if resolved_sym is None:
                self._error(err_msg, expr)
                return TYPE_POORA
            expr.resolved_params = [p.name for p in resolved_sym.param_types]
            return resolved_sym.return_type

        return TYPE_POORA
