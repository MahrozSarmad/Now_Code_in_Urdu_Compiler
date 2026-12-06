/**
 * Zubaan Compiler Interactive Visualizer & Workbench
 * Phase 8 Academic Construction Engine
 */

(function () {
  "use strict";

  // State Management
  let currentData = null;
  let activeTab = "tab-source";
  let tokenFilterCategory = "ALL";
  let tokenSearchQuery = "";
  let vmStepIndex = 0;
  let vmTimer = null;
  let vmPlaybackSpeed = 400; // ms per step

  // DOM Elements Cache
  const elements = {
    sampleSelect: document.getElementById("sample-select"),
    fileInput: document.getElementById("file-input"),
    metaFilename: document.getElementById("meta-filename"),
    metaLoc: document.getElementById("meta-loc"),
    metaTokens: document.getElementById("meta-tokens"),
    metaTac: document.getElementById("meta-tac"),
    metaOpt: document.getElementById("meta-opt"),
    metaAsm: document.getElementById("meta-asm"),
    metaCycles: document.getElementById("meta-cycles"),
    tabs: document.querySelectorAll(".tab-btn"),
    panes: document.querySelectorAll(".tab-pane"),
  };

  // Keywords set for syntax highlighting
  const ZUBAAN_KEYWORDS = new Set([
    "zubaan", "banao", "kaam", "wapis", "khali",
    "poora", "asharia", "harf", "lafz", "sach",
    "sahi", "ghalat", "agar", "warna", "chuno",
    "surat", "baaqi", "roko", "dohrao", "jabtak",
    "karo", "likho", "pucho", "aur", "ya", "ulta"
  ]);

  // Initialization
  function init() {
    setupTabSwitching();
    setupFileInput();
    setupSampleSelect();

    // Check for pre-bundled samples
    if (window.ZUBAAN_SAMPLES && Object.keys(window.ZUBAAN_SAMPLES).length > 0) {
      populateSampleDropdown(window.ZUBAAN_SAMPLES);
      // Load first sample (e.g. 01_reference)
      const defaultKey = Object.keys(window.ZUBAAN_SAMPLES)[0];
      loadDataset(window.ZUBAAN_SAMPLES[defaultKey]);
    } else {
      // Fallback: try fetching reference.json
      fetch("reference.json")
        .then((res) => res.json())
        .then((data) => loadDataset(data))
        .catch(() => {
          console.log("No default JSON found. Ready for file upload.");
        });
    }
  }

  // Tab Navigation
  function setupTabSwitching() {
    elements.tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        elements.tabs.forEach((t) => t.classList.remove("active"));
        elements.panes.forEach((p) => p.classList.remove("active"));

        tab.classList.add("active");
        const targetId = tab.getAttribute("data-tab");
        const targetPane = document.getElementById(targetId);
        if (targetPane) {
          targetPane.classList.add("active");
          activeTab = targetId;

          // Re-trigger Mermaid rendering if CFG tab is selected
          if (targetId === "tab-cfg") {
            triggerMermaidRender();
          }
        }
      });
    });
  }

  // Sample Selection
  function populateSampleDropdown(samples) {
    elements.sampleSelect.innerHTML = "";
    for (const key of Object.keys(samples)) {
      const opt = document.createElement("option");
      opt.value = key;
      opt.textContent = formatSampleLabel(key);
      elements.sampleSelect.appendChild(opt);
    }
  }

  function formatSampleLabel(key) {
    const labels = {
      "01_reference": "1. Reference Program (reference.zbn)",
      "02_arithmetic_casts": "2. Arithmetic & Explicit Casts",
      "03_functions_overload": "3. Function Overloading & Types",
      "04_control_flow": "4. Control Flow (Loops & Switch)",
      "05_arrays_io": "5. Arrays & Stream I/O",
      "reference": "1. Reference Program (reference.zbn)"
    };
    return labels[key] || key;
  }

  function setupSampleSelect() {
    elements.sampleSelect.addEventListener("change", (e) => {
      const key = e.target.value;
      if (window.ZUBAAN_SAMPLES && window.ZUBAAN_SAMPLES[key]) {
        loadDataset(window.ZUBAAN_SAMPLES[key]);
      }
    });
  }

  function setupFileInput() {
    elements.fileInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;

      const reader = new FileReader();
      reader.onload = (evt) => {
        try {
          const parsed = JSON.parse(evt.target.result);
          loadDataset(parsed);
          elements.sampleSelect.value = "";
        } catch (err) {
          alert("Error parsing JSON file: " + err.message);
        }
      };
      reader.readAsText(file);
    });
  }

  // Master Loader
  function loadDataset(data) {
    currentData = data;
    stopVMPlayback();
    vmStepIndex = 0;

    renderMetadata(data);
    renderSource(data);
    renderTokens(data);
    renderAST(data);
    renderSymbolTable(data);
    renderTAC(data);
    renderCFG(data);
    renderOptimizer(data);
    renderAssembly(data);
    renderVMStepper(data);
  }

  // 1. Metadata Bar
  function renderMetadata(data) {
    const meta = data.metadata || {};
    elements.metaFilename.textContent = meta.source_filename || "untitled.zbn";
    elements.metaLoc.textContent = meta.lines_of_code || (data.source ? data.source.lines.length : 0);
    elements.metaTokens.textContent = data.tokens ? data.tokens.count : 0;
    elements.metaTac.textContent = data.tac ? data.tac.instruction_count : 0;

    if (data.optimizations) {
      elements.metaOpt.textContent = `${data.optimizations.final_count} (-${data.optimizations.instructions_removed})`;
    } else {
      elements.metaOpt.textContent = "-";
    }

    if (data.assembly) {
      elements.metaAsm.textContent = data.assembly.instruction_count;
      elements.metaCycles.textContent = data.assembly.total_cycles;
    } else {
      elements.metaAsm.textContent = "-";
      elements.metaCycles.textContent = "-";
    }
  }

  // 2. Source Code
  function renderSource(data) {
    const container = document.getElementById("source-code-view");
    if (!container || !data.source) return;

    const lines = data.source.lines || data.source.content.split("\n");
    let html = "";
    lines.forEach((line, idx) => {
      const lineNum = idx + 1;
      const highlighted = highlightZubaan(line);
      html += `<div class="code-line"><span class="line-num">${lineNum}</span><span class="line-code">${highlighted}</span></div>`;
    });
    container.innerHTML = html;
  }

  function escapeHtml(str) {
    if (!str) return "";
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function highlightZubaan(line) {
    // Escape HTML first
    let escaped = escapeHtml(line);

    // Comments #
    if (escaped.includes("#")) {
      const hashIdx = escaped.indexOf("#");
      const codePart = escaped.substring(0, hashIdx);
      const commentPart = escaped.substring(hashIdx);
      return highlightZubaanWords(codePart) + `<span style="color: #6e7681; font-style: italic;">${commentPart}</span>`;
    }
    return highlightZubaanWords(escaped);
  }

  function highlightZubaanWords(text) {
    // String literals
    text = text.replace(/(&quot;.*?&quot;)/g, '<span style="color: #a5d6ff;">$1</span>');
    // Words
    return text.replace(/\b([a-zA-Z_][a-zA-Z0-9_]*)\b/g, (match) => {
      if (ZUBAAN_KEYWORDS.has(match)) {
        return `<span style="color: #ff7b72; font-weight: bold;">${match}</span>`;
      }
      return match;
    });
  }

  // 3. Tokens Table
  function renderTokens(data) {
    const container = document.getElementById("tokens-table-body");
    const countBadge = document.getElementById("token-filter-count");
    if (!container || !data.tokens) return;

    const tokens = data.tokens.token_list || [];
    filterAndDisplayTokens(tokens, container, countBadge);

    // Setup filter listeners once
    setupTokenFilterControls(tokens, container, countBadge);
  }

  function setupTokenFilterControls(tokens, container, countBadge) {
    const searchInput = document.getElementById("token-search-input");
    const categoryBtns = document.querySelectorAll(".token-cat-btn");

    if (searchInput && !searchInput.dataset.initialized) {
      searchInput.dataset.initialized = "true";
      searchInput.addEventListener("input", (e) => {
        tokenSearchQuery = e.target.value.toLowerCase();
        filterAndDisplayTokens(tokens, container, countBadge);
      });
    }

    categoryBtns.forEach((btn) => {
      if (!btn.dataset.initialized) {
        btn.dataset.initialized = "true";
        btn.addEventListener("click", () => {
          categoryBtns.forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          tokenFilterCategory = btn.getAttribute("data-category");
          filterAndDisplayTokens(tokens, container, countBadge);
        });
      }
    });
  }

  function filterAndDisplayTokens(tokens, container, countBadge) {
    const filtered = tokens.filter((tok) => {
      const matchCat = tokenFilterCategory === "ALL" || tok.category === tokenFilterCategory;
      const matchSearch =
        !tokenSearchQuery ||
        tok.type.toLowerCase().includes(tokenSearchQuery) ||
        tok.lexeme.toLowerCase().includes(tokenSearchQuery);
      return matchCat && matchSearch;
    });

    if (countBadge) {
      countBadge.textContent = `${filtered.length} / ${tokens.length}`;
    }

    let html = "";
    filtered.forEach((tok) => {
      const catClass = `badge-${tok.category.toLowerCase()}`;
      const litVal = tok.literal !== null && tok.literal !== undefined ? escapeHtml(String(tok.literal)) : "-";
      html += `<tr>
        <td>${tok.index}</td>
        <td><span class="badge ${catClass}">${tok.category}</span></td>
        <td style="font-family: var(--font-mono); font-weight: 600;">${tok.type}</td>
        <td style="font-family: var(--font-mono); color: var(--accent-cyan);">${escapeHtml(tok.lexeme)}</td>
        <td style="font-family: var(--font-mono); color: var(--text-muted);">${litVal}</td>
        <td>${tok.line}:${tok.column}</td>
      </tr>`;
    });
    container.innerHTML = html;
  }

  // 4. AST Viewer
  function renderAST(data) {
    const treeContainer = document.getElementById("ast-tree-container");
    const prettyContainer = document.getElementById("ast-pretty-view");
    const togglePrettyBtn = document.getElementById("btn-toggle-ast-view");

    if (!treeContainer || !data.ast) return;

    // Render interactive tree
    treeContainer.innerHTML = buildASTTreeNode(data.ast.root);

    // Setup interactive collapse/expand
    treeContainer.querySelectorAll(".tree-header").forEach((header) => {
      header.addEventListener("click", (e) => {
        e.stopPropagation();
        const parent = header.closest(".tree-node");
        const children = parent.querySelector(".tree-children");
        const toggle = header.querySelector(".tree-toggle");
        if (children) {
          if (children.style.display === "none") {
            children.style.display = "block";
            toggle.textContent = "▼";
          } else {
            children.style.display = "none";
            toggle.textContent = "▶";
          }
        }
      });
    });

    // Pretty string view
    if (prettyContainer) {
      prettyContainer.textContent = data.ast.pretty_str || "";
    }

    if (togglePrettyBtn && !togglePrettyBtn.dataset.initialized) {
      togglePrettyBtn.dataset.initialized = "true";
      togglePrettyBtn.addEventListener("click", () => {
        if (treeContainer.style.display === "none") {
          treeContainer.style.display = "block";
          prettyContainer.style.display = "none";
          togglePrettyBtn.textContent = "View Indented Text";
        } else {
          treeContainer.style.display = "none";
          prettyContainer.style.display = "block";
          togglePrettyBtn.textContent = "View Tree Graph";
        }
      });
    }
  }

  function buildASTTreeNode(node) {
    if (!node || typeof node !== "object") {
      return `<span style="color: var(--accent-orange);">${escapeHtml(String(node))}</span>`;
    }

    if (Array.isArray(node)) {
      if (node.length === 0) return `<span style="color: var(--text-muted);">[]</span>`;
      let inner = "";
      node.forEach((item) => {
        inner += buildASTTreeNode(item);
      });
      return inner;
    }

    const nodeType = node.node_type || "Node";
    const attrs = [];
    const childNodes = [];

    for (const [k, v] of Object.entries(node)) {
      if (k === "node_type" || k === "line" || k === "column") continue;
      if (v && typeof v === "object") {
        childNodes.push({ key: k, value: v });
      } else if (v !== null && v !== undefined && v !== "") {
        attrs.push(`${k}=${escapeHtml(String(v))}`);
      }
    }

    const hasChildren = childNodes.length > 0;
    const toggleChar = hasChildren ? "▼" : "•";
    const attrStr = attrs.length > 0 ? ` <span class="tree-attrs">(${attrs.join(", ")})</span>` : "";
    const coordStr = node.line ? ` <span style="font-size: 11px; color: var(--text-muted);">[L${node.line}]</span>` : "";

    let childrenHtml = "";
    if (hasChildren) {
      childrenHtml += `<div class="tree-children">`;
      childNodes.forEach((c) => {
        childrenHtml += `<div class="tree-node"><span style="color: var(--text-secondary); font-size: 11px;">${c.key}:</span> ${buildASTTreeNode(c.value)}</div>`;
      });
      childrenHtml += `</div>`;
    }

    return `<div class="tree-node">
      <div class="tree-header">
        <span class="tree-toggle">${toggleChar}</span>
        <span class="tree-tag">${nodeType}</span>
        ${coordStr}
        ${attrStr}
      </div>
      ${childrenHtml}
    </div>`;
  }

  // 5. Symbol Table
  function renderSymbolTable(data) {
    const container = document.getElementById("symbol-table-body");
    const rawContainer = document.getElementById("symbol-table-raw");
    const scopeSelect = document.getElementById("sym-scope-select");
    if (!container || !data.symbol_table) return;

    const symbols = data.symbol_table.all_symbols || [];
    const scopes = data.symbol_table.scopes || [];

    // Populate scope dropdown
    if (scopeSelect) {
      scopeSelect.innerHTML = `<option value="ALL">All Scopes (${symbols.length} symbols)</option>`;
      scopes.forEach((sc) => {
        const opt = document.createElement("option");
        opt.value = sc.name;
        opt.textContent = `${sc.name} (Level ${sc.level})`;
        scopeSelect.appendChild(opt);
      });

      if (!scopeSelect.dataset.initialized) {
        scopeSelect.dataset.initialized = "true";
        scopeSelect.addEventListener("change", (e) => {
          const selected = e.target.value;
          renderSymbolTableRows(selected === "ALL" ? symbols : symbols.filter((s) => s.scope_name === selected), container);
        });
      }
    }

    renderSymbolTableRows(symbols, container);

    if (rawContainer) {
      rawContainer.textContent = data.symbol_table.table_text || "";
    }
  }

  function renderSymbolTableRows(symbols, container) {
    let html = "";
    symbols.forEach((sym) => {
      html += `<tr>
        <td style="font-family: var(--font-mono); color: var(--accent-blue);">${sym.scope_name}</td>
        <td>${sym.scope_level}</td>
        <td style="font-family: var(--font-mono); font-weight: 600;">${sym.name}</td>
        <td><span class="badge badge-${sym.kind.toLowerCase()}">${sym.kind}</span></td>
        <td style="font-family: var(--font-mono); color: var(--accent-cyan);">${escapeHtml(sym.signature || sym.type)}</td>
        <td>${sym.line}:${sym.column}</td>
      </tr>`;
    });
    container.innerHTML = html;
  }

  // 6. Three-Address Code (TAC)
  function renderTAC(data) {
    const numTacContainer = document.getElementById("tac-numbered-view");
    const triplesContainer = document.getElementById("tac-triples-view");
    const indirectContainer = document.getElementById("tac-indirect-view");
    const viewBtns = document.querySelectorAll(".tac-view-btn");

    if (!numTacContainer || !data.tac) return;

    numTacContainer.textContent = data.tac.text || "";
    if (triplesContainer) triplesContainer.textContent = data.tac.triples || "";
    if (indirectContainer) indirectContainer.textContent = data.tac.indirect_triples || "";

    viewBtns.forEach((btn) => {
      if (!btn.dataset.initialized) {
        btn.dataset.initialized = "true";
        btn.addEventListener("click", () => {
          viewBtns.forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          const targetView = btn.getAttribute("data-view");

          numTacContainer.style.display = targetView === "numbered" ? "block" : "none";
          if (triplesContainer) triplesContainer.style.display = targetView === "triples" ? "block" : "none";
          if (indirectContainer) indirectContainer.style.display = targetView === "indirect" ? "block" : "none";
        });
      }
    });
  }

  // 7. Control Flow Graph (CFG)
  function renderCFG(data) {
    const funcSelect = document.getElementById("cfg-func-select");
    const diagramContainer = document.getElementById("cfg-diagram-container");
    const blocksContainer = document.getElementById("cfg-blocks-container");
    const loopsContainer = document.getElementById("cfg-loops-container");

    if (!data.tac || !data.tac.cfg) return;

    const cfgs = data.tac.cfg;
    const funcNames = Object.keys(cfgs);

    if (funcSelect) {
      funcSelect.innerHTML = "";
      funcNames.forEach((fname) => {
        const opt = document.createElement("option");
        opt.value = fname;
        opt.textContent = `kaam ${fname}()`;
        funcSelect.appendChild(opt);
      });

      if (!funcSelect.dataset.initialized) {
        funcSelect.dataset.initialized = "true";
        funcSelect.addEventListener("change", (e) => {
          displayCFGForFunction(cfgs[e.target.value], diagramContainer, blocksContainer, loopsContainer);
        });
      }
    }

    if (funcNames.length > 0) {
      displayCFGForFunction(cfgs[funcNames[0]], diagramContainer, blocksContainer, loopsContainer);
    }
  }

  function displayCFGForFunction(funcCfg, diagramContainer, blocksContainer, loopsContainer) {
    if (!funcCfg) return;

    // Render Mermaid code
    if (diagramContainer) {
      diagramContainer.setAttribute("data-mermaid", funcCfg.mermaid || "");
      triggerMermaidRender();
    }

    // Render Blocks inspection
    if (blocksContainer) {
      let bHtml = "";
      (funcCfg.blocks || []).forEach((b) => {
        const instrs = b.instructions.map((i) => `<div>${escapeHtml(i)}</div>`).join("");
        const succs = (b.successors || []).map((s) => `B${s}`).join(", ") || "None";
        const preds = (b.predecessors || []).map((p) => `B${p}`).join(", ") || "None";
        const doms = (b.dominators || []).map((d) => `B${d}`).join(", ") || "None";
        const idom = b.idom !== null && b.idom !== undefined ? `B${b.idom}` : "None";

        bHtml += `<div class="card" style="margin-bottom: 12px; padding: 12px;">
          <div style="font-weight: 700; color: var(--accent-blue); margin-bottom: 6px;">
            ${b.name} (ID: ${b.id})
          </div>
          <div class="diff-view" style="max-height: 120px; margin-bottom: 8px;">${instrs}</div>
          <div style="font-size: 11px; color: var(--text-secondary); display: grid; grid-template-columns: 1fr 1fr; gap: 4px;">
            <div><strong>Predecessors:</strong> ${preds}</div>
            <div><strong>Successors:</strong> ${succs}</div>
            <div><strong>Immediate Dom:</strong> ${idom}</div>
            <div><strong>Dominators:</strong> ${doms}</div>
          </div>
        </div>`;
      });
      blocksContainer.innerHTML = bHtml;
    }

    // Render Natural Loops
    if (loopsContainer) {
      const loops = funcCfg.loops || [];
      if (loops.length === 0) {
        loopsContainer.innerHTML = `<div style="color: var(--text-muted); font-size: 13px;">No natural loops detected in this function.</div>`;
      } else {
        let lHtml = "";
        loops.forEach((loop, idx) => {
          const blocks = loop.blocks.map((b) => `B${b}`).join(", ");
          lHtml += `<div class="card" style="margin-bottom: 8px; padding: 10px;">
            <div style="font-weight: 600; color: var(--accent-orange);">Loop #${idx + 1}: Header B${loop.header} &larr; Tail B${loop.tail}</div>
            <div style="font-size: 12px; color: var(--text-secondary); margin-top: 4px;">Blocks in Loop Body: <strong>${blocks}</strong></div>
          </div>`;
        });
        loopsContainer.innerHTML = lHtml;
      }
    }
  }

  function triggerMermaidRender() {
    const container = document.getElementById("cfg-diagram-container");
    if (!container) return;

    const mermaidCode = container.getAttribute("data-mermaid");
    if (!mermaidCode) return;

    if (window.mermaid) {
      try {
        window.mermaid.render("mermaid-svg-" + Date.now(), mermaidCode).then((res) => {
          container.innerHTML = res.svg;
        });
      } catch (err) {
        container.innerHTML = `<pre class="diff-view">${escapeHtml(mermaidCode)}</pre>`;
      }
    } else {
      container.innerHTML = `<pre class="diff-view">${escapeHtml(mermaidCode)}</pre>`;
    }
  }

  // 8. Optimizer Pipeline
  function renderOptimizer(data) {
    const opt = data.optimizations;
    if (!opt) return;

    document.getElementById("opt-initial-count").textContent = opt.initial_count;
    document.getElementById("opt-final-count").textContent = opt.final_count;
    document.getElementById("opt-delta-count").textContent = `-${opt.instructions_removed}`;
    document.getElementById("opt-percent").textContent = `${opt.reduction_percentage}%`;
    document.getElementById("opt-iterations").textContent = opt.iterations;

    const summaryTable = document.getElementById("opt-summary-table");
    if (summaryTable) summaryTable.textContent = opt.summary_table || "";

    const reportsContainer = document.getElementById("opt-passes-container");
    if (reportsContainer) {
      let html = "";
      if (!opt.reports || opt.reports.length === 0) {
        html = `<div style="color: var(--text-muted);">No optimization passes made alterations to the code.</div>`;
      } else {
        opt.reports.forEach((r, idx) => {
          const diffLines = (r.diff || "").split("\n").map((line) => {
            if (line.startsWith("+")) return `<span class="diff-add">${escapeHtml(line)}</span>`;
            if (line.startsWith("-")) return `<span class="diff-del">${escapeHtml(line)}</span>`;
            if (line.startsWith("@")) return `<span class="diff-hdr">${escapeHtml(line)}</span>`;
            return escapeHtml(line);
          }).join("\n");

          html += `<div class="card" style="margin-bottom: 14px;">
            <div class="card-title">
              <span>[Iteration ${r.iteration}] ${r.pass_name}</span>
              <span class="badge badge-literal">${r.before_count} &rarr; ${r.after_count} (${r.instructions_removed > 0 ? "-" + r.instructions_removed : "0"})</span>
            </div>
            <div class="diff-view">${diffLines}</div>
          </div>`;
        });
      }
      reportsContainer.innerHTML = html;
    }

    const unoptTacView = document.getElementById("opt-unopt-tac");
    const optTacView = document.getElementById("opt-optimized-tac");
    if (unoptTacView && data.tac) unoptTacView.textContent = data.tac.text || "";
    if (optTacView && opt.optimized_tac) optTacView.textContent = opt.optimized_tac.text || "";
  }

  // 9. Target Assembly & Codegen
  function renderAssembly(data) {
    const asm = data.assembly;
    const tableBody = document.getElementById("asm-table-body");
    const regAllocContainer = document.getElementById("reg-alloc-container");

    if (!asm || !tableBody) return;

    let html = "";
    (asm.instructions || []).forEach((instr) => {
      const ops = instr.operands ? instr.operands.join(", ") : "";
      const comment = instr.comment ? `<span style="color: var(--text-muted); font-style: italic;">; ${escapeHtml(instr.comment)}</span>` : "";
      html += `<tr id="asm-row-${instr.pc}">
        <td style="font-family: var(--font-mono); color: var(--text-muted);">${instr.pc}</td>
        <td style="font-family: var(--font-mono); font-weight: 700; color: var(--accent-purple);">${instr.op}</td>
        <td style="font-family: var(--font-mono);">${escapeHtml(ops)}</td>
        <td>${instr.cycles}</td>
        <td>${comment}</td>
      </tr>`;
    });
    tableBody.innerHTML = html;

    // Register Allocation Table
    if (regAllocContainer && asm.register_allocations) {
      let rHtml = "";
      for (const [fname, alloc] of Object.entries(asm.register_allocations)) {
        rHtml += `<div class="card" style="margin-bottom: 12px; padding: 14px;">
          <div style="font-weight: 700; color: var(--accent-cyan); margin-bottom: 6px;">
            Function '${fname}': Frame Size = ${alloc.frame_size}B | Spills = ${alloc.spill_count}
          </div>
          <pre class="diff-view" style="max-height: 200px;">${escapeHtml(alloc.table_text || "")}</pre>
        </div>`;
      }
      regAllocContainer.innerHTML = rHtml;
    }
  }

  // 10. Virtual Machine Stepper
  function renderVMStepper(data) {
    const sim = data.vm_simulation;
    const controls = {
      btnPlay: document.getElementById("vm-btn-play"),
      btnStepFwd: document.getElementById("vm-btn-step-fwd"),
      btnStepBack: document.getElementById("vm-btn-step-back"),
      btnReset: document.getElementById("vm-btn-reset"),
      speedSelect: document.getElementById("vm-speed-select"),
      stepCounter: document.getElementById("vm-step-counter"),
      consoleOutput: document.getElementById("vm-console-output"),
      stackSample: document.getElementById("vm-stack-sample"),
    };

    if (!sim || !sim.steps || sim.steps.length === 0) {
      if (controls.stepCounter) controls.stepCounter.textContent = "0 / 0";
      return;
    }

    const steps = sim.steps;
    updateVMStepView(steps, vmStepIndex, controls);

    if (controls.btnStepFwd && !controls.btnStepFwd.dataset.initialized) {
      controls.btnStepFwd.dataset.initialized = "true";
      controls.btnStepFwd.addEventListener("click", () => {
        stopVMPlayback();
        if (vmStepIndex < steps.length - 1) {
          vmStepIndex++;
          updateVMStepView(steps, vmStepIndex, controls);
        }
      });
    }

    if (controls.btnStepBack && !controls.btnStepBack.dataset.initialized) {
      controls.btnStepBack.dataset.initialized = "true";
      controls.btnStepBack.addEventListener("click", () => {
        stopVMPlayback();
        if (vmStepIndex > 0) {
          vmStepIndex--;
          updateVMStepView(steps, vmStepIndex, controls);
        }
      });
    }

    if (controls.btnReset && !controls.btnReset.dataset.initialized) {
      controls.btnReset.dataset.initialized = "true";
      controls.btnReset.addEventListener("click", () => {
        stopVMPlayback();
        vmStepIndex = 0;
        updateVMStepView(steps, vmStepIndex, controls);
      });
    }

    if (controls.btnPlay && !controls.btnPlay.dataset.initialized) {
      controls.btnPlay.dataset.initialized = "true";
      controls.btnPlay.addEventListener("click", () => {
        if (vmTimer) {
          stopVMPlayback();
        } else {
          startVMPlayback(steps, controls);
        }
      });
    }

    if (controls.speedSelect && !controls.speedSelect.dataset.initialized) {
      controls.speedSelect.dataset.initialized = "true";
      controls.speedSelect.addEventListener("change", (e) => {
        vmPlaybackSpeed = parseInt(e.target.value, 10);
        if (vmTimer) {
          stopVMPlayback();
          startVMPlayback(steps, controls);
        }
      });
    }
  }

  function startVMPlayback(steps, controls) {
    if (controls.btnPlay) controls.btnPlay.textContent = "Pause ⏸";
    vmTimer = setInterval(() => {
      if (vmStepIndex < steps.length - 1) {
        vmStepIndex++;
        updateVMStepView(steps, vmStepIndex, controls);
      } else {
        stopVMPlayback();
      }
    }, vmPlaybackSpeed);
  }

  function stopVMPlayback() {
    if (vmTimer) {
      clearInterval(vmTimer);
      vmTimer = null;
    }
    const btnPlay = document.getElementById("vm-btn-play");
    if (btnPlay) btnPlay.textContent = "Play ▶";
  }

  function updateVMStepView(steps, index, controls) {
    const step = steps[index];
    if (!step) return;

    if (controls.stepCounter) {
      controls.stepCounter.textContent = `Step ${index + 1} / ${steps.length} (PC: ${step.pc})`;
    }

    // Update Registers
    const regs = step.registers || {};
    for (let i = 0; i < 8; i++) {
      const regElem = document.getElementById(`reg-R${i}`);
      if (regElem) regElem.textContent = regs[`R${i}`] !== undefined ? regs[`R${i}`] : 0;
    }
    const spElem = document.getElementById("reg-SP");
    const fpElem = document.getElementById("reg-FP");
    const cmpElem = document.getElementById("reg-CMP");
    if (spElem) spElem.textContent = step.sp || "0x10000";
    if (fpElem) fpElem.textContent = step.fp || "0x10000";
    if (cmpElem) cmpElem.textContent = step.cmp_result;

    // Update Console Output
    if (controls.consoleOutput) {
      controls.consoleOutput.textContent = step.stdout_accum || step.stdout || "";
    }

    // Update Stack Inspection
    if (controls.stackSample) {
      const stack = step.stack_sample || {};
      let sHtml = "";
      for (const [addr, val] of Object.entries(stack)) {
        sHtml += `<div><strong>${addr}</strong>: ${val}</div>`;
      }
      controls.stackSample.innerHTML = sHtml || `<div style="color: var(--text-muted);">Stack empty</div>`;
    }

    // Highlight active instruction in Assembly tab
    document.querySelectorAll("#asm-table-body tr").forEach((row) => {
      row.classList.remove("asm-highlight");
    });
    const activeRow = document.getElementById(`asm-row-${step.pc}`);
    if (activeRow) {
      activeRow.classList.add("asm-highlight");
      activeRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }

  // DOMContentLoaded Entry
  document.addEventListener("DOMContentLoaded", init);
})();
