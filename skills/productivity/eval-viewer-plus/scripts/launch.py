#!/usr/bin/env python3
"""eval-viewer-plus launcher — skill-creator's eval viewer with upgrades, patched on top.

Copies the CURRENT synced skill-creator eval-viewer/ into a cache dir, applies the
patches below, and runs its generate_review.py with your arguments unchanged. Because
it patches whatever upstream ships today, skill-creator updates keep flowing in.

Every patch is an exact-anchor replace that must match exactly once. If upstream
changed an anchor, the launcher says which patch failed and runs the STOCK viewer —
you lose the upgrades, never the review.

Usage:
  launch.py <workspace>/iteration-N [any generate_review.py args...]
  launch.py --check                 # apply patches to a temp copy, report, don't serve
  launch.py --upstream <dir> ...    # use a specific eval-viewer/ dir
"""
import glob, hashlib, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "eval-viewer-plus"

LIBS = ('  <!-- eval-viewer-plus -->\n'
        '  <script src="https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"></script>\n'
        '  <script src="https://cdnjs.cloudflare.com/ajax/libs/dompurify/3.1.6/purify.min.js"></script>\n')
TEXT_PRE = ('        if (file.type === "text") {{\n'
            '          const pre = document.createElement("pre");\n'
            '          pre.textContent = file.content;\n'
            '          {c}.appendChild(pre);')
TEXT_NEW = ('        if (file.type === "text") {{\n'
            '          renderTextFile(file, {c}, header);')

def patches():
    """(file, name, anchor, replacement) — anchor must occur exactly once in upstream."""
    css, js = (ASSETS / "plus.css").read_text(), (ASSETS / "plus.js").read_text()
    return [
        ("viewer.html", "libs: marked + DOMPurify",
         "  <style>\n    :root {", LIBS + "  <style>\n    :root {"),
        ("viewer.html", "css: toggle + compare",
         "    .output-file-content img {", css + "    .output-file-content img {"),
        ("viewer.html", "js: helpers + renderOutputs(run, container)",
         '    // ---- Render outputs ----\n    function renderOutputs(run) {\n'
         '      const container = document.getElementById("outputs-body");',
         js + '    // ---- Render outputs ----\n    function renderOutputs(run, container) {\n'
         '      container = container || document.getElementById("outputs-body");'),
        ("viewer.html", "render: current outputs", TEXT_PRE.format(c="content"), TEXT_NEW.format(c="content")),
        ("viewer.html", "render: previous outputs", TEXT_PRE.format(c="fc"), TEXT_NEW.format(c="fc")),
        ("viewer.html", "showRun → compare-aware",
         "      renderOutputs(run);\n", "      renderOutputsMaybeCompare(run);\n"),
        ("viewer.html", "key: c toggles compare",
         '      if (e.target.tagName === "TEXTAREA") return;\n',
         '      if (e.target.tagName === "TEXTAREA") return;\n'
         '      if ((e.key === "c" || e.key === "C") && !e.metaKey && !e.ctrlKey && !e.altKey) {\n'
         '        e.preventDefault(); toggleCompare(); return;\n      }\n'),
        # (prompt lookup two levels up was a patch until 2026-10; upstream generate_review.py now does it itself)
    ]

def find_upstream(explicit=None):
    if explicit:
        return Path(explicit)
    hits = glob.glob(str(Path.home() / ".claude/skills/**/skill-creator/eval-viewer/generate_review.py"), recursive=True)
    hits = [h for h in hits if "eval-viewer-plus" not in h]
    if not hits:
        sys.exit("eval-viewer-plus: no skill-creator eval-viewer found under ~/.claude/skills (pass --upstream DIR)")
    return Path(max(hits, key=os.path.getmtime)).parent      # newest synced copy

def build(upstream, dest):
    """Copy upstream → dest and patch it, all-or-nothing PER FILE: if any patch to a file fails, that file stays
    stock and every other file keeps its upgrades (a broken generate_review.py patch must never cost the rendered
    markdown, which lives in viewer.html). Returns list of (name, ok, detail)."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(upstream, dest)
    texts, report, broken = {}, [], set()
    for fname, name, anchor, repl in patches():
        t = texts.setdefault(fname, (dest / fname).read_text())
        n = t.count(anchor)
        if n != 1:
            report.append((name, False, f"anchor found {n}× in {fname} (expected 1)"))
            broken.add(fname)
            continue
        texts[fname] = t.replace(anchor, repl)
        report.append((name, True, ""))
    for fname, t in texts.items():
        if fname not in broken:
            (dest / fname).write_text(t)
    return report

def main(argv):
    upstream_arg = None
    if "--upstream" in argv:
        i = argv.index("--upstream"); upstream_arg = argv[i + 1]; del argv[i:i + 2]
    upstream = find_upstream(upstream_arg)
    tag = hashlib.sha1(str(upstream).encode()).hexdigest()[:8]
    dest = CACHE / f"viewer-{tag}"
    report = build(upstream, dest)
    bad = [r for r in report if not r[1]]

    if "--check" in argv:
        print(f"upstream: {upstream}\npatched copy: {dest}")
        for name, ok, detail in report:
            print(f"  {'🟢' if ok else '🔴'} {name}" + (f" — {detail}" if detail else ""))
        return 1 if bad else 0

    if bad:
        print("⚠️  eval-viewer-plus: upstream changed; these patches no longer apply:", file=sys.stderr)
        for name, _, detail in bad:
            print(f"   🔴 {name} — {detail}", file=sys.stderr)
        stock = sorted({d.split(" in ")[-1].split(" ")[0] for _, _, d in bad})
        print(f"   → serving with {', '.join(stock)} left STOCK; other upgrades still on. Re-anchor in launch.py.", file=sys.stderr)
        if "viewer.html" in stock:
            print("   ❗ viewer.html is stock: markdown shows as SOURCE, not rendered — fix before reviewing.", file=sys.stderr)
    else:
        print("🟢 eval-viewer-plus: all patches applied (markdown renders by default; Compare = c)", file=sys.stderr)
    return subprocess.call([sys.executable, str(dest / "generate_review.py")] + argv)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
