---
name: eval-viewer-plus
description: Launch skill-creator's eval review viewer with Rick's upgrades — a Rendered | Source toggle for .md and .html outputs, side-by-side compare of a run against its with/without-skill (or old/new-skill) counterpart, and the "(No prompt found)" fix for the eval-N/<config>/run-1 layout. Use it INSTEAD of running skill-creator's eval-viewer/generate_review.py directly whenever skill-creator says to launch the viewer, and whenever Rick asks to open, reopen or restart the eval viewer / review page / benchmark viewer for a skill's test runs.
---

# eval-viewer-plus

skill-creator's eval viewer (`eval-viewer/generate_review.py`) with upgrades, patched
**on top of whatever skill-creator ships today**. The synced skill-creator folder gets
overwritten on sync, so nothing is edited there; `scripts/launch.py` copies the current
upstream viewer into `~/.cache/eval-viewer-plus/`, applies its patches, and runs it.

## Use

Anywhere skill-creator says to run `generate_review.py`, run the launcher instead with
**the same arguments** — they pass straight through:

```bash
python3 ~/.claude/skills/eval-viewer-plus/scripts/launch.py \
  <workspace>/iteration-N --skill-name "<name>" \
  --benchmark <workspace>/iteration-N/benchmark.json \
  [--previous-workspace <workspace>/iteration-<N-1>] [--port P | --static out.html]
```

Run it in the background (it serves until killed). Feedback still auto-saves to
`<workspace>/iteration-N/feedback.json`, exactly as upstream — a restarted viewer reads it
back, so restarting never loses typed feedback. If two viewer tabs point at the same
workspace, the last save wins: tell Rick to keep one tab.

## What it adds

- **Rendered | Source** on every `.md` (GitHub-flavored markdown via marked, sanitized with
  DOMPurify) and `.html` output (sandboxed iframe — no same-origin, so a page can't reach
  the viewer). Last choice is remembered per file type. Previous-iteration outputs too.
- **Compare** button on the Output section (key **c**): two columns — this run and its
  counterpart (`with_skill` ↔ `without_skill`, `new_skill` ↔ `old_skill`), each headed by
  its config badge and grade (e.g. `9/9 passed`). Feedback still attaches to the left run.
- **Output order**: `response.*` first, `notes.*` last, so the answer under review is on top.
- **Prompt lookup fix**: also reads `eval-N/eval_metadata.json` two levels above the run
  dir — the aggregator's `eval-N/<config>/run-1/` layout otherwise shows "(No prompt found)".

## When upstream changes

`launch.py --check` applies the patches to a temp copy and prints 🟢/🔴 per patch without
serving. Each patch is an exact anchor that must match once. If skill-creator changed the
code under an anchor, the launcher names the failed patch and runs the **stock** viewer, so
a review is never blocked. Fix by re-anchoring that entry in `patches()` in `launch.py`;
the injected code itself lives in `assets/plus.css` and `assets/plus.js`.
