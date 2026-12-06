"""Table-Driven DFA Engine and Concrete Automata for Zubaan.

Compiler Construction Concept:
A Deterministic Finite Automaton (DFA) is defined as M = (Q, Σ, δ, q0, F).
In a table-driven lexical analyzer, the transition function δ: Q × Σ -> Q
is stored in a 2D transition table. The driver simulates state transitions
character-by-character, implementing the maximal-munch (longest match) rule
to tokenize source text.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from zubaan.lexer.tokens import TokenType, KEYWORDS


@dataclass
class DFATransition:
    """Represents an edge in a DFA transition graph."""
    from_state: int
    to_state: int
    label: str


@dataclass
class TableDrivenDFA:
    """Generic Table-Driven Deterministic Finite Automaton.

    Attributes:
        name: Descriptive name of the DFA.
        start_state: The initial state q0.
        accepting_states: Mapping of accepting state -> token type/category.
        transitions: Dict mapping (state, symbol_class) -> next_state.
        state_names: Optional human-readable names for states.
        description: Compiler theory description.
    """
    name: str
    start_state: int
    accepting_states: Dict[int, Any]
    transitions: Dict[Tuple[int, str], int] = field(default_factory=dict)
    state_names: Dict[int, str] = field(default_factory=dict)
    description: str = ""

    def add_transition(self, from_state: int, symbol: str, to_state: int) -> None:
        """Add a transition rule: δ(from_state, symbol) = to_state."""
        self.transitions[(from_state, symbol)] = to_state

    def next_state(self, current_state: int, symbol: str) -> int:
        """Query transition table. Returns -1 if no transition exists (dead state)."""
        return self.transitions.get((current_state, symbol), -1)

    def is_accepting(self, state: int) -> bool:
        """Check whether state belongs to accepting set F."""
        return state in self.accepting_states

    def get_token_type(self, state: int) -> Optional[Any]:
        """Retrieve token category associated with accepting state."""
        return self.accepting_states.get(state)

    def to_mermaid(self) -> str:
        """Render this DFA as a Mermaid state diagram."""
        lines = [
            f"---",
            f"title: DFA - {self.name}",
            f"---",
            f"stateDiagram-v2",
            f"    [*] --> S{self.start_state}",
        ]

        # Group transitions by (from_state, to_state) for clean labels
        grouped_edges: Dict[Tuple[int, int], List[str]] = {}
        for (u, sym), v in self.transitions.items():
            if v == -1:
                continue
            pair = (u, v)
            if pair not in grouped_edges:
                grouped_edges[pair] = []
            grouped_edges[pair].append(sym)

        for (u, v), symbols in grouped_edges.items():
            label = ", ".join(symbols)
            # Escape quotes/brackets for mermaid
            label = label.replace('"', '\\"').replace("[", "\\[").replace("]", "\\]")
            lines.append(f"    S{u} --> S{v}: {label}")

        for s, token in self.accepting_states.items():
            desc = token.value if isinstance(token, TokenType) else str(token)
            lines.append(f"    S{s} --> [*]: accept ({desc})")

        return "\n".join(lines)


# ==============================================================================
# Factory Functions for Zubaan's 6 Lexical DFAs
# ==============================================================================

def build_identifier_dfa() -> TableDrivenDFA:
    """DFA for Identifiers and Reserved Keywords.

    Regular Expression: [A-Za-z_][A-Za-z0-9_]*
    States:
      0: Start
      1: In Identifier (Accepting)
    """
    dfa = TableDrivenDFA(
        name="Identifiers & Keywords",
        start_state=0,
        accepting_states={1: TokenType.IDENTIFIER},
        description="Recognizes identifiers [A-Za-z_][A-Za-z0-9_]*; keywords are reserved on acceptance.",
        state_names={0: "Start", 1: "Identifier/Keyword"},
    )
    # Transitions from 0
    dfa.add_transition(0, "letter", 1)
    dfa.add_transition(0, "_", 1)

    # Transitions from 1
    dfa.add_transition(1, "letter", 1)
    dfa.add_transition(1, "digit", 1)
    dfa.add_transition(1, "_", 1)
    return dfa


def build_number_dfa() -> TableDrivenDFA:
    """DFA for Integer and Floating-Point Numeric Literals.

    Regular Expressions:
      Integer: [0-9]+
      Float:   [0-9]+.[0-9]+
    States:
      0: Start
      1: In Integer (Accepting INT_LITERAL)
      2: Decimal Point Seen (Non-accepting; requires subsequent digits)
      3: In Fractional Part (Accepting FLOAT_LITERAL)
    """
    dfa = TableDrivenDFA(
        name="Integers & Floats",
        start_state=0,
        accepting_states={
            1: TokenType.INT_LITERAL,
            3: TokenType.FLOAT_LITERAL,
        },
        description="Recognizes integers [0-9]+ and floats [0-9]+.[0-9]+.",
        state_names={
            0: "Start",
            1: "Integer",
            2: "DecimalPoint",
            3: "Float",
        },
    )
    dfa.add_transition(0, "digit", 1)
    dfa.add_transition(1, "digit", 1)
    dfa.add_transition(1, ".", 2)
    dfa.add_transition(2, "digit", 3)
    dfa.add_transition(3, "digit", 3)
    return dfa


def build_string_dfa() -> TableDrivenDFA:
    r"""DFA for String Literals with Escape Sequences.

    Regular Expression: " ([^"\\\n\r] | \\ [nrt\\'"0])* "
    States:
      0: Start
      1: Inside String
      2: Escape Prefix (\)
      3: String Complete (Accepting STRING_LITERAL)
    """
    dfa = TableDrivenDFA(
        name="String Literals",
        start_state=0,
        accepting_states={3: TokenType.STRING_LITERAL},
        description='Recognizes double-quoted strings with escape sequences "\\n", "\\t", "\\"", etc.',
        state_names={
            0: "Start",
            1: "InString",
            2: "Escape",
            3: "Complete",
        },
    )
    dfa.add_transition(0, '"', 1)
    dfa.add_transition(1, "char", 1)
    dfa.add_transition(1, "\\", 2)
    dfa.add_transition(2, "esc_char", 1)
    dfa.add_transition(1, '"', 3)
    return dfa


def build_char_dfa() -> TableDrivenDFA:
    r"""DFA for Character Literals with Escape Sequences.

    Regular Expression: ' ([^'\\\n\r] | \\ [nrt\\'"0]) '
    States:
      0: Start
      1: Single Quote Seen
      2: Single Character In Char
      3: Escape Prefix (\)
      4: Char Complete (Accepting CHAR_LITERAL)
    """
    dfa = TableDrivenDFA(
        name="Character Literals",
        start_state=0,
        accepting_states={4: TokenType.CHAR_LITERAL},
        description="Recognizes single-quoted character constants including escape codes.",
        state_names={
            0: "Start",
            1: "OpenQuote",
            2: "CharContent",
            3: "Escape",
            4: "Complete",
        },
    )
    dfa.add_transition(0, "'", 1)
    dfa.add_transition(1, "char", 2)
    dfa.add_transition(1, "\\", 3)
    dfa.add_transition(3, "esc_char", 2)
    dfa.add_transition(2, "'", 4)
    return dfa


def build_operator_dfa() -> TableDrivenDFA:
    """DFA for Multi-character and Single-character Operators & Delimiters.

    States:
      0: Start
      1: '+' -> '+' (PLUS) or '+=' (PLUS_ASSIGN)
      2: '-' -> '-' (MINUS), '-=' (MINUS_ASSIGN), or '->' (ARROW)
      3: '*' -> '*' (STAR) or '*=' (STAR_ASSIGN)
      4: '/' -> '/' (SLASH) or '/=' (SLASH_ASSIGN)
      5: '=' -> '=' (ASSIGN) or '==' (EQ_EQ)
      6: '!' -> '!=' (NOT_EQ)
      7: '<' -> '<' (LESS) or '<=' (LESS_EQ)
      8: '>' -> '>' (GREATER) or '>=' (GREATER_EQ)
      ...
    """
    accepting = {
        10: TokenType.PLUS,
        11: TokenType.PLUS_ASSIGN,
        20: TokenType.MINUS,
        21: TokenType.MINUS_ASSIGN,
        22: TokenType.ARROW,
        30: TokenType.STAR,
        31: TokenType.STAR_ASSIGN,
        40: TokenType.SLASH,
        41: TokenType.SLASH_ASSIGN,
        50: TokenType.PERCENT,
        60: TokenType.ASSIGN,
        61: TokenType.EQ_EQ,
        71: TokenType.NOT_EQ,
        80: TokenType.LESS,
        81: TokenType.LESS_EQ,
        90: TokenType.GREATER,
        91: TokenType.GREATER_EQ,
        100: TokenType.LPAREN,
        101: TokenType.RPAREN,
        102: TokenType.LBRACE,
        103: TokenType.RBRACE,
        104: TokenType.LBRACKET,
        105: TokenType.RBRACKET,
        106: TokenType.SEMICOLON,
        107: TokenType.COLON,
        108: TokenType.COMMA,
    }

    dfa = TableDrivenDFA(
        name="Operators & Delimiters",
        start_state=0,
        accepting_states=accepting,
        description="Recognizes arithmetic, relational, assignment operators and punctuation.",
    )

    # '+' and '+='
    dfa.add_transition(0, "+", 10)
    dfa.add_transition(10, "=", 11)

    # '-' and '-=' and '->'
    dfa.add_transition(0, "-", 20)
    dfa.add_transition(20, "=", 21)
    dfa.add_transition(20, ">", 22)

    # '*' and '*='
    dfa.add_transition(0, "*", 30)
    dfa.add_transition(30, "=", 31)

    # '/' and '/='
    dfa.add_transition(0, "/", 40)
    dfa.add_transition(40, "=", 41)

    # '%'
    dfa.add_transition(0, "%", 50)

    # '=' and '=='
    dfa.add_transition(0, "=", 60)
    dfa.add_transition(60, "=", 61)

    # '!' -> '!='
    dfa.add_transition(0, "!", 70)
    dfa.add_transition(70, "=", 71)

    # '<' and '<='
    dfa.add_transition(0, "<", 80)
    dfa.add_transition(80, "=", 81)

    # '>' and '>='
    dfa.add_transition(0, ">", 90)
    dfa.add_transition(90, "=", 91)

    # Single character delimiters
    dfa.add_transition(0, "(", 100)
    dfa.add_transition(0, ")", 101)
    dfa.add_transition(0, "{", 102)
    dfa.add_transition(0, "}", 103)
    dfa.add_transition(0, "[", 104)
    dfa.add_transition(0, "]", 105)
    dfa.add_transition(0, ";", 106)
    dfa.add_transition(0, ":", 107)
    dfa.add_transition(0, ",", 108)

    return dfa


def build_comment_dfa() -> TableDrivenDFA:
    """DFA for Line (#) and Block (#* ... *#) Comments.

    States:
      0: Start
      1: '#' Seen
      2: Inside Block Comment
      3: '*' Inside Block Comment
      4: Block Comment Complete (Accepting)
      5: Inside Line Comment
      6: Line Comment Complete (Accepting)
    """
    dfa = TableDrivenDFA(
        name="Comments",
        start_state=0,
        accepting_states={
            4: "BLOCK_COMMENT",
            6: "LINE_COMMENT",
        },
        description="Recognizes line comments (# ... \\n) and block comments (#* ... *#).",
        state_names={
            0: "Start",
            1: "HashSeen",
            2: "InBlockComment",
            3: "StarInBlock",
            4: "BlockComplete",
            5: "InLineComment",
            6: "LineComplete",
        },
    )
    dfa.add_transition(0, "#", 1)
    # From 1, if '*' -> Block comment
    dfa.add_transition(1, "*", 2)
    # From 1, if not '*' -> Line comment
    dfa.add_transition(1, "other", 5)

    # Line comment: any char except newline loops in 5, newline reaches 6
    dfa.add_transition(5, "non_newline", 5)
    dfa.add_transition(5, "\n", 6)

    # Block comment: any char except '*' loops in 2
    dfa.add_transition(2, "non_star", 2)
    dfa.add_transition(2, "*", 3)
    dfa.add_transition(3, "non_hash_non_star", 2)
    dfa.add_transition(3, "*", 3)
    dfa.add_transition(3, "#", 4)
    return dfa
