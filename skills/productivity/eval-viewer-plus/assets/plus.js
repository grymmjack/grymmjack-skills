    // ==== eval-viewer-plus ===================================================
    // 1. Rendered | Source toggle for .md (marked + DOMPurify) and .html (sandboxed
    //    iframe, no same-origin, so a page can't touch the viewer). Choice remembered
    //    per file type.
    // 2. Side-by-side compare: Output shows this run next to its counterpart
    //    (with_skill <-> without_skill, new_skill <-> old_skill). Button or "c" key.
    //    Feedback still belongs to the run on the left.
    const PLUS_KEY = "evalViewerPlus";
    function plusPref(k, dflt) {
      try { return (JSON.parse(localStorage.getItem(PLUS_KEY)) || {})[k] ?? dflt; } catch (e) { return dflt; }
    }
    function plusSet(k, v) {
      try {
        const p = JSON.parse(localStorage.getItem(PLUS_KEY)) || {};
        p[k] = v; localStorage.setItem(PLUS_KEY, JSON.stringify(p));
      } catch (e) { /* storage blocked: works for this page view only */ }
    }

    function renderableKind(name) {
      const n = (name || "").toLowerCase();
      if (/\.(md|markdown)$/.test(n)) return window.marked ? "md" : null;
      if (/\.html?$/.test(n)) return "html";
      return null;
    }
    function renderTextFile(file, content, header) {
      const kind = renderableKind(file.name);
      const pre = document.createElement("pre");
      pre.textContent = file.content;
      if (!kind) { content.appendChild(pre); return; }

      let rendered;
      if (kind === "md") {
        rendered = document.createElement("div");
        rendered.className = "md-rendered";
        const html = marked.parse(file.content, { gfm: true });
        rendered.innerHTML = window.DOMPurify ? DOMPurify.sanitize(html) : html;
      } else {
        rendered = document.createElement("iframe");
        rendered.className = "html-frame";
        rendered.setAttribute("sandbox", "allow-scripts allow-popups");
        rendered.srcdoc = file.content;
      }
      content.appendChild(rendered);
      content.appendChild(pre);

      const toggle = document.createElement("span");
      toggle.className = "view-toggle";
      const btns = {};
      function show(mode) {
        rendered.style.display = mode === "rendered" ? "" : "none";
        pre.style.display = mode === "source" ? "" : "none";
        for (const m in btns) btns[m].classList.toggle("active", m === mode);
      }
      for (const [mode, label] of [["rendered", "Rendered"], ["source", "Source"]]) {
        const b = document.createElement("button");
        b.type = "button"; b.textContent = label;
        b.addEventListener("click", () => { plusSet("view_" + kind, mode); show(mode); });
        btns[mode] = b; toggle.appendChild(b);
      }
      const dl = header.querySelector(".dl-btn");
      const right = document.createElement("span");
      right.className = "hdr-right";
      right.appendChild(toggle);
      if (dl) right.appendChild(dl);
      header.appendChild(right);
      show(plusPref("view_" + kind, "rendered"));
    }

    // ---- compare ----
    const CONFIG_PAIRS = [["with_skill", "without_skill"], ["new_skill", "old_skill"]];
    function configOf(run) {
      for (const pair of CONFIG_PAIRS) for (const c of pair)
        if (new RegExp("(^|-)" + c + "(-|$)").test(run.id)) return c;
      return null;
    }
    function counterpartRun(run) {
      for (const [a, b] of CONFIG_PAIRS) {
        for (const [x, y] of [[a, b], [b, a]]) {
          // whole dash-delimited segment, so "with_skill" never matches inside "without_skill"
          const re = new RegExp("(^|-)" + x + "(-|$)");
          if (re.test(run.id)) {
            const id = run.id.replace(re, "$1" + y + "$2");
            return EMBEDDED_DATA.runs.find(r => r.id === id) || null;
          }
        }
      }
      return null;
    }
    function ensureCompareButton() {
      let btn = document.getElementById("compare-btn");
      if (btn) return btn;
      const sectionHeader = document.getElementById("outputs-body").previousElementSibling;
      btn = document.createElement("button");
      btn.id = "compare-btn"; btn.type = "button"; btn.className = "compare-btn";
      btn.title = "Show this run next to its with/without-skill counterpart (key: c)";
      btn.addEventListener("click", toggleCompare);
      sectionHeader.appendChild(btn);
      return btn;
    }
    function toggleCompare() {
      plusSet("compare", !plusPref("compare", false));
      renderOutputsMaybeCompare(EMBEDDED_DATA.runs[currentIndex]);
    }
    function runBadge(run) {
      const cfg = configOf(run) || "run";
      const b = document.createElement("span");
      const baseline = cfg === "without_skill" || cfg === "old_skill";
      b.className = "config-badge " + (baseline ? "config-baseline" : "config-primary");
      b.textContent = cfg.replace(/_/g, " ");
      return b;
    }
    // The answer under review first, the run's own notes last; everything else keeps
    // upstream's alphabetical order between them.
    function orderedOutputs(run) {
      const rank = f => /^response\./i.test(f.name) ? 0 : /^(notes|user_notes)\./i.test(f.name) ? 2 : 1;
      return Object.assign({}, run, { outputs: (run.outputs || []).slice().sort((a, b) => rank(a) - rank(b)) });
    }
    function renderOutputsMaybeCompare(run) {
      run = orderedOutputs(run);
      const body = document.getElementById("outputs-body");
      const btn = ensureCompareButton();
      const twin = counterpartRun(run);
      const on = plusPref("compare", false) && !!twin;
      btn.disabled = !twin;
      btn.classList.toggle("active", on);
      btn.textContent = on ? "Compare: on" : "Compare";
      body.classList.toggle("compare-grid", on);
      if (!on) { renderOutputs(run, body); return; }

      body.innerHTML = "";
      for (const [r, note] of [[run, "this run · your feedback applies here"], [twin, "counterpart"]]) {
        const col = document.createElement("div");
        col.className = "compare-col";
        const head = document.createElement("div");
        head.className = "compare-head";
        head.appendChild(runBadge(r));
        const s = (r.grading || {}).summary;
        const meta = document.createElement("span");
        meta.textContent = (s ? `${s.passed}/${s.total} passed · ` : "") + note;
        head.appendChild(meta);
        col.appendChild(head);
        const inner = document.createElement("div");
        col.appendChild(inner);
        renderOutputs(orderedOutputs(r), inner);
        body.appendChild(col);
      }
    }
    // ==== /eval-viewer-plus ==================================================

