"""JSON Exporter serializing the complete Zubaan compiler pipeline state.

Compiler Construction Concept:
Auditing Intermediate Representations (IR) & State Serialization:
Modern production and research compilers (e.g., LLVM, GCC, Roslyn) support
structured intermediate state dumps (JSON/YAML/Graphviz) to enable external
tooling, IDE language servers, graphical debuggers, and pedagogical inspection.
"""

from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from zubaan.lexer.tokens import Token, TokenType, KEYWORDS
from zubaan.parser.ast_nodes import ASTNode
from zubaan.semantic.symbol_table import SymbolTable, Symbol
from zubaan.ir.tac import TACProgram, Quadruple
from zubaan.optimizer.cfg import build_cfg_for_program, CFG
from zubaan.optimizer.optimizer import OptimizerResult
from zubaan.codegen.codegen import CodeGenerator
from zubaan.codegen.isa import Instruction, format_assembly_program
from zubaan.vm.vm import ZubaanVM


def _get_token_category(tok_type: TokenType) -> str:
    """Categorize token type for display and filtering."""
    name = tok_type.name
    if tok_type.value in KEYWORDS or name in {
        "ZUBAAN", "BANAO", "KAAM", "WAPIS", "KHALI",
        "POORA", "ASHARIA", "HARF", "LAFZ", "SACH",
        "SAHI", "GHALAT", "AGAR", "WARNA", "CHUNO",
        "SURAT", "BAAQI", "ROKO", "DOHRAO", "JABTAK",
        "KARO", "LIKHO", "PUCHO", "AUR", "YA", "ULTA",
    }:
        return "Keyword"
    if name == "IDENTIFIER":
        return "Identifier"
    if "LITERAL" in name or name in ("SAHI", "GHALAT"):
        return "Literal"
    if name in {
        "PLUS", "MINUS", "STAR", "SLASH", "PERCENT",
        "ASSIGN", "PLUS_ASSIGN", "MINUS_ASSIGN", "STAR_ASSIGN", "SLASH_ASSIGN",
        "EQ", "NEQ", "LT", "LE", "GT", "GE",
    }:
        return "Operator"
    return "Delimiter"


def serialize_ast_node(node: Any) -> Any:
    """Recursively convert AST nodes into a JSON-serializable dictionary."""
    if isinstance(node, ASTNode):
        data: Dict[str, Any] = {
            "node_type": node.__class__.__name__,
            "line": node.line,
            "column": node.column,
        }
        for k, v in node.__dict__.items():
            if k in ("line", "column"):
                continue
            data[k] = serialize_ast_node(v)
        return data
    elif isinstance(node, (list, tuple)):
        return [serialize_ast_node(item) for item in node]
    elif isinstance(node, dict):
        return {k: serialize_ast_node(v) for k, v in node.items()}
    elif isinstance(node, Enum):
        return node.value
    return node


def _serialize_cfg(cfg_dict: Dict[str, CFG]) -> Dict[str, Any]:
    """Serialize Control Flow Graphs partitioned by function."""
    res: Dict[str, Any] = {}
    for fname, cfg in cfg_dict.items():
        natural_loops = cfg.find_natural_loops()
        res[fname] = {
            "function_name": fname,
            "mermaid": cfg.to_mermaid(),
            "dot": cfg.to_dot(),
            "blocks": [
                {
                    "id": b.id,
                    "name": b.name,
                    "instructions": [str(q) for q in b.instructions],
                    "successors": cfg.successors.get(b.id, []),
                    "predecessors": cfg.predecessors.get(b.id, []),
                    "dominators": sorted(list(cfg.dominators.get(b.id, set()))),
                    "idom": cfg.immediate_dominators.get(b.id),
                }
                for b in cfg.blocks
            ],
            "loops": [
                {
                    "header": loop.header,
                    "tail": loop.tail,
                    "blocks": sorted(list(loop.blocks)),
                }
                for loop in natural_loops
            ],
        }
    return res


def export_compiler_state(
    source_path: str,
    source_text: str,
    tokens: List[Token],
    ast_root: Optional[ASTNode],
    sym_table: Optional[SymbolTable],
    initial_tac: Optional[TACProgram],
    opt_result: Optional[OptimizerResult],
    target_instructions: Optional[List[Instruction]],
    codegen: Optional[CodeGenerator],
    sample_input: str = "1\n",
    max_trace_steps: int = 500,
) -> Dict[str, Any]:
    """Compile and package the complete compiler state into a JSON dictionary."""
    path_obj = Path(source_path)

    # 1. Source Metadata
    data: Dict[str, Any] = {
        "metadata": {
            "compiler": "Zubaan Compiler v1.0",
            "source_filename": path_obj.name,
            "source_path": str(path_obj.resolve()),
            "lines_of_code": len(source_text.splitlines()),
            "exported_at": datetime.now(timezone.utc).isoformat(),
        },
        "source": {
            "content": source_text,
            "lines": source_text.splitlines(),
        },
    }

    # 2. Tokens
    data["tokens"] = {
        "count": len(tokens),
        "token_list": [
            {
                "index": idx,
                "type": tok.type.value,
                "lexeme": tok.lexeme,
                "literal": tok.literal,
                "line": tok.line,
                "column": tok.column,
                "length": tok.length,
                "category": _get_token_category(tok.type),
            }
            for idx, tok in enumerate(tokens)
        ],
    }

    # 3. AST
    if ast_root:
        data["ast"] = {
            "root": serialize_ast_node(ast_root),
            "pretty_str": ast_root.pretty_str(),
        }

    # 4. Symbol Table
    if sym_table:
        scopes_data = []
        all_symbols_flat = []
        for sc in sym_table.all_scopes:
            sc_symbols = []
            for sym in sc.all_recorded_symbols:
                sym_dict = {
                    "scope_name": sc.name,
                    "scope_level": sc.level,
                    "name": sym.name,
                    "kind": sym.kind.value,
                    "type": str(sym.symbol_type),
                    "signature": sym.signature_str(),
                    "line": sym.line,
                    "column": sym.column,
                    "details": sym.details,
                }
                sc_symbols.append(sym_dict)
                all_symbols_flat.append(sym_dict)
            scopes_data.append({
                "name": sc.name,
                "level": sc.level,
                "symbols": sc_symbols,
            })
        data["symbol_table"] = {
            "table_text": sym_table.format_table(),
            "scopes": scopes_data,
            "all_symbols": all_symbols_flat,
        }

    # 5. Three-Address Code (TAC) & CFG
    if initial_tac:
        initial_cfgs = build_cfg_for_program(initial_tac)
        data["tac"] = {
            "instruction_count": len(initial_tac.instructions),
            "text": initial_tac.format_numbered_tac(),
            "triples": initial_tac.format_triples(),
            "indirect_triples": initial_tac.format_indirect_triples(),
            "instructions": [
                {
                    "index": i,
                    "op": q.op.value,
                    "arg1": q.arg1,
                    "arg2": q.arg2,
                    "result": q.result,
                    "text": str(q),
                }
                for i, q in enumerate(initial_tac.instructions)
            ],
            "cfg": _serialize_cfg(initial_cfgs),
        }

    # 6. Optimizations
    if opt_result:
        opt_tac = opt_result.optimized_program
        opt_cfgs = build_cfg_for_program(opt_tac)
        data["optimizations"] = {
            "initial_count": opt_result.initial_count,
            "final_count": opt_result.final_count,
            "instructions_removed": opt_result.initial_count - opt_result.final_count,
            "reduction_percentage": (
                round((opt_result.initial_count - opt_result.final_count) / opt_result.initial_count * 100, 2)
                if opt_result.initial_count > 0 else 0.0
            ),
            "iterations": opt_result.iterations,
            "summary_table": opt_result.format_summary_table(),
            "diffs_text": opt_result.format_diffs(),
            "reports": [
                {
                    "pass_name": r.pass_name,
                    "iteration": r.iteration,
                    "before_count": r.before_count,
                    "after_count": r.after_count,
                    "instructions_removed": r.instructions_removed,
                    "diff": r.diff_str,
                }
                for r in opt_result.reports
            ],
            "optimized_tac": {
                "instruction_count": len(opt_tac.instructions),
                "text": opt_tac.format_numbered_tac(),
                "instructions": [
                    {
                        "index": i,
                        "op": q.op.value,
                        "arg1": q.arg1,
                        "arg2": q.arg2,
                        "result": q.result,
                        "text": str(q),
                    }
                    for i, q in enumerate(opt_tac.instructions)
                ],
            },
            "optimized_cfg": _serialize_cfg(opt_cfgs),
        }

    # 7. Assembly & Register Allocation
    if target_instructions:
        alloc_data: Dict[str, Any] = {}
        if codegen:
            for fname, alloc in codegen.func_allocations.items():
                alloc_data[fname] = {
                    "func_name": fname,
                    "frame_size": alloc.frame_size,
                    "spill_count": alloc.spill_count,
                    "table_text": alloc.format_table(),
                    "var_locations": alloc.var_locations,
                    "intervals": [
                        {
                            "var": inv.var,
                            "start": inv.start,
                            "end": inv.end,
                            "length": inv.end - inv.start + 1,
                            "location": inv.location_str,
                            "is_spilled": inv.is_spilled,
                        }
                        for inv in sorted(alloc.intervals, key=lambda x: x.start)
                    ],
                }

        data["assembly"] = {
            "instruction_count": len(target_instructions),
            "total_cycles": sum(i.cycles for i in target_instructions),
            "text": format_assembly_program(target_instructions),
            "instructions": [
                {
                    "pc": idx,
                    "op": instr.op.value,
                    "operands": instr.operands,
                    "cycles": instr.cycles,
                    "comment": instr.comment,
                    "text": str(instr),
                }
                for idx, instr in enumerate(target_instructions)
            ],
            "register_allocations": alloc_data,
        }

        # 8. VM Simulation Trace
        try:
            out_buf = io.StringIO()
            in_buf = io.StringIO(sample_input)
            vm = ZubaanVM(target_instructions, stdin=in_buf, stdout=out_buf, max_instructions=max_trace_steps)
            steps = []
            while not vm.halted and len(steps) < max_trace_steps:
                snapshot = vm.step()
                if snapshot is None:
                    break
                snapshot["stdout_accum"] = out_buf.getvalue()
                steps.append(snapshot)

            data["vm_simulation"] = {
                "sample_input": sample_input,
                "total_steps": len(steps),
                "total_cycles": vm.cycle_count,
                "stdout": out_buf.getvalue(),
                "final_registers": {f"R{i}": vm.registers.get(f"R{i}", 0) for i in range(8)},
                "final_sp": f"0x{vm.sp:04X}",
                "final_fp": f"0x{vm.fp:04X}",
                "halted": vm.halted,
                "steps": steps,
            }
        except Exception as e:
            data["vm_simulation"] = {
                "error": str(e),
                "steps": [],
            }

    return data


def write_compiler_state_json(state: Dict[str, Any], out_path: str) -> None:
    """Write the compiler state to a formatted JSON file."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
