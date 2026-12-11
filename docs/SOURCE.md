# Source: CCI antitrust orders (catalogue id D06)

Research of 2026-12-11. All numbers come from the site's own list answers and files of that day.

## The source

- Owner: Competition Commission of India (CCI). The National Informatics Centre (NIC) hosts the site.
- Page: <https://www.cci.gov.in/antitrust/orders>.
- What it gives: every antitrust order of the CCI since 2010. Each order has a case number, the parties, the section of the
  Competition Act, 2002, the order date and one or more PDF files.
- Access: open. There is no login, no captcha and no bot check.
- The site answers from the box in Germany (HTTP 200 in 0.8 s) and through the Indian proxies. It is not an India-only site.
- `robots.txt` lets crawlers read `/antitrust/` and `/images/antitrustorder/`. It closes only the folders of pre-filing
  consultations, internships and stakeholder consultations.

## Pages and calls

| Call | What it does |
|---|---|
| `GET /antitrust/orders` | The orders page. It gives every visitor a CSRF token (`_token`) and a session cookie. |
| `POST /antitrust/orders/list` | The JSON call that fills the page's table (DataTables, server side). It needs the token, the cookie and the table's column list (without the column list the site answers 500). |
| `GET /images/antitrustorder/en/<file>.pdf` | The order PDFs. These are static files with `Last-Modified` and `ETag`. |
| `GET /antitrust/orders/details/<id>/<n>` | An HTML page that shows file `n` of order `id`. The scraper does not use it. |

The list call has five search tabs (`tab_type`):

- `orderdate`: `fromdate`, `todate` (the scraper uses this tab, one month per call);
- `casetype`: `case_type`, `case_year`, `case_no`;
- `parties`: `party_name`;
- `sectionwise`: `antitrust_categories_id` (6 = 26(1), 7 = 26(2), 8 = 26(6), 9 = 26(7), 16 = 26(9), 10 = 27, 11 = 33,
  14 = 48A, 19 = 48B; the rows also use 12 = "Other Orders");
- `freetext`: `searchString`.

Each row has these fields: `id`, `lang`, `case_no`, `type`, `description` (the parties or the subject), `antitrust_categories_id`,
`title` (the section, in HTML), `order_date`, `main_order_date` (dd/mm/yyyy), `file_content` (JSON: `title`, `file_name`,
`file_size` in KB) and `files` (HTML links).

## Limits and problems

- The list call has a limit of 60 calls a minute (`X-RateLimit-Limit: 60`). In a fast loop, 3 of 13 calls got HTTP 429
  "Too Many Attempts".
- The remaining count fell from 57 to 24 between two of our calls 10 s apart. Other visitors probably use the same limit.
- The PDFs and `robots.txt` have no limit headers.
- Paging is not stable. In 13 pages of 100 rows, one order came twice and one order did not come. One call per month
  (`length` 1000) gets each month whole: the most orders in one year is 124.
- The orders list stops at 2026-09-10 on 2026-12-11. The months 2026-10 to 2026-12 have no orders yet.
- Many orders of 2010 and 2011 are scans. The 4 sample PDFs of orders dated 2010 and 2011 have 2 to 6 characters of text.
  The 46 sample PDFs of orders dated 2012 to 2026 all have a text layer.

## Size on 2026-12-11

- The list total is 1,246 orders. The paged fetch gave 1,245 different ids (see "Paging" above).
- 1,391 PDF files, 1,420 MB in all. The median file is 327 KB. 23 files are larger than 10 MB. The largest is 88 MB.
- Files for each order: 1 file for 1,137 orders, 2 for 71, 3 for 28, 4 for 7, and no file for 2.
- Orders for each year:

  | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
  | 48 | 81 | 75 | 86 | 120 | 124 | 85 | 85 | 88 | 48 | 53 | 77 | 78 | 26 | 54 | 49 | 68 |

- Orders for each section: 26(2) 766, 27 167, 26(1) 144, 26(6) 92, "Other Orders" 60, 33 13, 26(9) 1, 48A 1, 26(7) 1.
  - Section 26(2) closes a case at the first look.
  - Section 26(1) sends a case to the Director General (DG) for investigation.
  - Section 26(6) closes a case after the DG report.
  - Section 27 is the final order after an investigation (a contravention, a penalty, or "cease and desist").
- How the cases started: information under Section 19(1)(a) 1,162; suo motu 37; reference under Section 19(1)(b) 33;
  MRTP cases 4; not clear 9.
- 34 list descriptions use the words "bid", "tender" or "cartel". 18 of these are Section 27 orders. The order text finds more
  cases than the descriptions: see the fields `bid_rigging_mentions`, `cartel_mentions` and `provisions` in the README.

## Terms of use

- Copyright policy (<https://www.cci.gov.in/contents/copyright>): "Material featured on Competition Commission of India (CCI)
  may be reproduced free of charge after taking proper permission by sending a mail to us." It also asks for an accurate
  copy and a clear source.
- Terms and conditions (<https://www.cci.gov.in/contents/termncond>): the content is not a statement of law. CCI and NIC
  accept no responsibility for its accuracy.
- Effect on this family: the data in git has facts about each order (case, parties, dates, sections, counts, ids, file
  hashes). It does not have the text of the orders or the PDFs. See "Decisions" in the README.

## Other data on the site (not in this family yet)

- Combination (merger) orders under Section 31: <https://www.cci.gov.in/combination/orders-section31>.
- Press releases: `/antitrust/press-release/details/<n>` (the home page links numbers 716 to 725).
- The list call gives only English orders (`lang` = `en`).
