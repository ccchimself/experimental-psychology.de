"""PDF downloads for the homepage: CV and publication list.

Called by build.py after the site folder (_site) has been assembled.

  cv-short-CCC.pdf      a two-page CV generated from the workbook
                        (or content/cv-short-CCC.pdf, if present)
  cv-CCC.pdf            1. content/cv-CCC.pdf, if present, is used as it is;
                        2. else content/cv-CCC.docx, if present, is converted;
                        3. else the CV is generated from the workbook data.
  publications-CCC.pdf  content/publications-CCC.pdf if present, else generated
                        from the publication data (always current).

Generated documents are printed with headless Chrome (installed on GitHub's
runners). If Chrome is missing, no PDF is made and the site simply has no
download links in that run; nothing else is affected.
"""
from __future__ import annotations

import functools
import http.server
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
from pathlib import Path

CHROMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]


def find_chrome() -> str | None:
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).exists():
        return env
    for c in CHROMES:
        p = shutil.which(c)
        if p:
            return p
    return None


def page_count(pdf: Path) -> int | None:
    try:
        data = pdf.read_bytes()
    except OSError:
        return None
    m = re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)
    if m:
        return max(int(x) for x in m)
    n = len(re.findall(rb"/Type\s*/Page\b(?!s)", data))
    return n or None


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def _serve(root: Path):
    handler = functools.partial(_Quiet, directory=str(root))
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _print(chrome: str, url: str, out: Path) -> bool:
    tmp_profile = tempfile.mkdtemp(prefix="chrome-")
    cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
           "--no-first-run", "--no-default-browser-check", f"--user-data-dir={tmp_profile}",
           "--run-all-compositor-stages-before-draw", "--virtual-time-budget=15000",
           "--no-pdf-header-footer", "--generate-pdf-document-outline",
           f"--print-to-pdf={out}", url]
    try:
        subprocess.run(cmd, check=True, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        print(f"pdf: Chrome failed for {out.name}: {exc}")
        return False
    finally:
        shutil.rmtree(tmp_profile, ignore_errors=True)
    return out.exists() and out.stat().st_size > 1000


def docx_to_html(path: Path) -> str | None:
    """Word -> HTML with pandoc (system pandoc or the pypandoc_binary package)."""
    try:
        exe = shutil.which("pandoc")
        if exe:
            return subprocess.run([exe, str(path), "-f", "docx", "-t", "html", "--wrap=none"],
                                  check=True, capture_output=True, text=True, timeout=120).stdout
        import pypandoc
        return pypandoc.convert_file(str(path), "html", extra_args=["--wrap=none"])
    except Exception as exc:
        print(f"pdf: could not convert {path.name}: {exc}")
        return None


def make_pdfs(env, ctx: dict, out_dir: Path, content_dir: Path) -> dict:
    """Write the PDFs into out_dir. Returns {"cv": {...}, "pubs": {...}} for the links."""
    result = {}
    jobs = []      # (key, filename, html or None, source file or None)
    cv_name, pub_name = "cv-CCC.pdf", "publications-CCC.pdf"

    if (content_dir / cv_name).exists():
        jobs.append(("cv", cv_name, None, content_dir / cv_name))
    elif (content_dir / "cv-CCC.docx").exists():
        body = docx_to_html(content_dir / "cv-CCC.docx")
        if body:
            jobs.append(("cv", cv_name, env.get_template("print/docx.html").render(
                **ctx, body=body, doc_title="Curriculum vitae", footer_label="Claus-Christian Carbon, Curriculum vitae"), None))
    if not any(j[0] == "cv" for j in jobs):
        jobs.append(("cv", cv_name, env.get_template("print/cv.html").render(
            **ctx, doc_title="Claus-Christian Carbon, Curriculum vitae", doc_kind="Curriculum vitae",
            footer_label="Claus-Christian Carbon, Curriculum vitae"), None))

    short_name = "cv-short-CCC.pdf"
    if (content_dir / short_name).exists():
        jobs.append(("cvshort", short_name, None, content_dir / short_name))
    else:
        jobs.append(("cvshort", short_name, env.get_template("print/cv-short.html").render(
            **ctx, doc_title="Claus-Christian Carbon, Short CV", doc_kind="Short CV",
            footer_label="Claus-Christian Carbon, Short CV"), None))

    if (content_dir / pub_name).exists():
        jobs.append(("pubs", pub_name, None, content_dir / pub_name))
    else:
        jobs.append(("pubs", pub_name, env.get_template("print/publications.html").render(
            **ctx, doc_title="Claus-Christian Carbon, Publications", doc_kind="Publications and talks",
            footer_label="Claus-Christian Carbon, Publications and talks"), None))

    chrome = find_chrome() if any(j[2] for j in jobs) else None
    tmp = out_dir / "_print"
    srv = None
    try:
        if chrome:
            tmp.mkdir(exist_ok=True)
            srv = _serve(out_dir)
        for key, name, page, src in jobs:
            target = out_dir / name
            if src is not None:
                shutil.copy2(src, target)
                ok = True
            elif chrome:
                (tmp / f"{key}.html").write_text(page, encoding="utf-8")
                ok = _print(chrome, f"http://127.0.0.1:{srv.server_address[1]}/_print/{key}.html", target)
            else:
                print(f"pdf: no Chrome found, {name} not made")
                ok = False
            if ok:
                result[key] = {"file": name, "pages": page_count(target),
                               "kb": round(target.stat().st_size / 1024)}
                print(f"pdf: {name} ({result[key]['pages']} pages)")
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)
    return result
