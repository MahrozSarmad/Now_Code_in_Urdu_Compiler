"""Command-Line Interface for the Zubaan Parsing Theory Engine.

Usage:
    python -m zubaan.theory <grammar.txt> [--first-follow] [--ll1] [--lr0]
                                          [--slr] [--clr] [--lalr] [--op-prec]
                                          [--compare-states] [--parse "id + id * id"]
"""

from __future__ import annotations
import argparse
import sys
from pathlib import Path

from zubaan.theory.ambiguity import (
    GRAMMAR_EXPRESSION_LEFT_RECURSIVE,
    GRAMMAR_LR0_CONFLICT_SLR_SOLVES,
    GRAMMAR_SLR_CONFLICT_LALR_SOLVES,
    eliminate_direct_left_recursion,
    format_state_count_comparison,
    left_factor,
)
from zubaan.theory.clr import CLRParser
from zubaan.theory.first_follow import FirstFollow
from zubaan.theory.grammar import parse_bnf_file, parse_bnf_text
from zubaan.theory.lalr import LALRParser
from zubaan.theory.ll1 import LL1Parser
from zubaan.theory.lr0 import LR0Parser
from zubaan.theory.operator_precedence import OperatorPrecedenceParser
from zubaan.theory.shift_reduce import ShiftReduceParser
from zubaan.theory.slr import SLRParser


def tokenize_input_string(inp: str, terminals: set[str] | None = None) -> list[str]:
    """Tokenize an input test string, matching grammar terminal conventions."""
    terms = terminals or set()
    raw_tokens: list[str] = []
    i = 0
    n = len(inp)
    while i < n:
        if inp[i].isspace():
            i += 1
            continue
        # Identifier or number
        if inp[i].isalnum() or inp[i] == "_":
            j = i
            while j < n and (inp[j].isalnum() or inp[j] == "_"):
                j += 1
            raw_tokens.append(inp[i:j])
            i = j
        elif inp.startswith("==", i) or inp.startswith("!=", i) or inp.startswith("<=", i) or inp.startswith(">=", i):
            raw_tokens.append(inp[i : i + 2])
            i += 2
        else:
            raw_tokens.append(inp[i])
            i += 1

    # Normalize against grammar terminals (handling quotes like '"id"' vs 'id')
    normalized: list[str] = []
    for t in raw_tokens:
        if t in terms:
            normalized.append(t)
        elif f'"{t}"' in terms:
            normalized.append(f'"{t}"')
        elif f"'{t}'" in terms:
            normalized.append(f"'{t}'")
        else:
            normalized.append(t)
    return normalized


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="zubaan.theory",
        description="Zubaan Parsing Theory & Formal Language Construction Engine",
    )
    parser.add_argument("grammar", nargs="?", help="Path to BNF grammar file")
    parser.add_argument("--first-follow", action="store_true", help="Print FIRST and FOLLOW sets table")
    parser.add_argument("--ll1", action="store_true", help="Build and display LL(1) parsing table")
    parser.add_argument("--lr0", action="store_true", help="Build and display LR(0) automaton & parsing table")
    parser.add_argument("--slr", action="store_true", help="Build and display SLR(1) parsing table")
    parser.add_argument("--clr", action="store_true", help="Build and display Canonical LR(1) table")
    parser.add_argument("--lalr", action="store_true", help="Build and display LALR(1) parsing table")
    parser.add_argument("--op-prec", action="store_true", help="Build and display Operator-Precedence table")
    parser.add_argument("--compare-states", action="store_true", help="Compare LR(0)/SLR/LALR/CLR state counts")
    parser.add_argument("--parse", metavar="INPUT", help="Parse input string and print step-by-step trace")

    args = parser.parse_args(argv)

    # Load grammar
    if args.grammar:
        p = Path(args.grammar)
        if not p.exists():
            sys.stderr.write(f"Error: Grammar file '{args.grammar}' not found.\n")
            return 1
        grammar = parse_bnf_file(p)
    else:
        # Default to standard expression grammar
        grammar = parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)

    any_action = any([
        args.first_follow, args.ll1, args.lr0, args.slr,
        args.clr, args.lalr, args.op_prec, args.compare_states, args.parse
    ])

    if not any_action or args.first_follow:
        print("\n=== FIRST and FOLLOW Sets ===")
        ff = FirstFollow(grammar)
        print(ff.format_table())

    if args.ll1:
        print("\n=== LL(1) Parsing Table ===")
        # Note: If grammar is left-recursive, show left-recursion elimination
        ll1 = LL1Parser(grammar)
        print(ll1.format_table())
        if ll1.conflicts:
            print("\nConflicts detected (Grammar is NOT LL(1)):")
            for c in ll1.conflicts:
                print("  *", c)
            print("\nEliminating direct left recursion for predictive LL(1) parse...")
            elim_g = eliminate_direct_left_recursion(grammar)
            ll1_elim = LL1Parser(elim_g)
            print("\n=== Rewritten Grammar (Left-Recursion Free) ===")
            for prod in elim_g.productions:
                print("  ", prod)
            print("\n=== Rewritten LL(1) Parsing Table ===")
            print(ll1_elim.format_table())
            ll1 = ll1_elim

        if args.parse:
            tokens = tokenize_input_string(args.parse, ll1.grammar.terminals)
            print(f"\n--- LL(1) Parse Trace for: '{args.parse}' ---")
            ok, trace = ll1.parse(tokens)
            print(ll1.format_trace(trace))
            print("Parse Result:", "ACCEPTED" if ok else "REJECTED")

    if args.lr0:
        print("\n=== LR(0) Parsing Table & Automaton ===")
        lr0 = LR0Parser(grammar)
        print(f"Total LR(0) States: {len(lr0.states)}")
        print(lr0.format_table())
        if lr0.conflicts:
            print("\nLR(0) Conflicts:")
            for c in lr0.conflicts:
                print("  *", c)
        else:
            print("\nGrammar is LR(0) (0 conflicts).")

    if args.slr:
        print("\n=== SLR(1) Parsing Table ===")
        slr = SLRParser(grammar)
        print(f"Total SLR(1) States: {len(slr.states)}")
        print(slr.format_table())
        if slr.conflicts:
            print("\nSLR(1) Conflicts:")
            for c in slr.conflicts:
                print("  *", c)
        else:
            print("\nGrammar is SLR(1) (0 conflicts).")

        if args.parse and not slr.conflicts:
            tokens = tokenize_input_string(args.parse, slr.grammar.terminals)
            sr = ShiftReduceParser(grammar, slr.action_table, slr.goto_table)
            print(f"\n--- SLR(1) Shift-Reduce Trace for: '{args.parse}' ---")
            ok, trace = sr.parse(tokens)
            print(sr.format_trace(trace))
            print("Parse Result:", "ACCEPTED" if ok else "REJECTED")

    if args.clr:
        print("\n=== Canonical LR(1) Parsing Table ===")
        clr = CLRParser(grammar)
        print(f"Total CLR(1) States: {len(clr.states)}")
        print(clr.format_table())
        if clr.conflicts:
            print("\nCLR(1) Conflicts:")
            for c in clr.conflicts:
                print("  *", c)
        else:
            print("\nGrammar is CLR(1) (0 conflicts).")

    if args.lalr:
        print("\n=== LALR(1) Parsing Table ===")
        lalr = LALRParser(grammar)
        print(f"Total LALR(1) States: {len(lalr.states)}")
        print(lalr.format_table())
        if lalr.conflicts:
            print("\nLALR(1) Conflicts:")
            for c in lalr.conflicts:
                print("  *", c)
        else:
            print("\nGrammar is LALR(1) (0 conflicts).")

    if args.op_prec:
        print("\n=== Operator-Precedence Relation Matrix ===")
        op = OperatorPrecedenceParser()
        print(op.format_table())
        if args.parse:
            tokens = tokenize_input_string(args.parse)
            print(f"\n--- Operator-Precedence Trace for: '{args.parse}' ---")
            ok, trace = op.parse(tokens)
            print(op.format_trace(trace))
            print("Parse Result:", "ACCEPTED" if ok else "REJECTED")

    if args.compare_states:
        print("\n=== State Count Comparison across Parser Classes ===")
        benchmarks = [
            ("Expression Grammar", parse_bnf_text(GRAMMAR_EXPRESSION_LEFT_RECURSIVE)),
            ("LR(0) Fail / SLR Pass", parse_bnf_text(GRAMMAR_LR0_CONFLICT_SLR_SOLVES)),
            ("SLR Fail / LALR Pass", parse_bnf_text(GRAMMAR_SLR_CONFLICT_LALR_SOLVES)),
        ]
        print(format_state_count_comparison(benchmarks))

    return 0


if __name__ == "__main__":
    sys.exit(main())
