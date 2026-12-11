"""OCR of the scanned orders, for GitHub mode. It runs on a GitHub runner, not on a box (decision 2026-11-11).

crawl.py marks a PDF that has too little text for its pages (`ocr_needed`). For each such file without OCR text, this script
gets the PDF (the crawl's copy in $CCI_SCANS, else the site), makes a 300 dpi grey image of each page (pdftoppm) and reads it
with tesseract (English), one page per CPU. The text goes to $CCI_DATA/ocr/<name>.txt.gz. Then the order's fields (parties,
sections of the Act, words, tender numbers) are read again from its text, and the file gets `ocr_chars`, `ocr_pages` and
`ocr_engine`.

  python ocr.py [--max-minutes N]      starts no new PDF after N minutes (default 150); the next run goes on from there
  python ocr.py --refresh-all          no OCR and no requests: read the fields of every order again from text/ and ocr/
                                       (after a change of the parser)

Needs `apt install tesseract-ocr poppler-utils`. A scan that has OCR text is not read again: delete its file in ocr/ for that.
A file with `ocr_error` (404, or a PDF that pdftoppm cannot read) is left out until the crawl reads its month again.
"""
import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

import crawl


def name_of(f):
    return f["url"].rsplit("/", 1)[-1]


def read_gz(path):
    return gzip.decompress(path.read_bytes()).decode() if path.exists() else None


def todo(root):
    """[(record, [indexes of its files to OCR])] for each order with a scan that has no OCR text, or with OCR text that its
    record does not show yet (the crawl read the month again). Newest orders first."""
    out = []
    for path in sorted((root / "antitrust-orders").glob("*.jsonl")):
        for rec in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            scans = [i for i, f in enumerate(rec["files"]) if f.get("ocr_needed") and not f.get("ocr_error")]
            new = [i for i in scans if not (root / "ocr" / f"{name_of(rec['files'][i])}.txt.gz").exists()]
            if new or any("ocr_chars" not in rec["files"][i] for i in scans):
                out.append((rec, new))
    return sorted(out, key=lambda x: x[0].get("order_date") or "", reverse=True)


def refresh(root, rec, engine=None):
    """Read the order's fields again, from the OCR text of each file where there is one, else from its PDF text."""
    texts = []
    for f in rec["files"]:
        ocr = read_gz(root / "ocr" / f"{name_of(f)}.txt.gz")
        if ocr is not None:
            f["ocr_chars"] = len(ocr.strip())
            if engine:
                f["ocr_engine"] = engine
        texts.append(ocr if ocr is not None else read_gz(root / "text" / f"{name_of(f)}.txt.gz") or "")
    rec.update(crawl.derive("\n".join(texts), texts[0] if texts else ""))
    return rec


def ocr_pdf(path):
    """(text, pages) of a scanned PDF: each worker makes one page image and reads it, so a big scan needs little disk."""
    pages = int(next(x.split()[-1] for x in subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True,
                                                           check=True).stdout.splitlines() if x.startswith("Pages:")))
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}       # one page per CPU, not 4 threads per page

    with tempfile.TemporaryDirectory() as d:
        def page(i):
            img = f"{d}/p{i}"
            subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-singlefile", "-f", str(i), "-l", str(i), str(path), img],
                           check=True, capture_output=True)
            text = subprocess.run(["tesseract", img + ".png", "-", "-l", "eng"], capture_output=True, text=True, env=env).stdout
            os.unlink(img + ".png")
            return text

        with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
            return "\n".join(ex.map(page, range(1, pages + 1))), pages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutes", type=float, default=150)
    ap.add_argument("--refresh-all", action="store_true")
    a = ap.parse_args()
    deadline = time.time() + a.max_minutes * 60
    root, scans = crawl.ROOT, os.environ.get("CCI_SCANS")
    if a.refresh_all:
        recs = [refresh(root, json.loads(x)) for p in sorted(crawl.DATA.glob("*.jsonl"))
                for x in p.read_text(encoding="utf-8").splitlines()]
        crawl.merge(recs, [], root=crawl.DATA)
        print(f"fields read again for {len(recs)} orders; with parties {sum(1 for r in recs if r['parties'])}", file=sys.stderr)
        return 0
    engine = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.split("\n")[0].strip()
    s = requests.Session()
    s.headers["User-Agent"] = crawl.UA
    work, n_pdf, n_pages, errors = todo(root), 0, 0, 0
    print(f"orders to OCR or update: {len(work)}; {engine}", file=sys.stderr)
    for rec, idx in work:
        if time.time() > deadline or errors >= 3:
            break
        for i in idx:
            if time.time() > deadline:
                break
            f = rec["files"][i]
            local = Path(scans) / name_of(f) if scans else None
            with tempfile.TemporaryDirectory() as tmp:
                if not (local and local.exists()):
                    r = s.get(f["url"], timeout=300)
                    time.sleep(3)                       # lab rule 4: light on the site
                    if r.status_code == 404:
                        f["ocr_error"] = "HTTP 404"
                        continue
                    if r.status_code != 200:            # 3 failures in a row stop the run: a person looks first
                        errors += 1
                        print(f"HTTP {r.status_code}: {f['url']}", file=sys.stderr)
                        time.sleep(60)
                        continue
                    local = Path(tmp) / name_of(f)
                    local.write_bytes(r.content)
                errors = 0
                t0 = time.time()
                try:
                    text, pages = ocr_pdf(local)
                except Exception as e:                  # a broken PDF stays broken: keep the reason, go on
                    f["ocr_error"] = f"{type(e).__name__}: {e}"[:200]
                    continue
            (root / "ocr").mkdir(parents=True, exist_ok=True)
            (root / "ocr" / f"{name_of(f)}.txt.gz").write_bytes(gzip.compress(text.encode(), mtime=0))
            f["ocr_pages"] = pages
            n_pdf, n_pages = n_pdf + 1, n_pages + pages
            print(f"{rec['id']} {name_of(f)}: {pages} pages, {len(text.strip())} chars, {time.time() - t0:.0f} s", file=sys.stderr)
        crawl.merge([refresh(root, rec, engine)], [], root=crawl.DATA)
    left = len(todo(root))
    print(f"OCR: {n_pdf} PDFs, {n_pages} pages; orders still to do: {left}", file=sys.stderr)
    return 1 if errors >= 3 else 0


if __name__ == "__main__":
    sys.exit(main())
