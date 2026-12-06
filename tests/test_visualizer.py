"""Tests for Phase 8: JSON Exporter and Visualizer Web UI Integration.

Compiler Construction Concept:
Integration and Regression Testing for Compiler State Serialization:
Ensures that all intermediate structures across every compilation phase
(Tokens, AST, Symbol Table, TAC, CFG, Optimization passes, Assembly, RegAlloc, and VM trace)
are faithfully extracted, structured, and serialized into standard JSON.
"""

import json
from pathlib import Path
import pytest

from zubaan.cli import main
from zubaan.exporter import export_compiler_state, write_compiler_state_json
from zubaan.lexer.lexer import Lexer
from zubaan.parser.recursive_descent import Parser
from zubaan.semantic.type_checker import TypeChecker
from zubaan.ir.tac_generator import TACGenerator
from zubaan.optimizer.optimizer import OptimizerPipeline
from zubaan.codegen.codegen import CodeGenerator


VALID_FILES = sorted(Path("tests/valid").glob("*.zbn"))


def test_visualizer_assets_exist():
    """Verify all visualizer web assets exist and are non-empty."""
    vis_dir = Path("visualizer")
    assert (vis_dir / "index.html").is_file()
    assert (vis_dir / "style.css").is_file()
    assert (vis_dir / "app.js").is_file()
    assert (vis_dir / "samples.js").is_file()

    assert (vis_dir / "index.html").stat().st_size > 1000
    assert (vis_dir / "style.css").stat().st_size > 1000
    assert (vis_dir / "app.js").stat().st_size > 1000
    assert (vis_dir / "samples.js").stat().st_size > 10000


def test_exporter_complete_schema_on_reference_program(tmp_path):
    """Test full pipeline export on reference.zbn and verify JSON schema."""
    ref_path = Path("examples/reference.zbn")
    source_text = ref_path.read_text(encoding="utf-8")

    lexer = Lexer(source_text)
    tokens, l_errs = lexer.tokenize()
    assert not l_errs

    parser = Parser(tokens, source_text=source_text)
    ast_root, p_errs = parser.parse()
    assert not p_errs
    assert ast_root is not None

    checker = TypeChecker(source_text=source_text)
    sym_table, s_errs = checker.check(ast_root)
    assert not s_errs
    assert sym_table is not None

    tac_gen = TACGenerator()
    tac_prog = tac_gen.generate(ast_root)

    optimizer = OptimizerPipeline()
    opt_result = optimizer.optimize(tac_prog)

    codegen = CodeGenerator()
    target_instructions = codegen.generate(opt_result.optimized_program)

    state = export_compiler_state(
        source_path=str(ref_path),
        source_text=source_text,
        tokens=tokens,
        ast_root=ast_root,
        sym_table=sym_table,
        initial_tac=tac_prog,
        opt_result=opt_result,
        target_instructions=target_instructions,
        codegen=codegen,
        sample_input="1\n",
    )

    # 1. Metadata
    assert "metadata" in state
    assert state["metadata"]["compiler"] == "Zubaan Compiler v1.0"
    assert state["metadata"]["source_filename"] == "reference.zbn"
    assert state["metadata"]["lines_of_code"] == 22

    # 2. Source
    assert "source" in state
    assert len(state["source"]["lines"]) == 22

    # 3. Tokens
    assert "tokens" in state
    assert state["tokens"]["count"] == len(tokens)
    assert len(state["tokens"]["token_list"]) == len(tokens)
    first_tok = state["tokens"]["token_list"][0]
    assert "type" in first_tok
    assert "category" in first_tok
    assert first_tok["category"] == "Keyword"

    # 4. AST
    assert "ast" in state
    assert state["ast"]["root"]["node_type"] == "Program"
    assert "pretty_str" in state["ast"]

    # 5. Symbol Table
    assert "symbol_table" in state
    assert len(state["symbol_table"]["scopes"]) >= 4
    assert len(state["symbol_table"]["all_symbols"]) > 0

    # 6. TAC & CFG
    assert "tac" in state
    assert state["tac"]["instruction_count"] == len(tac_prog.instructions)
    assert "cfg" in state["tac"]
    assert "shuru" in state["tac"]["cfg"]
    assert "jama" in state["tac"]["cfg"]
    assert len(state["tac"]["cfg"]["shuru"]["loops"]) > 0

    # 7. Optimizations
    assert "optimizations" in state
    assert state["optimizations"]["initial_count"] == len(tac_prog.instructions)
    assert state["optimizations"]["final_count"] == len(opt_result.optimized_program.instructions)
    assert state["optimizations"]["instructions_removed"] > 0
    assert len(state["optimizations"]["reports"]) > 0

    # 8. Assembly & RegAlloc
    assert "assembly" in state
    assert state["assembly"]["instruction_count"] == len(target_instructions)
    assert state["assembly"]["total_cycles"] > 0
    assert "shuru" in state["assembly"]["register_allocations"]
    assert "jama" in state["assembly"]["register_allocations"]

    # 9. VM Simulation
    assert "vm_simulation" in state
    assert state["vm_simulation"]["total_steps"] > 0
    assert "Total: 66" in state["vm_simulation"]["stdout"]
    assert "One" in state["vm_simulation"]["stdout"]
    assert len(state["vm_simulation"]["steps"]) > 0

    # 10. File Writing and JSON Validity
    out_file = tmp_path / "exported.json"
    write_compiler_state_json(state, str(out_file))
    assert out_file.is_file()

    with out_file.open("r", encoding="utf-8") as f:
        reloaded = json.load(f)
    assert reloaded["metadata"]["source_filename"] == "reference.zbn"


def test_cli_export_json_flag(tmp_path):
    """Test CLI invocation with --export-json produces expected output file."""
    out_json = tmp_path / "cli_out.json"
    exit_code = main(["examples/reference.zbn", "--export-json", str(out_json)])
    assert exit_code == 0
    assert out_json.is_file()

    with out_json.open("r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["metadata"]["source_filename"] == "reference.zbn"
    assert data["tokens"]["count"] > 100


@pytest.mark.parametrize("valid_file", VALID_FILES)
def test_export_all_catalog_valid_programs(valid_file, tmp_path):
    """Ensure every catalog valid program exports to valid, parsable JSON without errors."""
    out_json = tmp_path / f"{valid_file.stem}.json"
    exit_code = main([str(valid_file), "--export-json", str(out_json)])
    assert exit_code == 0
    assert out_json.is_file()

    with out_json.open("r", encoding="utf-8") as f:
        data = json.load(f)

    assert "metadata" in data
    assert "tokens" in data
    assert "ast" in data
    assert "symbol_table" in data
    assert "tac" in data
    assert "optimizations" in data
    assert "assembly" in data
    assert "vm_simulation" in data
