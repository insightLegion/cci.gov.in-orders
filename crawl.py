"""The cci `crawl` task: antitrust orders of the Competition Commission of India (https://www.cci.gov.in/antitrust/orders).

One queue item = one month of order dates. The task asks the orders list for that month (the same JSON call the page makes),
downloads each order PDF, reads its text with pypdf and stores one record per order: the site's own fields, plus fields read
from the text (the "In Re" subject, the parties named on page 1, the sections of the Act cited, how often the order says
"bid rigging" or "cartel", and GePNIC / GeM tender ids). A scan (no text layer) gets `ocr_needed`; ocr.py reads it.

  python crawl.py                      pool task: the hub gives the months; PDFs and their text go to the family's bucket
  python crawl.py --github [YYYY-MM…]  no hub: records to $CCI_DATA/antitrust-orders/<year>.jsonl, text to $CCI_DATA/text/,
                                       scans to $CCI_SCANS (a runner folder, for ocr.py); no PDFs in git
  python crawl.py --local [YYYY-MM…]   no hub: records to stdout
"""
import gzip
import hashlib
import html
import io
import json
import logging
import os
import re
import sys
import tempfile
import time
from calendar import monthrange
from pathlib import Path

import pypdf
import requests
from scrape_hub_client import HubClient, LocalHub, timed_get, timed_post

from family import MONTHS

SITE = os.environ.get("SITE", "https://www.cci.gov.in")
PROJECT = os.environ.get("SCRAPE_POOL_PROJECT", "cci-antitrust-orders")
DEADLINE = time.time() + float(os.environ.get("SCRAPE_MAX_HOURS", "1")) * 3600 - 120
UA = "s1d-labs scraper (https://github.com/s1d-labs)"
ROOT = Path(os.environ.get("CCI_DATA") or Path(__file__).parent / "data")    # GitHub mode: the private data repo
DATA = ROOT / "antitrust-orders"
COLUMNS = ["DT_RowIndex", "case_no", "description", "type", "main_order_date", "order_date", "files"]   # the page's table
logging.getLogger("pypdf").setLevel(logging.ERROR)      # these PDFs make pypdf warn about every repeated /MediaBox

TERMS = {"bid_rigging_mentions": re.compile(r"bid[\s-]*rigg|collusive[\s-]+bid|cover[\s-]+bid", re.I),
         "cartel_mentions": re.compile(r"cartel", re.I)}
PROVISION = re.compile(r"(?<![\d(])([34])\s*\(\s*([1-4])\s*\)(?:\s*\(\s*([a-e])\s*\))?")   # 3(3)(d) = bid rigging
GEPNIC_ID = re.compile(r"\b20\d\d_[A-Z][A-Z0-9]{1,15}_\d{3,9}_\d{1,2}\b")
GEM_ID = re.compile(r"\bGEM/20\d\d/[BR]/\d{4,10}\b", re.I)
TENDER_REF = re.compile(r"\b(?:e-?)?(?:tender|NIT)(?:\s+(?:notice|enquiry|inquiry))?\s*(?:no|number|id)s?\.?\s*[:.]?\s*"
                        r"([A-Z0-9][A-Z0-9/_.()-]{3,40})", re.I)                  # "Tender Notice No. 37/2013-14"
ROLE = re.compile(r"\b(Informant|Complainant|Opposite\s+Part(?:y|ies))\b", re.I)  # "Complainant": MRTP cases (2009, 2010)
ROLE_AT_END = re.compile(r"^(.*?)[\s,.…(]*\b(Informant|Complainant|Opposite\s+Part(?:y|ies))\s*(?:No\.?|-)?\s*(\d+|[IVX]+\b)?"
                         r"(?:\s*/\s*OP-?\s*\d+)?\s*\)?\s*$", re.I)              # "Opposite Party No. 1 / OP-1", "X (Opposite Party No.1)"
ROLE_FIRST = re.compile(r"^((?i:informants?|complainants?|opp(?:osite)?\.?\s*part(?:y|ies)))\s*(?:No\.?\s*(\d+))?\s*[:.-]?\s+"
                        r"([A-Z].{2,})$")                                        # 2010: "informant X Ltd., Mumbai", "Opp. party Y"
FILED_BY = re.compile(r"^Information\s+filed\s+by\s*:?\s*(.*)$", re.I)        # 2011: "Information Filed By:" / "Mr. X"
NAMEY = re.compile(r"^(?:\(?\d+\)?[.)]+\s*)?M/s\b|^\(?\d+\)?[.)]+\s", re.I)          # "M/s X", "1. X": the line names a party
ADDRESSY = re.compile(r"\d|\b(?:Road|Marg|Nagar|Floor|Sector|Area|Estate|Street|Lane|Block|Colony|Complex|Tower|Plot|P\.\s?O)\b", re.I)
TITLE_ONLY = re.compile(r"^(?:The\s+)?(?:[A-Z][a-z]+\s+){0,2}(?:Secretary|Director|Commissioner|Registrar|Controller|Chairman"
                        r"|Chairperson|Manager|Engineer|Officer|Collector)$")    # "Secretary" over "Department of X": not a name alone
ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10"}
NOT_PARTY = re.compile(r"^(?:And|With|Versus|Vs?\.?|In\s+Re\s*:?|In the matter of\s*:?|Against\s*:?|Competition Commission of India"
                       r"|Public Version)$|^Dated?\b|Page \d+ of \d+|^(?:Suo[- ]?Mot[ou]|Ref(?:erence)?\.?|Case)\b.*\bNo\b|^File\s+No\b"
                       r"|^\(?OP[-\s]*\d+\)?$|^Information\s+against\b", re.I)           # "(OP-1)" under "Opposite Party No. 1"
FOR_OP = re.compile(r"\bFor\s+(\S[^():]{1,150}?)\s*\(\s*OP[-\s]*(\d+)\s*\)")       # "For M/s X and\nSons (OP-3)": names wrap
NOT_NAME = re.compile(r"^(?:[^A-Z0-9]|(?:Advocates?|Counsel)(?:\s+(?:for|on|of|appearing)\b|$)|Appearance|OP[-\s]*\d)|\b(?:the|of|by|for|and|on|in|to)$|\d{3}\s?\d{3}|^\d+[,/ -]")
IN_RE = re.compile(r"(?:^|\n)[ \t]*(?:In\s+Re\b\s*:?|Re\s*:)\s*(.+?)"                   # "In Re:" or "Re:" opens a line
                   r"(?=\n[ \t]*\n|\n[ \t]*(?:CORAM|Against|And[ \t]*\n|M/s|Appearance|Present|For\s|\(?\d+[.)]))", re.I | re.S)


def parse_row(row):
    """(record id, record) for one row of the orders list: the site's own fields, HTML removed, dates as ISO. Pure."""
    iso = lambda d: "-".join(reversed(d.split("/"))) if d else None      # 16/12/2025 -> 2025-12-16
    files = json.loads(html.unescape(row.get("file_content") or "[]"))
    return str(row["id"]), {
        "id": row["id"], "lang": row.get("lang"),
        "case_no": html.unescape(row.get("case_no") or "").strip(),
        "type": re.sub(r"\s+", " ", html.unescape(row.get("type") or "")).strip(),
        "description": html.unescape(row.get("description") or "").strip(),
        "section": re.sub(r"<[^>]+>", "", row.get("title") or "").strip(),
        "antitrust_categories_id": row.get("antitrust_categories_id"),
        "order_date": iso(row.get("order_date")), "main_order_date": iso(row.get("main_order_date")),
        "files": [{"title": html.unescape(f.get("title") or "").strip(), "url": f"{SITE}/{f['file_name'].lstrip('/')}",
                   "size_kb": float(str(f.get("file_size") or 0).replace(",", ""))} for f in files if f.get("file_name")],
    }


def parties(first):
    """[{role, name}] of the parties that page 1 of an order names, as printed (best effort). Pure.

    The block before CORAM gives a role at the end of a line: on the name's own line ("M/s X ... Opposite Party No. 1"), or
    after the name and address lines (then the block's first line is the name). Orders without that block name the parties in
    the appearances: "For M/s X (OP-1)"."""
    head = re.split(r"\n\s*(?:(?:CORAM|Coram|ORDER)\b|Order\s+under\b|Present\s*:)", first[:8000], maxsplit=1)[0]
    out, block, subject, filed_by = [], [], "", False

    def add(kind, name, no=None):
        name = re.sub(r"^\(?\d+\)?[.)]*\s*", "", name or "").strip(" ,.:;…")    # "1). M/s X", "1. M/s X", "(1)X"
        role = kind + (f"-{no}" if no else "")
        if name and not NOT_NAME.search(name) and {"role": role, "name": name} not in out:
            out.append({"role": role, "name": name})

    kind = lambda word: "OP" if word.lower().startswith("opp") else "Informant"
    for line in head.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            subject = ""
            continue
        m = ROLE_AT_END.match(line)
        if not m and (filed_by or (f := ROLE_FIRST.match(line)) or (g := FILED_BY.match(line))):
            if filed_by:
                add("Informant", re.split(r"\s+Through\s", line)[0])   # "Prints India <tab> Through Mr X": counsel column
            elif f and NOT_PARTY.search(f.group(3)):
                filed_by, block = kind(f.group(1)) == "Informant", []   # "Informant: <tab> Date of Order: …": name on the next line
                continue
            elif f:
                add(kind(f.group(1)), f.group(3), f.group(2))
            elif g.group(1):
                add("Informant", g.group(1))
            filed_by, block = bool(not filed_by and not f and not g.group(1)), []
            continue
        if not m:
            if re.match(r"(?:In\s+Re\b|Re\s*:)\s*:?\s*\S", line, re.I) or re.search(r"(?:\b(?:by|of|and|in|the|for|to)|&)$", subject):
                subject, block = line, []               # "In Re: Alleged cartelisation … by" / "HPCL": the subject, not a party
                continue
            subject = ""
            block = [] if NOT_PARTY.search(line) else block + [line]
            continue
        name = m.group(1)
        if block and (not name or not NAMEY.match(name) and (NAMEY.match(block[0]) or ADDRESSY.search(name) and not
                      ADDRESSY.search(block[0]) or not ADDRESSY.search(block[0]) and any(ADDRESSY.search(x) for x in block[1:]))):
            # the role closes a block of name and address lines ("1. M/s X" / "309, Road, Mumbai  Opposite Party No. 1"):
            # the name opens the block
            name, nxt = block[0], (block[1] if len(block) > 1 else "")
            if nxt and (re.search(r"(?:\bof|\band|&)$", name) or name.endswith(",") and not ADDRESSY.search(nxt)
                        and not nxt.startswith("Through")):
                name = f"{name} {nxt}"                  # the name runs on after "…Planning," or "…of"
            elif nxt and TITLE_ONLY.match(name) and not ADDRESSY.search(nxt):
                name = f"{name}, {nxt}"                 # "Secretary" / "Department of Food & Civil Supplies"
        elif name and block and (name.count(")") > name.count("(") or re.search(r"(?:&|\band|\bof)$", block[-1])):
            name = block[-1] + " " + name               # "PDA Trade Fairs (A division of X &" / "Associates Pvt. Ltd.) .. Informant"
        add(kind(m.group(2)), name, ROMAN.get((m.group(3) or "").upper(), m.group(3)))
        block = []
    roles = {p["role"] for p in out}
    for name, no in FOR_OP.findall(first[:6000]):
        name = re.sub(r"\s+", " ", name).strip(" ,.:;")
        if f"OP-{no}" not in roles and not NOT_NAME.search(name):
            out.append({"role": f"OP-{no}", "name": name})
            roles.add(f"OP-{no}")
    return out


def derive(text, first):
    """Fields read from an order's text; `first` is the text of its main PDF (page 1 names the parties). Pure."""
    m, named = IN_RE.search(first[:6000]), parties(first)
    in_re = None
    if m:
        lines = [re.sub(r"\s+", " ", x).strip() for x in m.group(1).splitlines()]
        # the parties can follow the subject with no blank line ("…tenders by" / "HPCL" / "Allampally Brothers Ltd."): stop there
        cut = next((i for i, x in enumerate(lines) if any(p["name"] in x for p in named)), len(lines))
        in_re = " ".join(lines[:cut]).strip() or None
    # in a case on information, "In Re:" is followed by the informant's name and address, not a subject: never keep that
    if in_re and (ROLE.search(in_re) or re.search(r"\b\d{3}\s?\d{3}\b|\b[SDWRC]/o\b", in_re) or any(p["name"] in in_re for p in named)):
        in_re = None
    provisions = {}
    for a, b, c in PROVISION.findall(text):
        k = f"{a}({b})" + (f"({c})" if c else "")
        provisions[k] = provisions.get(k, 0) + 1
    return {"in_re": in_re,
            "parties": named,
            "provisions": dict(sorted(provisions.items())),
            **{k: len(r.findall(text)) for k, r in TERMS.items()},
            "tender_ids": sorted(set(GEPNIC_ID.findall(text))),
            "tender_refs": sorted({re.sub(r"^([^(]*)\)$", r"\1", r.rstrip(".,-/(")) for r in TENDER_REF.findall(text)
                                   if re.search(r"\d", r)}),                    # IREPS, PSU and NIT numbers as printed
            "gem_bids": sorted({g.upper() for g in GEM_ID.findall(text)}),
            "cease_and_desist": bool(re.search(r"cease\s+and\s+desist", text, re.I))}


def list_month(hub, s, month):
    """The site's rows for one month of order dates, or None when the site refuses or the answer is not whole."""
    y, m = map(int, month.split("-"))
    form = {"draw": 1, "start": 0, "length": 1000, "order[0][column]": 0, "order[0][dir]": "desc", "search[value]": "",
            "search[regex]": "false", "tab_type": "orderdate", "fromdate": f"{month}-01", "todate": f"{month}-{monthrange(y, m)[1]}"}
    for i, c in enumerate(COLUMNS):                     # without the column list the site answers 500
        form |= {f"columns[{i}][data]": c, f"columns[{i}][name]": c, f"columns[{i}][searchable]": "true",
                 f"columns[{i}][orderable]": "true", f"columns[{i}][search][value]": "", f"columns[{i}][search][regex]": "false"}
    for _ in range(2):                                  # once more with a new token when the site's session ended (419)
        if not getattr(s, "csrf", None):                # the CSRF token the orders page gives every visitor, with its cookie
            r = timed_get(hub, s, SITE + "/antitrust/orders", timeout=60)
            t = r is not None and r.status_code == 200 and re.search(r'name="_token" type="hidden" value="([^"]+)"', r.text)
            if not t:
                return None
            s.csrf = t.group(1)
        r = timed_post(hub, s, SITE + "/antitrust/orders/list", data={**form, "_token": s.csrf}, timeout=60,
                       headers={"X-CSRF-TOKEN": s.csrf, "X-Requested-With": "XMLHttpRequest", "Referer": SITE + "/antitrust/orders"})
        if r is None or r.status_code != 419:
            break
        s.csrf = None
    try:
        d = r.json() if r is not None and r.status_code == 200 else {}
    except ValueError:                                  # an HTML page in place of JSON: the session ended without a 419
        d = {}
    rows = d.get("data") or []
    if "data" not in d or d.get("recordsTotal") != len(rows):  # one page of 1000 holds any month (the most is 124 a year)
        s.csrf = None                                   # the next month starts with a new token
        return None
    return rows


def to_bucket(hub, f, name, body, text):
    """Pool mode: the PDF to the family bucket (pdf/ or ocr-needed/), its text to text/."""
    up = [(f"{'ocr-needed' if f['ocr_needed'] else 'pdf'}/{name}", body, "application/pdf")]
    if text.strip():
        up.append((f"text/{name}.txt.gz", gzip.compress(text.encode()), "application/gzip"))
    f["stored"] = hub.upload_many(up)[0]["key"]


def to_files(root, scans=None):
    """GitHub mode: the text to <root>/text/<name>.txt.gz; the PDF of a scan to the folder `scans` (for ocr.py)."""
    def store(hub, f, name, body, text):
        if text.strip():
            (root / "text").mkdir(parents=True, exist_ok=True)
            (root / "text" / f"{name}.txt.gz").write_bytes(gzip.compress(text.encode(), mtime=0))   # same text, same bytes
        if scans and f["ocr_needed"]:
            Path(scans).mkdir(parents=True, exist_ok=True)
            (Path(scans) / name).write_bytes(body)
    return store


def read_order(hub, s, rec, store=None):
    """Download the order's PDFs and add what their text shows to `rec`; `store` keeps the PDF and the text. False when a
    PDF did not load."""
    texts = []
    for f in rec["files"]:
        r = timed_get(hub, s, f["url"], timeout=300)    # the biggest PDF is 88 MB (a scan)
        if r is not None and r.status_code == 404:      # the list names a file that the site does not have: keep the order
            f["error"] = "HTTP 404"
            texts.append("")
            continue
        if r is None or r.status_code != 200:
            return False
        body, name = r.content, f["url"].rsplit("/", 1)[-1]
        try:
            pdf = pypdf.PdfReader(io.BytesIO(body))
            f["pages"], text = len(pdf.pages), "\n".join(p.extract_text() or "" for p in pdf.pages)
        except Exception as e:                          # a broken PDF stays broken on a retry: keep its hash and the reason
            f["pages"], text, f["error"] = None, "", f"{type(e).__name__}: {e}"[:200]
        chars = len(text.strip())
        f.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), last_modified=r.headers.get("Last-Modified"),
                 text_chars=chars, ocr_needed=bool(f["pages"]) and chars < 200 * f["pages"])   # text pages hold ~2,000 chars
        if store:
            store(hub, f, name, body, text)
        texts.append(text)
        time.sleep(max(0.5, hub.settings.get("delay_ms", 0) / 1000))
    rec.update(derive("\n".join(texts), texts[0] if texts else ""))
    return True


def run(hub, store=None):
    """Claim months, read their orders, store one record per order, until the queue is empty or the time is up."""
    s = requests.Session()
    s.headers["User-Agent"] = UA
    try:
        while time.time() < DEADLINE:
            if hub.settings.get("paused"):
                time.sleep(30)                          # the hub holds us (site down, or the family owner paused it)
                continue
            items = hub.claim(1, steal=True, retry_failed=True)
            if not items:
                break
            key, month = items[0]["key"], items[0]["payload"]["month"]
            rows = list_month(hub, s, month)
            if rows is None:
                hub.complete([key], "failed", error="orders list did not load")
                time.sleep(60)                          # the list call shares a limit of 60 a minute with every visitor
                continue
            n = 0
            for row in rows:
                rid, rec = parse_row(row)
                if not read_order(hub, s, rec, store):
                    break
                hub.record(rid, rec)
                n += 1
            if n < len(rows):
                hub.complete([key], "failed", error=f"an order PDF did not load ({n} of {len(rows)} orders read)")
                continue
            hub.complete([key], "done", fetched=n)
            time.sleep(max(0.5, hub.settings.get("delay_ms", 0) / 1000))
        hub.close()
    except BaseException as e:
        hub.close("failed", f"{type(e).__name__}: {e}"[:200])
        raise


def merge(records, months_done, root=DATA):
    """Fold records into <root>/<year>.jsonl (one order per line, sorted by id; a new version replaces the old one) and add
    the months read in full to <root>/months-done.txt."""
    root.mkdir(parents=True, exist_ok=True)
    by_year = {}
    for r in records:
        by_year.setdefault((r["order_date"] or "0000")[:4], {})[r["id"]] = r
    for year, new in by_year.items():
        path = root / f"{year}.jsonl"
        old = {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())} if path.exists() else {}
        old.update(new)
        path.write_text("".join(json.dumps(old[k], ensure_ascii=False, sort_keys=True) + "\n" for k in sorted(old)), encoding="utf-8")
    done = root / "months-done.txt"
    have = set(done.read_text().split()) if done.exists() else set()
    done.write_text("".join(m + "\n" for m in sorted(have | set(months_done))))


def months_to_read(args, root=DATA):
    """The months given, else every month not read in full yet (newest first) and the last two again (new orders)."""
    if bad := [a for a in args if a not in MONTHS]:
        sys.exit(f"not a month from {MONTHS[0]} to {MONTHS[-1]} (YYYY-MM): {' '.join(bad)}")
    done = root / "months-done.txt"
    have = set(done.read_text().split()) if done.exists() else set()
    return args or [m for m in reversed(MONTHS) if m not in have or m in MONTHS[-2:]]


def github(months):
    """Run the task on these months without the hub and fold the records into $CCI_DATA. Exit code 1 when a month failed."""
    with tempfile.TemporaryFile("w+", encoding="utf-8") as out:
        hub = LocalHub(PROJECT, delay_ms=3000, items=[{"key": m, "payload": {"month": m}} for m in months], out=out)
        try:
            run(hub, to_files(ROOT, os.environ.get("CCI_SCANS")))
        finally:                                        # keep what was read, also when the time ran out or a signal came
            out.seek(0)
            merge([json.loads(line)["data"] for line in out], hub.done)
            print(f"months done {len(hub.done)}, failed {len(hub.failed)}; orders {hub.records}; counters {hub.counts}", file=sys.stderr)
    return 1 if hub.failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--github"]:
        sys.exit(github(months_to_read(sys.argv[2:])))
    elif sys.argv[1:2] == ["--local"]:
        run(LocalHub(PROJECT, delay_ms=3000, items=[{"key": m, "payload": {"month": m}} for m in sys.argv[2:] or MONTHS[-1:]]))
    else:
        run(HubClient(PROJECT, job_index=int(os.environ.get("SCRAPE_JOB_INDEX", "0")),
                      total_jobs=int(os.environ.get("SCRAPE_TOTAL_JOBS", "1"))), to_bucket)
