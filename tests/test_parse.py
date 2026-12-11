"""Parsing tests on saved answers and text excerpts of real orders: fast, no network."""
import json
from pathlib import Path

import crawl

PAGES = Path(__file__).parent / "pages"


def text(name):
    return (PAGES / name).read_text(encoding="utf-8")


def test_list_row_keeps_the_sites_fields():
    rows = json.loads(text("list-2025-12.json"))["data"]
    rid, rec = crawl.parse_row(rows[0])
    assert rid == "1216" and rec["id"] == 1216                          # the site's own id: stable across runs
    assert rec["case_no"] == "14/2025 with 16/2025" and rec["section"] == "Section 26(2)"
    assert rec["order_date"] == "2025-12-16" and rec["main_order_date"] == "2025-12-16"
    assert "&amp;" not in rec["description"] and rec["description"].startswith("ILD Housing Projects")
    assert rec["files"] == [{"title": "Order", "url": "https://www.cci.gov.in/images/antitrustorder/en/order1765884008.pdf",
                             "size_kb": 389.74}]
    assert crawl.parse_row({**rows[0], "file_content": '[{"title":"x","file_name":"images/a.pdf","file_size":"1,214.78"}]'})[1][
        "files"][0]["size_kb"] == 1214.78


def test_bid_rigging_order_gives_parties_subject_and_sections():
    t = text("text-sm-03-2021-assam.txt")
    d = crawl.derive(t, t)
    assert d["in_re"].startswith("Alleged bid rigging in Tenders invited by Assam Police Housing Corporation")
    assert len(d["parties"]) == 17 and d["parties"][0] == {"role": "OP-1", "name": "M/s Purbanchal Enterprise"}
    assert d["parties"][-1] == {"role": "OP-17", "name": "M/s Kamakhya Electricals"}
    assert d["provisions"]["3(3)(d)"] >= 1 and d["bid_rigging_mentions"] >= 5


def test_wrapped_names_and_gepnic_tender_ids():
    t = text("text-sm-01-2020-up.txt")
    d = crawl.derive(t, t)
    names = {p["role"]: p["name"] for p in d["parties"]}
    assert names["OP-3"] == "M/s Siddhi Vinayak and Sons"               # "For M/s Siddhi Vinayak and\nSons (OP-3)"
    assert names["OP-9"] == "M/s Chaitanya Business Outsourcing Pvt. Ltd" and len(names) == 9
    assert d["tender_ids"] == ["2018_AGRUP_210583_1", "2018_AGRUP_212591_1"]
    assert d["in_re"].startswith("Alleged bid-rigging in E-Tenders invited by the Department of Agriculture")


def test_reference_case_has_an_informant_and_no_subject():
    t = text("text-ref-01-2021-dgos.txt")
    d = crawl.derive(t, t)
    assert d["in_re"] is None                                           # "In Re:" is followed by the parties
    assert d["parties"] == [{"role": "Informant", "name": "CP Cell, Master General of Ordnance Service"},
                            {"role": "OP-1", "name": "M/s KKK Mills"},
                            {"role": "OP-2", "name": "M/s Sankeshwar Synthetics Pvt. Ltd"}]


def test_party_layouts_of_other_years():
    p = lambda name: [(x["role"], x["name"]) for x in crawl.parties(text(name))]
    assert p("text-14-2025-role-own-line.txt")[:3] == [            # the role on its own line, after the name and address
        ("Informant", "ILD Housing Projects Private Limited"),
        ("OP-1", "Department of Town and Country Planning, Government of Haryana"),
        ("OP-2", "Haryana Shehri Vikas Pradhikaran")]
    assert p("text-43-2019-role-same-line.txt") == [                # "Opposite Party 1"; office bearers after CORAM are left out
        ("Informant", "XYZ (Confidential)"), ("OP-1", "Maharashtra Wine Merchants Association"),
        ("OP-2", "Pune District Wine Merchants Association"), ("OP-3", "Association of Progressive Liquor Vendors"),
        ("OP-4", "Pimpri Chinchwad Liquor Dealers Association")]
    assert p("text-48-2012-old-layout.txt") == [                    # a wrapped name and ".. Informant" leaders
        ("Informant", "PDA Trade Fairs (A division of Pradeep Deviah & Associates Pvt. Ltd.)"),
        ("OP", "India Trade Promotion Organization")]
    assert p("text-62-2013-roman-numbers.txt") == [                 # "1). M/s X ... Opposite party -I"
        ("Informant", "Federation of Indian Publishers"), ("OP-1", "M/s A.H. Wheeler and Co. Pvt. Ltd"),
        ("OP-2", "Ministry of Railways, Government of India")]


def test_no_address_in_the_subject():
    # made-up names: in a case on information, "In Re:" is followed by the informant and the address
    t = "In Re:\nMr. A. Example\nHouse 1, Some Road, Delhi - 110001\n\nAnd\n\nExample Traders Limited   Opposite Party\n"
    assert crawl.derive(t, t)["in_re"] is None
    t = "In Re:\nB. Example S/o C. Example, R/o Example house, Thrissur\n\nAnd\n"
    assert crawl.derive(t, t)["in_re"] is None
    for name in ("text-14-2025-role-own-line.txt", "text-43-2019-role-same-line.txt"):
        assert crawl.derive(text(name), text(name))["in_re"] is None


def test_a_scan_gives_empty_fields():
    assert crawl.derive("", "") == {"in_re": None, "parties": [], "provisions": {}, "bid_rigging_mentions": 0,
                                    "cartel_mentions": 0, "tender_ids": [], "gem_bids": [], "cease_and_desist": False}


class Answer:
    def __init__(self, status, body=""):
        self.status_code, self.text, self.content, self.headers = status, body, body.encode(), {}

    def json(self):
        return json.loads(self.text)


class Site:
    """A stand-in session: GET gives the orders page (or a planned answer for a URL); POST gives the planned answers in order."""
    def __init__(self, posts=(), gets=None):
        self.posts, self.gets, self.calls = list(posts), gets or {}, []

    def request(self, method, url, **kw):
        self.calls.append((method, url))
        if method == "POST":
            return self.posts.pop(0)
        return self.gets.get(url) or Answer(200, '<input name="_token" type="hidden" value="t">')


def test_list_call_renews_the_token_and_refuses_html():
    good = Answer(200, json.dumps({"recordsTotal": 1, "data": [{"id": 1}]}))
    s = Site([Answer(419), good])                                       # the session ended: a new token, then the rows
    assert crawl.list_month(None, s, "2025-12") == [{"id": 1}] and [m for m, _ in s.calls] == ["GET", "POST", "GET", "POST"]
    s = Site([Answer(200, "<html>orders</html>")])                    # an HTML page in place of JSON
    assert crawl.list_month(None, s, "2025-12") is None and s.csrf is None
    s = Site([Answer(200, json.dumps({"recordsTotal": 2, "data": [{"id": 1}]}))])
    assert crawl.list_month(None, s, "2025-12") is None               # not the whole month


def test_a_missing_pdf_keeps_the_order():
    url = "https://www.cci.gov.in/images/antitrustorder/en/gone.pdf"
    rec = {"files": [{"title": "Order", "url": url, "size_kb": 1.0}]}
    assert crawl.read_order(crawl.LocalHub(delay_ms=0), Site(gets={url: Answer(404)}), rec, upload=False)
    assert rec["files"][0]["error"] == "HTTP 404" and rec["parties"] == [] and rec["in_re"] is None
    assert not crawl.read_order(crawl.LocalHub(delay_ms=0), Site(gets={url: Answer(503)}), rec, upload=False)   # retry later


def test_merge_replaces_by_id_and_keeps_months(tmp_path):
    a = {"id": 7, "order_date": "2025-12-11", "v": 1}
    b = {"id": 3, "order_date": "2025-12-16", "v": 1}
    crawl.merge([a, b], ["2025-12"], root=tmp_path)
    crawl.merge([{**a, "v": 2}, {"id": 9, "order_date": "2024-01-02", "v": 1}], ["2024-01"], root=tmp_path)
    lines = [json.loads(x) for x in (tmp_path / "2025.jsonl").read_text().splitlines()]
    assert [(r["id"], r["v"]) for r in lines] == [(3, 1), (7, 2)]       # sorted by id, the new version replaced the old
    assert (tmp_path / "months-done.txt").read_text().split() == ["2024-01", "2025-12"]
    todo = crawl.months_to_read([], root=tmp_path)
    assert "2025-12" not in todo and "2025-11" in todo and todo[:2] == crawl.MONTHS[-1:-3:-1]
