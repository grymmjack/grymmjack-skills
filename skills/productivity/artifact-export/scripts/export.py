#!/usr/bin/env python3
"""Turn a Claude Artifact's source into a standalone page that runs from disk or any web host.

An Artifact's HTML is usually a *fragment*: claude.ai wraps it in a doctype/head skeleton
(charset, viewport, a small CSS reset) when it serves it. Opened from disk as-is, a fragment
renders in quirks mode with the wrong viewport. This script rebuilds that skeleton, and can
also inline every external dependency so the page works with no network at all.

usage: export.py SOURCE -o OUTDIR [--files-dir DIR] [--offline] [--single-file]
                 [--theme light|dark] [--check]

  SOURCE        the artifact's page (.html fragment or full document; .md is rendered via pandoc)
  -o OUTDIR     output folder; the page is written as OUTDIR/index.html
  --files-dir   folder holding the artifact's supporting files (published paths); copied next to the page
  --offline     inline Google Fonts (as data: URIs), CDN scripts, and a mermaid runtime if the page uses one
  --single-file also inline the supporting files the page references (img/script/stylesheet), so
                index.html is the only file needed
  --theme       pin the page to light or dark (default: follow the viewer's OS setting)
  --check       render with headless Chrome: save OUTDIR/_check.png and print console errors
"""
import argparse, base64, html, json, mimetypes, os, re, shutil, subprocess, sys, tempfile, urllib.request

UA_FONTS = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/120.0 Safari/537.36')  # Google Fonts only serves woff2 to modern browsers
MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js'

# The skeleton claude.ai wraps around an artifact fragment.
# (copied from the wrapper claude.ai serves; keep in sync if it changes - see SKILL.md)
SKELETON_CSS = (":root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);"
                "padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}"
                "body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}"
                "img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}")
HOST_WRAPPER = re.compile(r'\s*<!doctype html><html><head><meta charset=utf-?8>.*?scroll-padding-top:env\(safe-area-inset-top'
                          r'.*?</style></head><body>\n?(.*)</body></html>\s*$', re.S | re.I)

notes = []
def note(msg): notes.append(msg)

_cache = {}
def fetch(url, ua='Mozilla/5.0 artifact-export', tries=4):
    """GET with retries (CDNs occasionally stall a TLS handshake) and a per-run cache."""
    if (url, ua) in _cache: return _cache[url, ua]
    import time
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': ua})
            with urllib.request.urlopen(req, timeout=30) as r:
                _cache[url, ua] = (r.read(), r.headers.get_content_type())
                return _cache[url, ua]
        except Exception as e:
            if n == tries - 1: raise
            time.sleep(2 * (n + 1))

def data_uri(raw, ctype):
    return f'data:{ctype};base64,{base64.b64encode(raw).decode()}'

HEAD_TAG = re.compile(r'\s*(<!--.*?-->|<title\b[^>]*>.*?</title\s*>|<meta\b[^>]*>|<link\b[^>]*>|<base\b[^>]*>|'
                      r'<style\b[^>]*>.*?</style\s*>)', re.S | re.I)

def wrap(fragment, theme):
    """Hoist the leading <title>/<meta>/<link>/<style> run into <head>, like the host page does."""
    head, pos = [], 0
    while True:
        m = HEAD_TAG.match(fragment, pos)
        if not m: break
        head.append(m.group(1).strip()); pos = m.end()
    body = fragment[pos:].lstrip('\n')
    has_vp = any(re.match(r'<meta\b[^>]*name=["\']viewport', h, re.I) for h in head)
    th = f' data-theme="{theme}"' if theme else ''
    return ('<!doctype html>\n<html lang="en"' + th + '>\n<head>\n<meta charset="utf-8">\n'
            + ('' if has_vp else '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n')
            + f'<style>{SKELETON_CSS}</style>\n' + '\n'.join(head) + '\n</head>\n<body>\n' + body + '\n</body>\n</html>\n')

def inline_google_fonts(doc):
    def css_for(url):
        css, _ = fetch(html.unescape(url), UA_FONTS)
        css = css.decode()
        def font(m):
            raw, ct = fetch(m.group(1))
            if ct in ('application/octet-stream', 'text/plain'): ct = 'font/woff2'
            return f'url({data_uri(raw, ct)})'
        return re.sub(r'url\((https://fonts\.gstatic\.com/[^)]+)\)', font, css)
    n = 0
    def link(m):
        nonlocal n
        tag = m.group(0)
        href = re.search(r'href=["\']([^"\']+)', tag)
        if 'stylesheet' not in tag.lower() or not href: return tag
        try: css = css_for(href.group(1))
        except Exception as e:
            note(f'COULD NOT INLINE {href.group(1)} ({e}); left it as a network link - re-run to retry')
            return tag
        n += 1
        return f'<style>/* inlined {html.escape(href.group(1))} */\n{css}</style>'
    doc = re.sub(r'<link\b[^>]*href=["\']https://fonts\.googleapis\.com/[^"\']+["\'][^>]*>', link, doc, flags=re.I)
    doc = re.sub(r'@import\s+url\(["\']?(https://fonts\.googleapis\.com/[^"\')]+)["\']?\)\s*;',
                 lambda m: (css_for(m.group(1)), None)[0], doc)
    doc = re.sub(r'<link\b[^>]*rel=["\']preconnect["\'][^>]*>\s*', '', doc, flags=re.I)
    if n: note(f'inlined {n} Google Fonts stylesheet(s)')
    return doc

def safe_script(js):
    return js.replace('</script', '<\\/script')

def inline_cdn_scripts(doc):
    n = 0
    def sub(m):
        nonlocal n
        attrs, url = m.group(1) + m.group(3), m.group(2)
        if re.search(r'type=["\']module', attrs, re.I):
            note(f'left ES module {url} as a link (modules can import further files; inline by hand if needed)')
            return m.group(0)
        try: raw, _ = fetch(url)
        except Exception as e:
            note(f'COULD NOT INLINE {url} ({e}); left it as a network link - re-run to retry')
            return m.group(0)
        n += 1
        attrs = re.sub(r'\s(integrity|crossorigin)=["\'][^"\']*["\']', '', attrs)
        return f'<script{attrs}>/* inlined {url} */\n{safe_script(raw.decode("utf-8", "replace"))}</script>'
    doc = re.sub(r'<script\b([^>]*?)\ssrc=["\'](https?://[^"\']+)["\']([^>]*)>\s*</script>', sub, doc, flags=re.I)
    if n: note(f'inlined {n} CDN script(s)')
    return doc

def add_mermaid(doc, offline):
    if not re.search(r'class=["\'][^"\']*\bmermaid\b', doc) or re.search(r'mermaid(\.min)?\.(m?js)', doc):
        return doc
    tag = f'<script src="{MERMAID}"></script>'
    if offline:
        try:
            raw, _ = fetch(MERMAID); tag = f'<script>/* inlined {MERMAID} */\n{safe_script(raw.decode())}</script>'
        except Exception as e:
            note(f'COULD NOT INLINE mermaid ({e}); linked it instead - re-run to retry')
    note('page uses mermaid diagrams (claude.ai renders them natively) - added a mermaid runtime')
    return doc.replace('</body>', tag + '\n<script>mermaid.initialize({startOnLoad:true});</script>\n</body>', 1)

def inline_local(doc, root):
    n = 0
    def path_of(ref):
        if re.match(r'^(https?:|data:|blob:|#|//)', ref): return None
        p = os.path.normpath(os.path.join(root, ref.split('#')[0].split('?')[0]))
        return p if os.path.isfile(p) else None
    def img(m):
        nonlocal n
        p = path_of(m.group(2))
        if not p: return m.group(0)
        n += 1
        ct = mimetypes.guess_type(p)[0] or 'application/octet-stream'
        return f'{m.group(1)}{data_uri(open(p, "rb").read(), ct)}{m.group(3)}'
    doc = re.sub(r'(<(?:img|source|video|audio)\b[^>]*\ssrc=["\'])([^"\']+)(["\'])', img, doc, flags=re.I)
    def script(m):
        nonlocal n
        p = path_of(m.group(2))
        if not p: return m.group(0)
        n += 1
        return f'<script{m.group(1)}{m.group(3)}>{safe_script(open(p, encoding="utf-8").read())}</script>'
    doc = re.sub(r'<script\b([^>]*?)\ssrc=["\']([^"\']+)["\']([^>]*)>\s*</script>', script, doc, flags=re.I)
    def css(m):
        nonlocal n
        href = re.search(r'href=["\']([^"\']+)', m.group(0))
        p = href and path_of(href.group(1))
        if not p or 'stylesheet' not in m.group(0).lower(): return m.group(0)
        n += 1
        return f'<style>{open(p, encoding="utf-8").read()}</style>'
    doc = re.sub(r'<link\b[^>]*>', css, doc, flags=re.I)
    if n: note(f'inlined {n} supporting file reference(s) into the page')
    left = sorted(set(re.findall(r'''(?:fetch|import)\(\s*["'](?!https?:|data:|blob:)([^"']+)["']''', doc)))
    if left:
        note('the page still loads these files at runtime, so keep them next to index.html and serve the '
             'folder over http (python3 -m http.server): ' + ', '.join(left))
    return doc

def report_runtime(doc):
    caps = sorted(set(re.findall(r'''claude\??\.use\(\s*["']([\w-]+)''', doc)))
    if caps:
        note('USES CLAUDE RUNTIME CAPABILITIES ' + ', '.join(caps) + ': these only work on claude.ai. '
             'The exported page will show its empty/fallback state for those features.')
    elif re.search(r'window\.claude\b(?!\?\.hot)', doc) and not re.search(r'window\.claude\?\.', doc):
        note('references window.claude - check that the page copes with it being undefined')
    if re.search(r'fetch\(\s*["\']/api/', doc):
        note('calls a /api/ route that exists only on claude.ai')

def find_chrome():
    for c in (os.environ.get('CHROME'), 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser',
              '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'):
        if c and (shutil.which(c) or os.path.isfile(c)): return shutil.which(c) or c
    return None

def check(page, outdir, offline=False):
    chrome = find_chrome()
    if not chrome: note('--check skipped: no Chrome/Chromium found (set $CHROME)'); return
    prof = tempfile.mkdtemp(prefix='artifact-export-')
    shot = os.path.join(outdir, '_check.png')
    cmd = [chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', f'--user-data-dir={prof}',
           '--window-size=1280,1600', '--virtual-time-budget=5000', '--enable-logging=stderr', '--v=0',
           f'--screenshot={shot}', 'file://' + os.path.abspath(page)]
    if offline:  # prove it: every network host fails to resolve during the check
        cmd.insert(1, '--host-resolver-rules=MAP * ~NOTFOUND')
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        errs = [l for l in p.stderr.splitlines() if 'CONSOLE' in l and ('rror' in l or 'Uncaught' in l)
                or 'net::ERR' in l]
        note(f'check{" (network blocked)" if offline else ""}: screenshot {shot}' + (f'; {len(errs)} console error(s):\n    ' + '\n    '.join(errs[:10]) if errs
                                             else '; no console errors'))
    except subprocess.TimeoutExpired:
        note('check: Chrome timed out')
    finally:
        shutil.rmtree(prof, ignore_errors=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source'); ap.add_argument('-o', '--outdir', required=True)
    ap.add_argument('--files-dir'); ap.add_argument('--offline', action='store_true')
    ap.add_argument('--single-file', action='store_true'); ap.add_argument('--theme', choices=['light', 'dark'])
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    src = a.source
    if src.lower().endswith('.md'):
        if not shutil.which('pandoc'): sys.exit('a Markdown artifact needs pandoc to render (apt/brew install pandoc)')
        frag = subprocess.run(['pandoc', '-f', 'gfm', '-t', 'html5', src], capture_output=True, text=True, check=True).stdout
        frag = (f'<title>{html.escape(os.path.splitext(os.path.basename(src))[0])}</title>'
                '<style>body{max-width:72ch;margin:0 auto;padding:24px 16px}</style>\n' + frag)
    else:
        frag = open(src, encoding='utf-8').read()
    os.makedirs(a.outdir, exist_ok=True)
    served = HOST_WRAPPER.match(frag)
    if served:
        frag = served.group(1)
        note('source is the page as claude.ai serves it; unwrapped the host skeleton')
    full = re.match(r'\s*(<!doctype|<html)', frag, re.I)
    doc = frag if full else wrap(frag, a.theme)
    note('source was a full document of its own; kept its head' if full else 'rebuilt the page skeleton around the artifact')
    if a.files_dir:
        for dp, dn, fn in os.walk(a.files_dir):
            for f in fn:
                s = os.path.join(dp, f); rel = os.path.relpath(s, a.files_dir)
                if os.path.abspath(s) == os.path.abspath(src) or rel == 'index.html': continue
                if not a.single_file:
                    d = os.path.join(a.outdir, rel); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(s, d)
        if a.single_file: doc = inline_local(doc, a.files_dir)
        else: note(f'copied supporting files from {a.files_dir}')
    doc = add_mermaid(doc, a.offline)
    if a.offline:
        doc = inline_google_fonts(doc)
        doc = inline_cdn_scripts(doc)
        rest = sorted(set(re.findall(r'''(?:src|href)=["'](https?://[^"']+)''', doc)))
        rest = [u for u in rest if not re.search(r'<a\b[^>]*href=["\']' + re.escape(u), doc)]
        if rest: note('still loads from the network: ' + ', '.join(rest[:8]))
    report_runtime(doc)
    page = os.path.join(a.outdir, 'index.html')
    open(page, 'w', encoding='utf-8').write(doc)
    title = re.search(r'<title[^>]*>(.*?)</title>', doc, re.S | re.I)
    note(f'wrote {page} ({len(doc.encode()) / 1e6:.2f} MB)' + (f' - "{title.group(1).strip()}"' if title else ''))
    if a.check: check(page, a.outdir, a.offline)
    print('\n'.join('- ' + n for n in notes))

if __name__ == '__main__':
    main()
