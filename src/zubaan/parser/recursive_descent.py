"""Recursive-Descent Parser for the Zubaan programming language.

Compiler Construction Concepts:
1. Predictive Top-Down Parsing:
   A deterministic LL(1) recursive-descent parser where each non-terminal
   in `grammar.bnf` corresponds directly to a parsing method.
2. Operator Precedence Stratification:
   Expressions are parsed through stratified tiers, guaranteeing that operator
   precedence and associativity match the formal grammar specification.
3. Panic-Mode Error Recovery:
   When an unexpected token is encountered, a SyntaxDiagnostic is recorded, and the
   parser synchronizes by discarding tokens until a boundary token (semicolon, closing brace,
   or statement-initiating keyword) is reached, enabling multiple syntax errors to be reported.
"""

from __future__ import annotations
from typing import List, Optional, Set, Tuple

from zubaan.lexer.tokens import Token, TokenType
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
from zubaan.parser.errors import SyntaxDiagnostic


SYNC_TOKENS: Set[TokenType] = {
    TokenType.SEMICOLON,
    TokenType.RBRACE,
    TokenType.BANAO,
    TokenType.KAAM,
    TokenType.AGAR,
    TokenType.WARNA,
    TokenType.CHUNO,
    TokenType.SURAT,
    TokenType.BAAQI,
    TokenType.DOHRAO,
    TokenType.JABTAK,
    TokenType.KARO,
    TokenType.LIKHO,
    TokenType.PUCHO,
    TokenType.ROKO,
    TokenType.WAPIS,
    TokenType.EOF,
}

PRIMITIVE_TYPES: Set[TokenType] = {
    TokenType.POORA,
    TokenType.ASHARIA,
    TokenType.HARF,
    TokenType.LAFZ,
    TokenType.SACH,
}


class Parser:
    """Predictive recursive-descent parser producing a typed AST."""

    def __init__(self, tokens: List[Token], source_text: str = ""):
        self.tokens = tokens
        self.source_text = source_text
        self.pos = 0
        self.errors: List[SyntaxDiagnostic] = []

    # --------------------------------------------------------------------------
    # Helper & Navigation Methods
    # --------------------------------------------------------------------------

    def _curr(self) -> Token:
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return self.tokens[-1]  # Return EOF

    def _peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx < len(self.tokens):
            return self.tokens[idx]
        return self.tokens[-1]

    def _match(self, *expected_types: TokenType) -> bool:
        return self._curr().type in expected_types

    def _advance(self) -> Token:
        tok = self._curr()
        if tok.type != TokenType.EOF:
            self.pos += 1
        return tok

    def _consume(self, expected_type: TokenType, error_msg: str) -> Token:
        if self._match(expected_type):
            return self._advance()
        tok = self._curr()
        self._error(f"{error_msg} (got {tok.lexeme!r} of type {tok.type.value})", tok)
        raise SyntaxError()

    def _error(self, message: str, token: Optional[Token] = None) -> None:
        tok = token or self._curr()
        src_line = None
        if self.source_text:
            lines = self.source_text.splitlines()
            if 0 < tok.line <= len(lines):
                src_line = lines[tok.line - 1]
        self.errors.append(
            SyntaxDiagnostic(
                message=message,
                line=tok.line,
                column=tok.column,
                token_lexeme=tok.lexeme,
                source_line=src_line,
            )
        )

    def _synchronize(self) -> None:
        """Discard tokens until reaching a synchronizing statement delimiter."""
        while not self._match(TokenType.EOF):
            if self._match(TokenType.SEMICOLON):
                self._advance()
                return
            if self._match(TokenType.RBRACE):
                return
            if self._curr().type in (
                TokenType.BANAO,
                TokenType.KAAM,
                TokenType.AGAR,
                TokenType.CHUNO,
                TokenType.DOHRAO,
                TokenType.JABTAK,
                TokenType.KARO,
                TokenType.LIKHO,
                TokenType.PUCHO,
                TokenType.ROKO,
                TokenType.WAPIS,
            ):
                return
            self._advance()

    # --------------------------------------------------------------------------
    # 1. Program & Top-Level Declarations
    # --------------------------------------------------------------------------

    def parse(self) -> Tuple[Optional[Program], List[SyntaxDiagnostic]]:
        """Entry point: parse full Zubaan program."""
        try:
            program_node = self._parse_program()
            return program_node, self.errors
        except Exception as e:
            if not self.errors:
                self._error(f"Fatal parsing failure: {e}")
            return None, self.errors

    def _parse_program(self) -> Program:
        # <program> ::= "zubaan" <identifier> "{" <top_level_list> "}"
        start_tok = self._consume(TokenType.ZUBAAN, "Expected 'zubaan' keyword at program start")
        name_tok = self._consume(TokenType.IDENTIFIER, "Expected program name identifier")
        self._consume(TokenType.LBRACE, "Expected '{' after program name")

        decls: List[ASTNode] = []
        while not self._match(TokenType.RBRACE, TokenType.EOF):
            try:
                decl = self._parse_top_level_decl()
                if decl:
                    decls.append(decl)
            except SyntaxError:
                self._synchronize()

        self._consume(TokenType.RBRACE, "Expected '}' closing program body")
        self._consume(TokenType.EOF, "Expected end of file after program block")

        return Program(
            name=name_tok.lexeme,
            declarations=decls,
            line=start_tok.line,
            column=start_tok.column,
        )

    def _parse_top_level_decl(self) -> Optional[ASTNode]:
        if self._match(TokenType.BANAO):
            return self._parse_var_decl()
        if self._match(TokenType.KAAM):
            return self._parse_function_decl()
        tok = self._curr()
        self._error(f"Expected global variable or function declaration, got '{tok.lexeme}'", tok)
        raise SyntaxError()

    # --------------------------------------------------------------------------
    # 2. Type System & Variable Declarations
    # --------------------------------------------------------------------------

    def _parse_type_spec(self) -> Tuple[str, Optional[int]]:
        """Parse primitive type or array type (e.g. poora or poora[5])."""
        if not any(self._match(t) for t in PRIMITIVE_TYPES):
            tok = self._curr()
            self._error(f"Expected type keyword (poora, asharia, harf, lafz, sach), got '{tok.lexeme}'", tok)
            raise SyntaxError()

        base_type = self._advance().lexeme
        array_size: Optional[int] = None

        if self._match(TokenType.LBRACKET):
            self._advance()
            size_tok = self._consume(TokenType.INT_LITERAL, "Expected integer array size")
            array_size = int(size_tok.lexeme)
            self._consume(TokenType.RBRACKET, "Expected ']' after array size")

        return base_type, array_size

    def _parse_var_decl(self) -> VarDecl:
        # <var_decl> ::= "banao" <type> <identifier> <var_init_opt> ";"
        banao_tok = self._consume(TokenType.BANAO, "Expected 'banao'")
        base_type, array_size = self._parse_type_spec()
        id_tok = self._consume(TokenType.IDENTIFIER, "Expected identifier in variable declaration")

        init_node: Optional[ASTNode] = None
        if self._match(TokenType.ASSIGN):
            self._advance()
            if self._match(TokenType.LBRACKET):
                init_node = self._parse_array_literal()
            else:
                init_node = self._parse_expr()

        self._consume(TokenType.SEMICOLON, "Expected ';' after variable declaration")

        return VarDecl(
            var_type=base_type,
            name=id_tok.lexeme,
            array_size=array_size,
            init=init_node,
            line=banao_tok.line,
            column=banao_tok.column,
        )

    def _parse_array_literal(self) -> ArrayLiteral:
        # <array_literal> ::= "[" <expr_list_opt> "]"
        lbracket = self._consume(TokenType.LBRACKET, "Expected '['")
        elements: List[ASTNode] = []
        if not self._match(TokenType.RBRACKET):
            elements.append(self._parse_expr())
            while self._match(TokenType.COMMA):
                self._advance()
                elements.append(self._parse_expr())
        self._consume(TokenType.RBRACKET, "Expected ']' after array elements")
        return ArrayLiteral(elements=elements, line=lbracket.line, column=lbracket.column)

    # --------------------------------------------------------------------------
    # 3. Functions
    # --------------------------------------------------------------------------

    def _parse_function_decl(self) -> FunctionDecl:
        # <function_decl> ::= "kaam" <identifier> "(" <param_list_opt> ")" <return_type_opt> <block>
        kaam_tok = self._consume(TokenType.KAAM, "Expected 'kaam'")
        name_tok = self._consume(TokenType.IDENTIFIER, "Expected function name")
        self._consume(TokenType.LPAREN, "Expected '(' after function name")

        params: List[Param] = []
        if not self._match(TokenType.RPAREN):
            params.append(self._parse_param())
            while self._match(TokenType.COMMA):
                self._advance()
                params.append(self._parse_param())

        self._consume(TokenType.RPAREN, "Expected ')' after parameters")

        # Optional return type: -> type
        return_type = "khali"
        if self._match(TokenType.ARROW):
            self._advance()
            if self._match(TokenType.KHALI):
                return_type = self._advance().lexeme
            elif any(self._match(t) for t in PRIMITIVE_TYPES):
                return_type = self._advance().lexeme
            else:
                tok = self._curr()
                self._error(f"Expected return type after '->', got '{tok.lexeme}'", tok)
                raise SyntaxError()

        body = self._parse_block()

        return FunctionDecl(
            name=name_tok.lexeme,
            params=params,
            return_type=return_type,
            body=body,
            line=kaam_tok.line,
            column=kaam_tok.column,
        )

    def _parse_param(self) -> Param:
        # <param> ::= <type> <identifier> | <primitive_type> "[" "]" <identifier>
        if not any(self._match(t) for t in PRIMITIVE_TYPES):
            tok = self._curr()
            self._error(f"Expected parameter type, got '{tok.lexeme}'", tok)
            raise SyntaxError()

        type_tok = self._advance()
        is_array = False

        if self._match(TokenType.LBRACKET):
            self._advance()
            # Can be [] or [5]
            if self._match(TokenType.INT_LITERAL):
                self._advance()
            self._consume(TokenType.RBRACKET, "Expected ']' in array parameter")
            is_array = True

        id_tok = self._consume(TokenType.IDENTIFIER, "Expected parameter identifier")
        return Param(
            param_type=type_tok.lexeme,
            name=id_tok.lexeme,
            is_array=is_array,
            line=type_tok.line,
            column=type_tok.column,
        )

    # --------------------------------------------------------------------------
    # 4. Statements & Blocks
    # --------------------------------------------------------------------------

    def _parse_block(self) -> Block:
        # <block> ::= "{" <stmt_list> "}"
        lbrace = self._consume(TokenType.LBRACE, "Expected '{' to start block")
        stmts: List[ASTNode] = []

        while not self._match(TokenType.RBRACE, TokenType.EOF):
            try:
                stmt = self._parse_stmt()
                if stmt:
                    stmts.append(stmt)
            except SyntaxError:
                self._synchronize()

        self._consume(TokenType.RBRACE, "Expected '}' closing block")
        return Block(statements=stmts, line=lbrace.line, column=lbrace.column)

    def _parse_stmt(self) -> Optional[ASTNode]:
        if self._match(TokenType.BANAO):
            return self._parse_var_decl()
        if self._match(TokenType.LBRACE):
            return self._parse_block()
        if self._match(TokenType.AGAR):
            return self._parse_if_stmt()
        if self._match(TokenType.CHUNO):
            return self._parse_switch_stmt()
        if self._match(TokenType.DOHRAO):
            return self._parse_for_stmt()
        if self._match(TokenType.JABTAK):
            return self._parse_while_stmt()
        if self._match(TokenType.KARO):
            return self._parse_do_while_stmt()
        if self._match(TokenType.ROKO):
            tok = self._advance()
            self._consume(TokenType.SEMICOLON, "Expected ';' after 'roko'")
            return BreakStmt(line=tok.line, column=tok.column)
        if self._match(TokenType.WAPIS):
            return self._parse_return_stmt()
        if self._match(TokenType.LIKHO):
            return self._parse_print_stmt()
        if self._match(TokenType.PUCHO):
            return self._parse_input_stmt()

        # Check for assignment statement vs expression statement
        if self._match(TokenType.IDENTIFIER):
            # Lookahead: identifier = ... or identifier += ... or identifier[...] = ...
            if self._is_assignment_start():
                return self._parse_assignment_stmt()

        # Fallback to expression statement
        return self._parse_expr_stmt()

    def _is_assignment_start(self) -> bool:
        # Look ahead to see if this identifier is followed by '=' or '+=' or '[' expr ']' '='
        if self._peek().type in (
            TokenType.ASSIGN,
            TokenType.PLUS_ASSIGN,
            TokenType.MINUS_ASSIGN,
            TokenType.STAR_ASSIGN,
            TokenType.SLASH_ASSIGN,
        ):
            return True
        if self._peek().type == TokenType.LBRACKET:
            # Skip until matching ']'
            idx = self.pos + 1
            depth = 0
            while idx < len(self.tokens):
                t = self.tokens[idx].type
                if t == TokenType.LBRACKET:
                    depth += 1
                elif t == TokenType.RBRACKET:
                    depth -= 1
                    if depth == 0:
                        # Check token immediately after ']'
                        if idx + 1 < len(self.tokens):
                            next_t = self.tokens[idx + 1].type
                            return next_t in (
                                TokenType.ASSIGN,
                                TokenType.PLUS_ASSIGN,
                                TokenType.MINUS_ASSIGN,
                                TokenType.STAR_ASSIGN,
                                TokenType.SLASH_ASSIGN,
                            )
                        break
                elif t in (TokenType.SEMICOLON, TokenType.EOF):
                    break
                idx += 1
        return False

    def _parse_assignment_stmt(self) -> AssignmentStmt:
        target = self._parse_lvalue()
        op_tok = self._curr()
        if op_tok.type not in (
            TokenType.ASSIGN,
            TokenType.PLUS_ASSIGN,
            TokenType.MINUS_ASSIGN,
            TokenType.STAR_ASSIGN,
            TokenType.SLASH_ASSIGN,
        ):
            self._error(f"Expected assignment operator (=, +=, -=, *=, /=), got '{op_tok.lexeme}'", op_tok)
            raise SyntaxError()
        self._advance()
        val = self._parse_expr()
        self._consume(TokenType.SEMICOLON, "Expected ';' after assignment")
        return AssignmentStmt(target=target, op=op_tok.lexeme, value=val, line=op_tok.line, column=op_tok.column)

    def _parse_lvalue(self) -> ASTNode:
        id_tok = self._consume(TokenType.IDENTIFIER, "Expected identifier in lvalue")
        if self._match(TokenType.LBRACKET):
            self._advance()
            idx_expr = self._parse_expr()
            self._consume(TokenType.RBRACKET, "Expected ']' after array index")
            return ArrayAccess(array=id_tok.lexeme, index=idx_expr, line=id_tok.line, column=id_tok.column)
        return Identifier(name=id_tok.lexeme, line=id_tok.line, column=id_tok.column)

    def _parse_if_stmt(self) -> IfStmt:
        # <if_stmt> ::= "agar" "(" <expr> ")" <block> <warna_agar_list> <warna_opt>
        agar_tok = self._consume(TokenType.AGAR, "Expected 'agar'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'agar'")
        cond = self._parse_expr()
        self._consume(TokenType.RPAREN, "Expected ')' after condition")
        then_block = self._parse_block()

        else_ifs: List[Tuple[ASTNode, Block]] = []
        else_block: Optional[Block] = None

        while self._match(TokenType.WARNA):
            self._advance()
            if self._match(TokenType.AGAR):
                self._advance()
                self._consume(TokenType.LPAREN, "Expected '(' after 'warna agar'")
                ei_cond = self._parse_expr()
                self._consume(TokenType.RPAREN, "Expected ')' after condition")
                ei_block = self._parse_block()
                else_ifs.append((ei_cond, ei_block))
            else:
                else_block = self._parse_block()
                break

        return IfStmt(
            condition=cond,
            then_block=then_block,
            else_ifs=else_ifs,
            else_block=else_block,
            line=agar_tok.line,
            column=agar_tok.column,
        )

    def _parse_switch_stmt(self) -> SwitchStmt:
        # <switch_stmt> ::= "chuno" "(" <expr> ")" "{" <case_list> <default_opt> "}"
        chuno_tok = self._consume(TokenType.CHUNO, "Expected 'chuno'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'chuno'")
        expr = self._parse_expr()
        self._consume(TokenType.RPAREN, "Expected ')' after switch expression")
        self._consume(TokenType.LBRACE, "Expected '{' to start switch body")

        cases: List[CaseClause] = []
        default_block: Optional[Block] = None

        while self._match(TokenType.SURAT):
            surat_tok = self._advance()
            val = self._parse_const_expr()
            self._consume(TokenType.COLON, "Expected ':' after case label")
            stmts: List[ASTNode] = []
            while not self._match(TokenType.SURAT, TokenType.BAAQI, TokenType.RBRACE, TokenType.EOF):
                stmt = self._parse_stmt()
                if stmt:
                    stmts.append(stmt)
            cases.append(CaseClause(value=val, statements=stmts, line=surat_tok.line, column=surat_tok.column))

        if self._match(TokenType.BAAQI):
            baaqi_tok = self._advance()
            self._consume(TokenType.COLON, "Expected ':' after 'baaqi'")
            stmts: List[ASTNode] = []
            while not self._match(TokenType.RBRACE, TokenType.EOF):
                stmt = self._parse_stmt()
                if stmt:
                    stmts.append(stmt)
            default_block = Block(statements=stmts, line=baaqi_tok.line, column=baaqi_tok.column)

        self._consume(TokenType.RBRACE, "Expected '}' closing switch body")
        return SwitchStmt(
            expr=expr,
            cases=cases,
            default_block=default_block,
            line=chuno_tok.line,
            column=chuno_tok.column,
        )

    def _parse_const_expr(self) -> ASTNode:
        tok = self._curr()
        if tok.type == TokenType.INT_LITERAL:
            self._advance()
            return IntLiteral(value=int(tok.lexeme), line=tok.line, column=tok.column)
        if tok.type == TokenType.CHAR_LITERAL:
            self._advance()
            return CharLiteral(value=tok.literal or "", line=tok.line, column=tok.column)
        if tok.type == TokenType.STRING_LITERAL:
            self._advance()
            return StringLiteral(value=tok.literal or "", line=tok.line, column=tok.column)
        if tok.type in (TokenType.SAHI, TokenType.GHALAT):
            self._advance()
            return BoolLiteral(value=(tok.type == TokenType.SAHI), line=tok.line, column=tok.column)
        self._error(f"Expected constant literal for case, got '{tok.lexeme}'", tok)
        raise SyntaxError()

    def _parse_for_stmt(self) -> ForStmt:
        # <for_stmt> ::= "dohrao" "(" <for_init> ";" <for_cond> ";" <for_step> ")" <block>
        dohrao_tok = self._consume(TokenType.DOHRAO, "Expected 'dohrao'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'dohrao'")

        # Init
        init_node: Optional[ASTNode] = None
        if self._match(TokenType.BANAO):
            banao_tok = self._advance()
            btype, arr_sz = self._parse_type_spec()
            name_tok = self._consume(TokenType.IDENTIFIER, "Expected loop variable identifier")
            self._consume(TokenType.ASSIGN, "Expected '=' in for init")
            init_val = self._parse_expr()
            init_node = VarDecl(
                var_type=btype,
                name=name_tok.lexeme,
                array_size=arr_sz,
                init=init_val,
                line=banao_tok.line,
                column=banao_tok.column,
            )
        elif not self._match(TokenType.SEMICOLON):
            init_node = self._parse_expr()

        self._consume(TokenType.SEMICOLON, "Expected ';' after for init")

        # Cond
        cond_node: Optional[ASTNode] = None
        if not self._match(TokenType.SEMICOLON):
            cond_node = self._parse_expr()

        self._consume(TokenType.SEMICOLON, "Expected ';' after for condition")

        # Step
        step_node: Optional[ASTNode] = None
        if not self._match(TokenType.RPAREN):
            # Step can be assignment `i = i + 1` or expression
            if self._match(TokenType.IDENTIFIER) and self._is_assignment_start():
                target = self._parse_lvalue()
                op_tok = self._advance()
                val = self._parse_expr()
                step_node = AssignmentStmt(
                    target=target,
                    op=op_tok.lexeme,
                    value=val,
                    line=op_tok.line,
                    column=op_tok.column,
                )
            else:
                step_node = self._parse_expr()

        self._consume(TokenType.RPAREN, "Expected ')' after for header")
        body = self._parse_block()

        return ForStmt(
            init=init_node,
            cond=cond_node,
            step=step_node,
            body=body,
            line=dohrao_tok.line,
            column=dohrao_tok.column,
        )

    def _parse_while_stmt(self) -> WhileStmt:
        # <while_stmt> ::= "jabtak" "(" <expr> ")" <block>
        tok = self._consume(TokenType.JABTAK, "Expected 'jabtak'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'jabtak'")
        cond = self._parse_expr()
        self._consume(TokenType.RPAREN, "Expected ')' after condition")
        body = self._parse_block()
        return WhileStmt(cond=cond, body=body, line=tok.line, column=tok.column)

    def _parse_do_while_stmt(self) -> DoWhileStmt:
        # <do_while_stmt> ::= "karo" <block> "jabtak" "(" <expr> ")" ";"
        tok = self._consume(TokenType.KARO, "Expected 'karo'")
        body = self._parse_block()
        self._consume(TokenType.JABTAK, "Expected 'jabtak' after do-while block")
        self._consume(TokenType.LPAREN, "Expected '(' after 'jabtak'")
        cond = self._parse_expr()
        self._consume(TokenType.RPAREN, "Expected ')' after condition")
        self._consume(TokenType.SEMICOLON, "Expected ';' after do-while statement")
        return DoWhileStmt(body=body, cond=cond, line=tok.line, column=tok.column)

    def _parse_return_stmt(self) -> ReturnStmt:
        tok = self._consume(TokenType.WAPIS, "Expected 'wapis'")
        val: Optional[ASTNode] = None
        if not self._match(TokenType.SEMICOLON):
            val = self._parse_expr()
        self._consume(TokenType.SEMICOLON, "Expected ';' after return")
        return ReturnStmt(expr=val, line=tok.line, column=tok.column)

    def _parse_print_stmt(self) -> PrintStmt:
        tok = self._consume(TokenType.LIKHO, "Expected 'likho'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'likho'")
        args: List[ASTNode] = []
        if not self._match(TokenType.RPAREN):
            args.append(self._parse_expr())
            while self._match(TokenType.COMMA):
                self._advance()
                args.append(self._parse_expr())
        self._consume(TokenType.RPAREN, "Expected ')' after print arguments")
        self._consume(TokenType.SEMICOLON, "Expected ';' after 'likho' statement")
        return PrintStmt(args=args, line=tok.line, column=tok.column)

    def _parse_input_stmt(self) -> InputStmt:
        tok = self._consume(TokenType.PUCHO, "Expected 'pucho'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'pucho'")
        target = self._parse_lvalue()
        self._consume(TokenType.RPAREN, "Expected ')' after input target")
        self._consume(TokenType.SEMICOLON, "Expected ';' after 'pucho' statement")
        return InputStmt(target=target, line=tok.line, column=tok.column)

    def _parse_expr_stmt(self) -> ExprStmt:
        expr = self._parse_expr()
        self._consume(TokenType.SEMICOLON, "Expected ';' after expression")
        return ExprStmt(expr=expr, line=expr.line, column=expr.column)

    # --------------------------------------------------------------------------
    # 5. Expressions (Precedence Stratified, Left-Associative)
    # --------------------------------------------------------------------------

    def _parse_expr(self) -> ASTNode:
        return self._parse_logical_or()

    def _parse_logical_or(self) -> ASTNode:
        expr = self._parse_logical_and()
        while self._match(TokenType.YA):
            op_tok = self._advance()
            right = self._parse_logical_and()
            expr = BinaryExpr(left=expr, op="ya", right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_logical_and(self) -> ASTNode:
        expr = self._parse_equality()
        while self._match(TokenType.AUR):
            op_tok = self._advance()
            right = self._parse_equality()
            expr = BinaryExpr(left=expr, op="aur", right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_equality(self) -> ASTNode:
        expr = self._parse_relational()
        while self._match(TokenType.EQ_EQ, TokenType.NOT_EQ):
            op_tok = self._advance()
            right = self._parse_relational()
            expr = BinaryExpr(left=expr, op=op_tok.lexeme, right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_relational(self) -> ASTNode:
        expr = self._parse_additive()
        while self._match(TokenType.LESS, TokenType.LESS_EQ, TokenType.GREATER, TokenType.GREATER_EQ):
            op_tok = self._advance()
            right = self._parse_additive()
            expr = BinaryExpr(left=expr, op=op_tok.lexeme, right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_additive(self) -> ASTNode:
        expr = self._parse_multiplicative()
        while self._match(TokenType.PLUS, TokenType.MINUS):
            op_tok = self._advance()
            right = self._parse_multiplicative()
            expr = BinaryExpr(left=expr, op=op_tok.lexeme, right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_multiplicative(self) -> ASTNode:
        expr = self._parse_unary()
        while self._match(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT):
            op_tok = self._advance()
            right = self._parse_unary()
            expr = BinaryExpr(left=expr, op=op_tok.lexeme, right=right, line=op_tok.line, column=op_tok.column)
        return expr

    def _parse_unary(self) -> ASTNode:
        tok = self._curr()
        if self._match(TokenType.ULTA, TokenType.MINUS, TokenType.PLUS):
            op_tok = self._advance()
            operand = self._parse_unary()
            return UnaryExpr(op=op_tok.lexeme, operand=operand, line=op_tok.line, column=op_tok.column)

        # Check for explicit type cast: poora(x), asharia(x), etc.
        if any(self._match(t) for t in PRIMITIVE_TYPES) and self._peek().type == TokenType.LPAREN:
            cast_type_tok = self._advance()
            self._consume(TokenType.LPAREN, "Expected '(' in cast")
            inner_expr = self._parse_expr()
            self._consume(TokenType.RPAREN, "Expected ')' after cast expression")
            return CastExpr(
                target_type=cast_type_tok.lexeme,
                expr=inner_expr,
                line=cast_type_tok.line,
                column=cast_type_tok.column,
            )

        return self._parse_postfix()

    def _parse_postfix(self) -> ASTNode:
        expr = self._parse_primary()

        while True:
            if self._match(TokenType.LBRACKET):
                self._advance()
                idx_expr = self._parse_expr()
                self._consume(TokenType.RBRACKET, "Expected ']' after array index")
                if isinstance(expr, Identifier):
                    expr = ArrayAccess(array=expr.name, index=idx_expr, line=expr.line, column=expr.column)
                else:
                    self._error("Array subscript must follow an identifier", self._curr())
                    raise SyntaxError()
            elif self._match(TokenType.LPAREN):
                # Function call
                lparen = self._advance()
                args: List[ASTNode] = []
                if not self._match(TokenType.RPAREN):
                    args.append(self._parse_expr())
                    while self._match(TokenType.COMMA):
                        self._advance()
                        args.append(self._parse_expr())
                self._consume(TokenType.RPAREN, "Expected ')' after argument list")
                if isinstance(expr, Identifier):
                    expr = CallExpr(callee=expr.name, args=args, line=lparen.line, column=lparen.column)
                else:
                    self._error("Function call target must be an identifier", lparen)
                    raise SyntaxError()
            else:
                break

        return expr

    def _parse_primary(self) -> ASTNode:
        tok = self._curr()

        if tok.type == TokenType.INT_LITERAL:
            self._advance()
            return IntLiteral(value=int(tok.lexeme), line=tok.line, column=tok.column)

        if tok.type == TokenType.FLOAT_LITERAL:
            self._advance()
            return FloatLiteral(value=float(tok.lexeme), line=tok.line, column=tok.column)

        if tok.type == TokenType.CHAR_LITERAL:
            self._advance()
            return CharLiteral(value=tok.literal or "", line=tok.line, column=tok.column)

        if tok.type == TokenType.STRING_LITERAL:
            self._advance()
            return StringLiteral(value=tok.literal or "", line=tok.line, column=tok.column)

        if tok.type == TokenType.SAHI:
            self._advance()
            return BoolLiteral(value=True, line=tok.line, column=tok.column)

        if tok.type == TokenType.GHALAT:
            self._advance()
            return BoolLiteral(value=False, line=tok.line, column=tok.column)

        if tok.type == TokenType.IDENTIFIER:
            self._advance()
            return Identifier(name=tok.lexeme, line=tok.line, column=tok.column)

        if tok.type == TokenType.LPAREN:
            self._advance()
            expr = self._parse_expr()
            self._consume(TokenType.RPAREN, "Expected ')' matching '('")
            return expr

        self._error(f"Unexpected token '{tok.lexeme}' in expression", tok)
        raise SyntaxError()
