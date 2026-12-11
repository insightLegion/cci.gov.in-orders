"""Keep a copy of every order PDF as a GitHub release asset: free storage that is not in git and not on a box.

Runs in the private repo insightLegion/cci-pdfs (workflow `mirror`), with the code of this repo in code/. For each month it
asks the orders list (crawl.list_month), downloads each PDF that no release of the repo has yet (3 s between requests),
checks that it is a PDF, and uploads it with `gh release upload` to the release `pdfs-<year of the order date>`. The asset
name is the PDF's file name: the last part of `files[].url` in the records of cci-data. `index.jsonl` gives, for each
asset, the release, the order id, the size and the sha256. The months read in full go to `months-done.txt`; the next run
reads the other months and the last two again.

  python mirror_pdfs.py [YYYY-MM ...]     needs `gh` with GH_TOKEN, and GITHUB_REPOSITORY; works in the current folder
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from scrape_hub_client import LocalHub

import crawl

REPO = os.environ.get("GITHUB_REPOSITORY", "insightLegion/cci-pdfs")
ROOT = Path(".")


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def releases():
    """({release tag}, {asset name}) of the repo."""
    tags, names = set(), set()
    for line in gh("api", "--paginate", f"repos/{REPO}/releases?per_page=100", "--jq", '.[] | "\\(.id) \\(.tag_name)"').split("\n"):
        if line.strip():
            rid, tag = line.split()
            tags.add(tag)
            names |= set(gh("api", "--paginate", f"repos/{REPO}/releases/{rid}/assets?per_page=100", "--jq", ".[].name").split())
    return tags, names


def plan(rows, names):
    """[(release tag, asset name, url, order id)] for the PDFs of these list rows that no release has yet. Pure."""
    out, seen = [], set(names)
    for row in rows:
        _, rec = crawl.parse_row(row)
        for f in rec["files"]:
            name = f["url"].rsplit("/", 1)[-1]
            if name not in seen:
                seen.add(name)
                out.append((f"pdfs-{(rec['order_date'] or '0000')[:4]}", name, f["url"], rec["id"]))
    return out


def main(args):
    months = crawl.months_to_read(args, root=ROOT)
    tags, names = releases()
    hub, s = LocalHub(crawl.PROJECT, delay_ms=3000), requests.Session()
    s.headers["User-Agent"] = crawl.UA
    path = ROOT / "index.jsonl"
    index = {r["name"]: r for r in map(json.loads, path.read_text().splitlines())} if path.exists() else {}
    done, failed, n_files, n_bytes = [], [], 0, 0
    try:
        for month in months:
            if time.time() > crawl.DEADLINE:
                break
            rows = crawl.list_month(hub, s, month)
            time.sleep(3)
            if rows is None:                            # the list call shares a limit of 60 a minute with every visitor
                failed.append(month)
                print(f"{month}: orders list did not load", file=sys.stderr)
                time.sleep(60)
                continue
            ok = True
            with tempfile.TemporaryDirectory() as d:
                by_tag = {}
                for tag, name, url, oid in plan(rows, names & index.keys()):   # an asset missing from the index is sent again
                    r = s.get(url, timeout=300)
                    time.sleep(3)                       # lab rule 4: light on the site
                    if r.status_code == 404:            # the list names a file that the site does not have
                        continue
                    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                        ok = False
                        print(f"{month}: HTTP {r.status_code} {url}", file=sys.stderr)
                        continue
                    (Path(d) / name).write_bytes(r.content)
                    by_tag.setdefault(tag, []).append({"name": name, "release": tag, "order_id": oid, "url": url,
                                                       "bytes": len(r.content), "sha256": hashlib.sha256(r.content).hexdigest()})
                for tag, files in by_tag.items():
                    if tag not in tags:
                        gh("release", "create", tag, "-R", REPO, "--title", f"Order PDFs {tag[5:]}",
                           "--notes", "CCI antitrust order PDFs of this year (order date). index.jsonl maps them to orders.")
                        tags.add(tag)
                    gh("release", "upload", tag, "-R", REPO, "--clobber", *[str(Path(d) / f["name"]) for f in files])
                    for f in files:                     # only what is uploaded goes into the index
                        index[f["name"]] = f
                        names.add(f["name"])
                        n_files, n_bytes = n_files + 1, n_bytes + f["bytes"]
            (done if ok else failed).append(month)
    finally:
        path.write_text("".join(json.dumps(index[k], sort_keys=True) + "\n" for k in sorted(index)))
        md = ROOT / "months-done.txt"
        old = set(md.read_text().split()) if md.exists() else set()
        md.write_text("".join(m + "\n" for m in sorted(old | set(done))))
        print(f"months done {len(done)}, failed {len(failed)} {failed}; uploaded {n_files} PDFs, {n_bytes / 1e6:.0f} MB; "
              f"assets in all {len(index)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
