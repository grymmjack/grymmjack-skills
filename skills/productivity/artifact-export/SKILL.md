---
name: artifact-export
description: "Export a Claude Artifact (a claude.ai/artifact link, or the local HTML it was published from) into a standalone page that runs from disk or any web host, with no dependence on claude.ai. Rebuilds the page skeleton claude.ai wraps around artifacts, copies or inlines supporting files, and with --offline inlines Google Fonts, CDN libraries and mermaid so it works with no network at all. Use when the user says 'export this artifact', 'artifact-export', 'make a local copy of the artifact', 'I want this page without Claude hosting', 'save the artifact as HTML', 'self-host the artifact', or worries an artifact is locked to their Claude account."
argument-hint: "Which artifact (link or local file), and where should the export go?"
---

# Artifact export

A published Artifact lives on claude.ai and is private to the owner's account. This skill
turns one into **plain files the user owns**: a folder with `index.html` that opens by
double-clicking, can be committed to a repo, emailed, or put on GitHub Pages or any static host.

`scripts/export.py` does the conversion. The skill's job is to get the artifact's source onto
disk without pulling it through the conversation, run the script, verify, and report honestly.

## Why a plain "Save as" isn't enough

- **The artifact source is a fragment.** claude.ai serves it inside a skeleton: the doctype,
  `<meta charset>`, `<meta viewport ... viewport-fit=cover>`, and a small reset (`color-scheme`,
  safe-area padding, `body{margin:0}`, `img{max-width:100%}`, `[hidden]{display:none!important}`).
  Opened bare, a fragment renders in **quirks mode** and the layout shifts. The script rebuilds
  that skeleton and moves the leading `<title>/<meta>/<link>/<style>` into `<head>`.
- **It may load things from the network**, such as Google Fonts or a CDN library. `--offline` inlines them.
- **Mermaid** (`<pre class="mermaid">`) is rendered natively by claude.ai. The export has to add a mermaid runtime.
- **Runtime capabilities** (`window.claude.use('db')`, ask-Claude, shared state, `/api/` routes)
  exist only on claude.ai. They can't be exported. The script detects them and says so.

## Steps

### 1. Get the source onto disk (never through the chat)

Pages can be megabytes, and passing them through the conversation wastes the whole context. So:

- **Given a claude.ai link:** fetch it with the Artifact tool, `action: "read"`, `url: <link>`,
  `path: "index.html"`. This **saves the served page to a local file** and returns only its path.
  Then list the artifact's other files with `action: "list"`, `scope: "files"`, `url: <link>`.
  If there are any, fetch them all in one call: `action: "read"`, `paths: [...]`, `out_dir: <staging dir>`.
  This keeps their published layout.
- **Given a local file** (for example the HTML you published earlier in this session): use it directly.
  Supporting files are whatever folder the publish's `files` map pointed at.
- Don't use WebFetch or curl on claude.ai links. They need the user's session, and the Artifact tool already has it.
- **Typed artifacts** (Docs, Slides, Data/Dashboard, Sheets, Design) come from a type's page plus data,
  so this script can't rebuild them. For Docs, use the docs connector's export (Markdown, .docx or PDF).
  For Slides, use its built-in PPTX/PDF download. Say so rather than producing a broken page.
- **Markdown artifacts** (`.md`) are rendered with `pandoc` if it is installed.

### 2. Ask where the export should go, unless it's obvious

The default is a folder named after the artifact's title, in kebab-case, inside the user's current
project, or `~/Documents/artifact-exports/` if there's no project. If a repo already holds related
work (for example its `docs/` folder), offer that.

### 3. Run the script

```bash
python3 <skill-dir>/scripts/export.py SOURCE -o OUTDIR [--files-dir STAGING] [--offline] [--single-file] [--theme light|dark] [--check]
```

| Flag | Use it when |
|---|---|
| *(none)* | You want the smallest export. Web fonts and CDN libraries still load from the internet. |
| `--offline` | **Default choice for an archival copy.** Inlines Google Fonts (as `data:` woff2), CDN `<script>`s and mermaid. |
| `--files-dir DIR` | The artifact has supporting files. They're copied next to `index.html`. |
| `--single-file` | You want one self-contained `.html`, e.g. to email. Also inlines referenced images, scripts and stylesheets. |
| `--theme light\|dark` | You want to pin the theme. By default the page follows the viewer's OS setting. |
| `--check` | **Always pass it.** Headless Chrome renders the page, saves `OUTDIR/_check.png` and lists console errors. With `--offline` the check **blocks all network access** to prove the copy is truly self-contained. |

Always run Python with `-I` when the source came from the artifact store or another download
(the files are data, not code to trust).

### 4. Verify

- Read `_check.png` and check that it looks like the artifact.
- If the script reports console errors, fix them before calling the export done. If you can't fix them, report them.
- Read every line the script prints and pass on the important ones:
  - runtime-capability warnings;
  - "still loads from the network";
  - files fetched at runtime that need `python3 -m http.server` (browsers block `fetch()` from `file://`).
- Delete `_check.png` unless the user wants it.

### 5. Report

- Give the absolute path to `index.html`, its size, and whether it's fully offline.
- List what can't work outside claude.ai, if anything.
- Explain how to use it: double-click to open, or serve the folder with `python3 -m http.server`
  if it fetches files. To host it, push the folder to GitHub Pages or any static host.
- If the user asked for several artifacts, export each one into its own folder and add a small
  `index.html` linking them.

## Notes

- The skeleton CSS in `export.py` (`SKELETON_CSS`) copies the wrapper claude.ai serves, which you
  can see by reading any artifact with a plain `read`. If claude.ai changes it, update the constant.
  `HOST_WRAPPER` detects a served page so the script can unwrap it before rebuilding.
- The script only reaches the network for what `--offline` inlines: the font CSS and font files from
  fonts.googleapis.com and fonts.gstatic.com, the script URLs the page already names, and mermaid from
  jsdelivr. It never sends the page or any user data anywhere.
- ES-module scripts (`type="module"`) are left as links. They can import further files, so inline those by hand if needed.
- `localStorage` works from `file://` in Chrome and Firefox, but each browser keeps its own copy.
  Anything the page saved on claude.ai does not come along.
