"""Shift-Reduce Parsing Engine and Stack Trace Driver.

Compiler Construction Concept:
A shift-reduce parser is a bottom-up parser that shifts input tokens onto a stack
until a reduction handle (the right side of a production) is atop the stack, then
reduces it to the production's non-terminal head. It continues until the stack holds
only the start symbol and input is empty (Accept).
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple

from zubaan.theory.first_follow import END_MARKER
from zubaan.theory.grammar import Grammar, Production


class ShiftReduceParser:
    """Executes step-by-step shift-reduce parsing using an LR ACTION/GOTO table."""

    def __init__(
        self,
        grammar: Grammar,
        action_table: Dict[Tuple[int, str], List[str]],
        goto_table: Dict[Tuple[int, str], int],
    ):
        self.grammar = grammar
        self.action_table = action_table
        self.goto_table = goto_table

    def parse(self, input_tokens: List[str]) -> Tuple[bool, List[Tuple[int, str, str, str]]]:
        """Execute step-by-step shift-reduce parse.

        Returns (success: bool, trace: List[(step, stack_repr, input_repr, action_repr)]).
        """
        tokens = list(input_tokens)
        if not tokens or tokens[-1] != END_MARKER:
            tokens.append(END_MARKER)

        # Stack holds alternating [state_0, symbol_1, state_1, symbol_2, ...]
        # Here we track: state_stack = [0], symbol_stack = []
        state_stack: List[int] = [0]
        symbol_stack: List[str] = []

        ip = 0
        step = 1
        trace: List[Tuple[int, str, str, str]] = []

        while True:
            curr_state = state_stack[-1]
            a = tokens[ip]

            stack_repr = " ".join(f"{s} {sym}" for s, sym in zip(state_stack[:-1], symbol_stack))
            stack_repr = f"({curr_state})" if not stack_repr else f"{stack_repr} ({curr_state})"
            input_repr = " ".join(tokens[ip:])

            actions = self.action_table.get((curr_state, a), [])
            if not actions:
                trace.append((step, stack_repr, input_repr, f"Error: No action for State {curr_state} on '{a}'"))
                return False, trace

            # Take the first action (or report conflict)
            action = actions[0]

            if action.startswith("s"):
                # Shift
                next_state = int(action[1:])
                trace.append((step, stack_repr, input_repr, f"Shift '{a}' -> State {next_state}"))
                symbol_stack.append(a)
                state_stack.append(next_state)
                ip += 1
                step += 1

            elif action.startswith("r"):
                # Reduce by production r_k
                prod_idx = int(action[1:])
                prod = self.grammar.productions[prod_idx]
                k = len(prod.body) if prod.body and prod.body != ("ε",) else 0

                trace.append((step, stack_repr, input_repr, f"Reduce by {prod}"))

                # Pop k symbols and states
                for _ in range(k):
                    symbol_stack.pop()
                    state_stack.pop()

                top_state = state_stack[-1]
                goto_state = self.goto_table.get((top_state, prod.head))
                if goto_state is None:
                    trace.append((step + 1, stack_repr, input_repr, f"Error: No GOTO[{top_state}, {prod.head}]"))
                    return False, trace

                symbol_stack.append(prod.head)
                state_stack.append(goto_state)
                step += 1

            elif action == "acc":
                trace.append((step, stack_repr, input_repr, "Accept"))
                return True, trace
            else:
                trace.append((step, stack_repr, input_repr, f"Error: Unknown action '{action}'"))
                return False, trace

    def format_trace(self, trace: List[Tuple[int, str, str, str]]) -> str:
        headers = ("Step", "Stack State", "Input", "Action")
        rows = [(str(s), st, inp, act) for s, st, inp, act in trace]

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
