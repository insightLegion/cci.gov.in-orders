# cci: antitrust orders of the Competition Commission of India

> **Moved on 2026-12-12.** This repo gets no more updates and its workflows are off. The code is in `s1d-labs/cci`. The data is in `ws_trideep` (schema `cci`) and the PDFs in trideep's bucket (`from-box/cci/pdfs/`). New orders go to the hub project `cci-antitrust-orders`.

This family collects the antitrust orders of the Competition Commission of India (CCI) from
<https://www.cci.gov.in/antitrust/orders> (catalogue id D06). For each order it keeps the site's own fields and the facts that
the order text shows: the parties, the subject, the sections of the Competition Act, 2002, how often the order says "bid rigging"
or "cartel", and the tender ids. The data gives confirmed cartels and bid-rigging cases, with the firms named, for the bid screens.

Owner: trideep. Research of the source: [docs/SOURCE.md](docs/SOURCE.md).

- Code: this repo, `insightLegion/cci.gov.in-orders` (public). On trideep's box: `~/cci.gov.in-orders` (also `~/work/cci`).
- Data: the private repo `insightLegion/cci-data`. Its workflow runs the code of this repo on GitHub's runners.
- PDFs: the private repo `insightLegion/cci-pdfs`, as release assets (one release for each year). Its workflow runs
  `mirror_pdfs.py` of this repo.

## Already in the lab (checked on 2026-12-11)

| Where | What is there | Count |
|---|---|---|
| Hub projects (`scrape_hub.projects`) | No project has the target cci.gov.in. | 0 |
| `tender_dash.sources` | No row for the CCI. The table lists 14 tender families. | 0 |
| The 53 repos of `s1d-labs` | No code for cci.gov.in. One research note: `overseer/research/bet3-bid-screens/ground-truth.md` lists CCI final orders on bid rigging, checked by hand on 2026-11-22. | 27 orders |
| `archive` family (sarthak) | One generic capture of www.cci.gov.in: `archive-reachable` (2026-11-06, 318 items) and `archive-deep` (2026-11-22, 645 items). The captures are in the `archive` database and bucket. The `trideep` role cannot read them, so it is not known if they hold the order PDFs. They have no parsed fields. | 1 capture |
| `nclt` family (sarthak) | `nclt-nclat-judgements` has NCLAT judgements with the category "Competition" (appeals against CCI orders). | 71 records |
| `ws_*` databases | No table about the CCI (search of the index catalogs). | 0 |

No other family has parsed fields of the CCI orders. The archive capture can hold some of the same PDFs: ask sarthak for
read access before a second download of the PDFs is a problem.

## What it collects

- One record for each antitrust order. On 2026-12-11 the site lists 1,246 orders from 2010 to 2026-09-10.
- The record id is the site's own order id (for example `1231`). A second run replaces the record with the same id.
- Fields:

  | Field | From | What |
  |---|---|---|
  | `id`, `lang`, `case_no`, `type`, `description`, `antitrust_categories_id` | list | The site's fields, with the HTML removed. `type` tells how the case started. `description` gives the parties or the subject. |
  | `section` | list | The section of the order: 26(1), 26(2), 26(6), 27, 33, 48A, or "Other Orders". |
  | `order_date`, `main_order_date` | list | Dates as YYYY-MM-DD. |
  | `files[]` | list and PDF | `title`, `url`, `size_kb` from the list. `bytes`, `sha256`, `last_modified`, `pages`, `text_chars` and `ocr_needed` from the PDF. `error` if pypdf cannot read the PDF. `stored` is the bucket key (pool mode only). `ocr_pages`, `ocr_chars`, `ocr_engine` after OCR; `ocr_error` if OCR failed. |
  | `in_re` | text | The subject after "In Re:" in suo motu and reference cases. It is empty in cases on information. |
  | `parties[]` | text | `role` (`Informant`, `OP-1`, `OP-2`, ...) and `name`, as page 1 prints them. A "Complainant" in a case from the MRTP Commission is an `Informant`. |
  | `provisions` | text | How often the order cites 3(1), 3(3)(a) to (d), 3(4), 4(1) and 4(2)(a) to (e). 3(3)(d) is bid rigging. |
  | `bid_rigging_mentions` | text | How often the text says "bid rigging", "collusive bid" or "cover bid". |
  | `cartel_mentions` | text | How often the text says "cartel". |
  | `tender_ids` | text | GePNIC tender ids, for example `2018_AGRUP_210583_1`. |
  | `tender_refs` | text | Tender numbers after "Tender No.", "Tender Notice No.", "Tender Enquiry No." or "NIT No.", as the order prints them (IREPS, PSU and NIT numbers). |
  | `gem_bids` | text | GeM bid numbers, for example `GEM/2024/B/4693332`. |
  | `cease_and_desist` | text | The order says "cease and desist". |

- Use the fields from the text as indicators. A Section 27 order that cites 3(3)(d) is a final order in a bid-rigging case.
  Only the order itself tells which parties the CCI found in contravention and which parties it cleared.

## Projects and tasks

| Project | Task | Target | Queue |
|---|---|---|---|
| `cci-antitrust-orders` | `crawl` (`crawl.py`) | www.cci.gov.in | 204 items: one for each month from 2010-01 to 2026-12, newest first |

`crawl.py` has three modes, and `ocr.py` reads the scans:

- `python crawl.py`: the pool task. The hub gives the months. The PDFs go to the family bucket under `pdf/` (or `ocr-needed/`
  for scans), and their text under `text/`.
- `python crawl.py --github [YYYY-MM ...]`: no hub. The records go to `$CCI_DATA/antitrust-orders/<year>.jsonl` (default
  `data/`, which git ignores), the PDF text to `$CCI_DATA/text/`, and the scans to `$CCI_SCANS`. With no months, it reads
  every month not in `months-done.txt`, and the last two months again.
- `python crawl.py --local [YYYY-MM ...]`: no hub. The records go to stdout.
- `python ocr.py [--max-minutes N]`: GitHub mode only. It reads each scan with tesseract (`apt install tesseract-ocr
  poppler-utils`), writes the text to `$CCI_DATA/ocr/`, and reads the order's fields again from that text.

## Data (GitHub mode, private repo)

The family is not on scrape.s1d.me yet. Until it is, the data goes to the private repo `insightLegion/cci-data`:

- `antitrust-orders/<year>.jsonl` (one order on each line), `months-done.txt`, `text/` (the PDF text) and `ocr/` (the OCR text).
- The `crawl` workflow of that repo runs each Monday and by hand. It takes the code from the `main` branch of this repo.
  One job reads the orders and then does the OCR. Details: the README of `cci-data`.
- To change the code that the workflow runs, push to `main` of this repo. The next run uses it.
- Size: about 1 KB of record and 12 KB of gzipped text for each order. The limit of a GitHub repo is about 1 GB.
- This repo (the code) has no data. The box keeps only a sparse clone of `cci-data` without the text (`~/work/cci-data`).
- The PDFs are in the private repo `insightLegion/cci-pdfs`, as release assets: `pdfs-2010` … `pdfs-2026` (year of the order
  date). Release assets are not in git and do not count toward the repo size. `index.jsonl` gives, for each PDF, the release,
  the order id, the size and the sha256. The asset name is the last part of `files[].url`.
- `python mirror_pdfs.py [YYYY-MM ...]` (in the `mirror` workflow of `cci-pdfs`): it downloads the PDFs that no release has
  yet, 3 s apart, and uploads them with `gh release upload`. It needs `gh` and `GITHUB_REPOSITORY`.

## How to check it

Make the venv once:

```
python3 -m venv ~/.venvs/cci
~/.venvs/cci/bin/pip install -r requirements.txt pytest "scrape-hub-client @ git+https://github.com/s1d-labs/runner@sdk-stable#subdirectory=sdk"
```

Then, in this folder:

1. Run the parsing tests: `~/.venvs/cci/bin/python -m pytest tests -q`.
2. Run the check: `myproxy run ~/.venvs/cci/bin/scrape-check --items 6`. Use 6 months: the newest months can have no orders yet.
3. Read `.scrape-check/records.jsonl`.
4. Read one month without the hub: `~/.venvs/cci/bin/python crawl.py --local 2026-09`.

On 2026-12-11 the check said OK with the last code: 0 failed, 0 warnings, 24 orders, the same 24 ids on the rerun.

## Check against known cases (2026-12-11)

The overseer note `research/bet3-bid-screens/ground-truth.md` lists 27 CCI final orders on bid rigging. A person checked
them by hand on 2026-11-22. This check compares the fields of this family with that list:

- All 27 orders are on the site, as 28 order ids (one order has two ids). All are Section 27 orders.
- The parser read the text of 26 of the 28 ids. It did not read two orders: #1 is a scan (82 pages, no text), and the check
  did not download the PDF of #2 (53,027 KB).
- All 26 cite 3(3)(d), all 26 say "bid rigging" or "cartel", and all 26 have parties.
- The note gives 20 tender numbers for 11 orders. `tender_ids` and `tender_refs` have 19 of them. The parser does not find
  the last one ("re-tendered vide TE2008000790"), because it has no "Tender No." before it.

The PDFs, the site's list of 1,246 orders and the script of this check are in the bucket:
`from-box/cci/samples-2026-12-11/` (44 files).

The same check on the full data of `cci-data` (2026-12-11, after OCR and a refresh of the fields):

- All 28 ids are stored, and all 28 have text. The text of #1 and #2 comes from OCR.
- All 28 cite 3(3)(d), and all 28 say "bid rigging" or "cartel".
- 27 of 28 have parties. #1 (`Suo Moto 02/2011`) has none: the CCI started the case itself, and page 1 has no list of
  parties. The order names the four firms in the body text only.
- `tender_ids` and `tender_refs` have 19 of the 20 tender numbers (as before).

## Decisions

1. **One project, antitrust orders only.** D06 is about bid rigging and cartels. The combination (merger) orders are not about
   cartels.
2. **One queue item is one month of order dates.** The paging of the list call is not stable (one order came twice and one
   did not come). One call for each month gets the month whole. A month has about 6 orders.
3. **Speed: 2 workers, 1 thread, 3,000 ms between requests.** Lab rule 4 asks for this. The list call also has a limit of
   60 calls a minute that all visitors share. A failed list call makes the task wait 60 s.
4. **No proxy.** The site answers from abroad. If GitHub's runners cannot reach it, set `proxy="IN"` in `family.py`.
5. **The health check reads `robots.txt`.** It is a static file, so the check does not use the list call's limit.
6. **pypdf reads the PDFs on the runner** (decision 2026-11-11). A PDF with less than 200 characters for each page gets
   `ocr_needed`. `ocr.py` reads it with tesseract on the GitHub runner (trideep, 2026-12-11): English, 300 dpi, grey, one
   page on each CPU. The fields of the order come again from the OCR text.
7. **GitHub mode in a private repo** (trideep, 2026-12-11): the hub cannot store records for a family that it does not know.
   The records and the text go to the private repo `insightLegion/cci-data`, not to this repo. The text is a copy of CCI
   material, and the records name private persons who gave information.
8. **The PDFs are GitHub release assets, not files in git** (trideep, 2026-12-11: "pdfs kept in github new repo if possible
   for free storage"). The PDFs are about 1,450 MB, more than the size that a repo should have. Release assets of the private
   repo `insightLegion/cci-pdfs` hold them at no cost and outside git. Each file can be up to 2 GB. Nothing is kept on the box.
   The crawl and the OCR run on GitHub's runners. In pool mode the PDFs and the text go to the bucket.
9. **No home addresses.** In a case on information, "In Re:" is followed by the informant's name and address. The subject
   stops before the first party name. The task clears `in_re` when it holds "Informant", "Opposite Party", a PIN code, "S/o"
   or "R/o" (lab rule 3). `parties` has names only. The test pages use made-up names and addresses for private persons.
   **Decision (trideep, 2026-12-11):** the names of private persons who gave information stay in `parties`, in each copy of
   the data. The public orders print these names.
10. **The party names are best effort.** The layout of page 1 changed over the years. The tests use page 1 of 18 orders
    (2009 to 2026, two of them from OCR text). Some 2010 orders print no role words: they get no parties. Some names come out cut (for example "The Secretary, Ministry of Electronics and Information"). A subject
    can stop at a blank line in the PDF (1 of the 38 pilot orders). A name match is an indicator only: link firms on CIN,
    GSTIN, PAN, LLPIN or DIN (lab rule 7).
11. **The weekly refresh is in the `crawl` workflow of `cci-data`.** The `setup` workflow has no schedule: the pool starts
    only when trideep runs it.

## What is not done

- The family is not on scrape.s1d.me. The setup workflow and a pool pilot did not run.
- The repo `s1d-labs/cci` does not exist. The code is in `insightLegion/cci.gov.in-orders`.
- The pool did not read the orders. The `crawl` workflow of `cci-data` read all 204 months (1,246 orders) on 2026-12-11, and
  OCR read the 215 scans. The `mirror` workflow of `cci-pdfs` copies the PDFs.
- No penalty amounts. The penalty tables change layout from order to order.
- No combination orders, press releases or Hindi orders.
- No links of the firms to MCA records (CIN, DIN).
- No weekly round for the pool (as `ROUND` in ppp-india).

## Put the family on the hub (steps for trideep)

1. Add the family on scrape.s1d.me, Runners, Families, "Add a family": name `cci`. The hub makes `s1d-labs/cci` from the
   template. It does not clone into `~/work/cci`, because that path exists (a link to `~/cci.gov.in-orders`).
2. Push this work (`f8558f0` is the template commit that this work starts from). The branch `hub` keeps `main` as it is:

   ```
   cd ~/cci.gov.in-orders
   git remote add family https://github.com/s1d-labs/cci
   git fetch family
   git branch hub main
   git rebase --onto family/main f8558f0 hub
   git push family hub:main
   ```

   If `scrape.json` has a conflict, keep this repo's file: `git checkout --theirs scrape.json`, `git add scrape.json`,
   `git rebase --continue`.
3. Look at the `check` workflow. It also shows if GitHub's runners reach cci.gov.in.
4. In `.github/workflows/crawl.yml` of `cci-data`, change the code repository to `s1d-labs/cci`. A checkout of a public
   repo needs no token.
5. For the pool (later): run Actions, `setup`, "Run workflow". Then look at the project on scrape.s1d.me.
