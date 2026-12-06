"""Unified Command-Line Interface (CLI) driver for the Zubaan compiler.

Usage:
    python -m zubaan.cli file.zbn [--tokens] [--ast] [--sym] [--tac]
                                  [--opt] [--show-opt] [--asm] [--run]
                                  [--export-json out.json]

Compiler Construction Concept:
The compiler driver orchestrates the sequential execution of all compiler
passes, manages diagnostic outputs, and handles phase-specific reporting flags.
"""

from __future__ import annotations
import argparse
import sys
from pathlib import Path

from zubaan.lexer.lexer import Lexer, format_tokens_table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="zubaan",
        description="Zubaan Language Compiler & Academic Construction Toolkit",
    )
    parser.add_argument("file", help="Path to the Zubaan source file (.zbn)")
    parser.add_argument(
        "--tokens",
        action="store_true",
        help="Print the lexical token table (type, lexeme, line, column)",
    )
    parser.add_argument("--ast", action="store_true", help="Print the Abstract Syntax Tree")
    parser.add_argument("--sym", action="store_true", help="Print the Symbol Table")
    parser.add_argument("--tac", action="store_true", help="Print Three-Address Code (IR)")
    parser.add_argument("--opt", action="store_true", help="Run TAC optimization passes")
    parser.add_argument("--show-opt", action="store_true", help="Show before/after optimization diffs")
    parser.add_argument("--asm", action="store_true", help="Print generated target assembly instructions")
    parser.add_argument("--run", action="store_true", help="Execute generated code on the Zubaan VM")
    parser.add_argument("--trace", action="store_true", help="Print execution trace of VM registers per cycle")
    parser.add_argument("--export-json", metavar="OUT_FILE", help="Export full compiler state to JSON")

    args = parser.parse_args(argv)

    src_path = Path(args.file)
    if not src_path.exists():
        sys.stderr.write(f"Error: Source file '{args.file}' not found.\n")
        return 1

    source_text = src_path.read_text(encoding="utf-8")

    # --- Phase 2: Lexical Analysis ---
    lexer = Lexer(source_text)
    tokens, lex_errors = lexer.tokenize()

    if lex_errors:
        sys.stderr.write(f"\n--- Lexical Errors Encountered ({len(lex_errors)}) ---\n")
        for err in lex_errors:
            sys.stderr.write(err.format_diagnostic(source_text) + "\n\n")
        return 1

    if args.tokens:
        print(f"\n--- Lexical Token Stream: {src_path.name} ({len(tokens)} tokens) ---")
        print(format_tokens_table(tokens))

    # --- Phase 3a: Syntax Analysis ---
    from zubaan.parser.recursive_descent import Parser
    parser_obj = Parser(tokens, source_text=source_text)
    ast_root, syntax_errors = parser_obj.parse()

    if syntax_errors:
        sys.stderr.write(f"\n--- Syntax Errors Encountered ({len(syntax_errors)}) ---\n")
        for err in syntax_errors:
            sys.stderr.write(err.format_diagnostic(source_text) + "\n\n")
        return 1

    if args.ast:
        print(f"\n--- Abstract Syntax Tree: {src_path.name} ---")
        if ast_root:
            print(ast_root.pretty_str())

    # --- Phase 4: Semantic Analysis ---
    from zubaan.semantic.type_checker import TypeChecker
    type_checker = TypeChecker(source_text=source_text)
    sym_table, sem_errors = type_checker.check(ast_root)

    if sem_errors:
        sys.stderr.write(f"\n--- Semantic Errors Encountered ({len(sem_errors)}) ---\n")
        for err in sem_errors:
            sys.stderr.write(err.format_diagnostic(source_text) + "\n\n")
        return 1

    if args.sym:
        print(f"\n--- Scoped Symbol Table: {src_path.name} ---")
        print(sym_table.format_table())

    # --- Phase 5: Intermediate Code Generation (TAC) ---
    from zubaan.ir.tac_generator import TACGenerator
    tac_gen = TACGenerator()
    tac_prog = tac_gen.generate(ast_root)

    if args.tac:
        print(f"\n--- Three-Address Code (TAC): {src_path.name} ({len(tac_prog.instructions)} instructions) ---")
        print(tac_prog.format_numbered_tac())

    # --- Phase 6: Code Optimization ---
    from zubaan.optimizer.optimizer import OptimizerPipeline
    pipeline = OptimizerPipeline()
    opt_result = pipeline.optimize(tac_prog)
    final_tac = opt_result.optimized_program

    if args.show_opt:
        print(f"\n--- Optimization Diffs: {src_path.name} ---")
        print(opt_result.format_diffs())
        print(opt_result.format_summary_table())
        print(f"\n--- Optimized Three-Address Code (TAC): {src_path.name} ({len(final_tac.instructions)} instructions) ---")
        print(final_tac.format_numbered_tac())
    elif args.opt:
        print(f"\n--- Optimized Three-Address Code (TAC): {src_path.name} ({len(final_tac.instructions)} instructions) ---")
        print(final_tac.format_numbered_tac())

    # --- Phase 7: Target Code Generation & VM Execution ---
    from zubaan.codegen.codegen import CodeGenerator
    from zubaan.codegen.isa import format_assembly_program
    from zubaan.vm.vm import ZubaanVM

    codegen = CodeGenerator()
    target_instructions = codegen.generate(final_tac)

    if args.asm:
        print(f"\n--- Target Assembly (ISA): {src_path.name} ({len(target_instructions)} instructions) ---")
        print(format_assembly_program(target_instructions))

    if args.export_json:
        from zubaan.exporter import export_compiler_state, write_compiler_state_json
        state = export_compiler_state(
            source_path=str(src_path),
            source_text=source_text,
            tokens=tokens,
            ast_root=ast_root,
            sym_table=sym_table,
            initial_tac=tac_prog,
            opt_result=opt_result,
            target_instructions=target_instructions,
            codegen=codegen,
        )
        write_compiler_state_json(state, args.export_json)
        print(f"Exported full compiler state to '{args.export_json}'")

    if args.run:
        vm = ZubaanVM(target_instructions, trace=args.trace)
        vm.run()

    # If no flags provided, report compilation success
    active_flags = [args.tokens, args.ast, args.sym, args.tac, args.opt, args.show_opt, args.asm, args.run, args.export_json]
    if not any(active_flags):
        print(f"Successfully compiled '{src_path.name}': 0 lexical, 0 syntax, 0 semantic errors. Generated {len(tac_prog.instructions)} TAC instructions, {len(target_instructions)} assembly instructions.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
