"""Parsing tests on saved answers and text excerpts of real orders: fast, no network."""
import gzip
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
    assert p("text-sm-04-2013-numbered.txt") == [                   # "1. M/s X" / "309, Centre Square, Mumbai Opposite Party No. 1"
        ("OP-1", "M/s Sheth & Co"), ("OP-2", "M/s Veekay Enterprises"), ("OP-3", "M/s Sai Trading")]
    assert p("text-34-2015-slash-op.txt") == [                      # "Opposite Party No. 1 / OP-1" on its own line
        ("Informant", "Western Coalfields Limited"), ("OP-1", "SSV Coal Carriers Private Limited"),
        ("OP-2", "Bimal Kumar Khandelwal")]
    assert p("text-50-2015-through.txt") == [                       # "Nagrik Chetna Manch,\nThrough its President ..."
        ("Informant", "Nagrik Chetna Manch"), ("OP-1", "Fortified Security Solutions")]
    assert p("text-sm-03-2012-re-states.txt") == [                  # the state, not the firm, is on the role line
        ("OP-1", "M/s Stone India Limited"), ("OP-2", "M/s Faiveley Transport Rail Technologies India Limited"),
        ("OP-3", "M/s Escorts Limited")]
    t = text("text-sm-03-2012-re-states.txt")
    assert crawl.derive(t, t)["in_re"].startswith("Alleged cartelization in the matter of supply of spares to Diesel Loco")
    assert p("text-12-2022-title-only.txt") == [                    # "Secretary" over "Department of …"; made-up informant
        ("Informant", "Mr. A. B. Example"), ("OP-1", "Secretary, Department of Food & Civil Supplies"),
        ("OP-2", "Director, Department of Food & Civil Supplies")]
    assert p("text-26-2026-op-line.txt") == [                       # "(OP-1)" under "Opposite Party No. 1"
        ("Informant", "Advocate A. B. Example"), ("OP-1", "The Secretary, Ministry of Electronics and Information"),
        ("OP-2", "The Controller of Certifying Authorities (CCA)"), ("OP-3", "M/s Precision Biometric India Pvt. Ltd")]
    assert p("text-29-2021-present.txt") == [                       # no CORAM: page 1 ends at "Present:", not in the body
        ("Informant", "Muthoot Finance Limited"), ("OP-1", "Trustees’ Association of India"),
        ("OP-2", "IDBI Trusteeship Services Limited"), ("OP-3", "Axis Trustee Services Limited"),
        ("OP-4", "SBI CAP Trustee Company Limited")]
    t = text("text-sm-01-2014-subject-runs-on.txt")                 # the subject runs on into OP-1 with no blank line
    assert crawl.derive(t, t)["in_re"] == ("Alleged cartelisation in supply of LPG Cylinders procured through tenders by "
                                           "Hindustan Petroleum Corporation Ltd. (HPCL)")
    assert p("text-sm-01-2014-subject-runs-on.txt")[:2] == [("OP-1", "Allampally Brothers Ltd"), ("OP-2", "Asian Fab Tec Ltd")]
    assert p("text-02-2010-role-first-ocr.txt") == [                # OCR of a 2010 scan: the role before the name
        ("Informant", "Cinergy Picture (P) Ltd., Mumbai"), ("OP", "ETC Network Ltd., Mumbai")]
    assert p("text-01-2011-filed-by-ocr.txt") == [                  # "Information Filed By:" / "X (Opposite Party No.1)"
        ("Informant", "Mr. A. B. Example"), ("OP-1", "Vadodara Municipal Corporation"), ("OP-2", "Gujarat Electricity Board")]
    assert p("text-140-2009-complainant.txt") == [                  # an MRTP case: "Complainant" is the informant
        ("Informant", "Shri A. B. Example"), ("OP", "Kotak Mahindra AMC and ING AMC")]


def test_tender_numbers_as_printed():
    t = ("against Tender No. 201320510 (opened on) ... tender No. 30120402OT460 and NIT No. 4/HR/RC/E-2/2012-13. "
         "The Tender Notice said ... (Tender No. 20141116) ... Tender No. Dated")
    assert crawl.derive(t, t)["tender_refs"] == ["201320510", "20141116", "30120402OT460", "4/HR/RC/E-2/2012-13"]
    t = "5.2 In Tender Notice No. 37/2013-14 dated 2nd May, 2014 ... in tender nos. 26141699-B opened on 07.07.2010"
    assert crawl.derive(t, t)["tender_refs"] == ["26141699-B", "37/2013-14"]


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
                                    "cartel_mentions": 0, "tender_ids": [], "tender_refs": [], "gem_bids": [],
                                    "cease_and_desist": False}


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
    assert crawl.read_order(crawl.LocalHub(delay_ms=0), Site(gets={url: Answer(404)}), rec)
    assert rec["files"][0]["error"] == "HTTP 404" and rec["parties"] == [] and rec["in_re"] is None
    assert not crawl.read_order(crawl.LocalHub(delay_ms=0), Site(gets={url: Answer(503)}), rec)   # retry later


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


def test_github_mode_keeps_text_and_scans(tmp_path):
    store = crawl.to_files(tmp_path / "data", scans=tmp_path / "scans")
    store(None, {"ocr_needed": False}, "a.pdf", b"%PDF-a", "Order text")
    store(None, {"ocr_needed": True}, "b.pdf", b"%PDF-b", "  ")           # a scan: no text file, the PDF for ocr.py
    assert gzip.decompress((tmp_path / "data/text/a.pdf.txt.gz").read_bytes()) == b"Order text"
    assert not (tmp_path / "data/text/b.pdf.txt.gz").exists() and (tmp_path / "scans/b.pdf").read_bytes() == b"%PDF-b"
    assert not (tmp_path / "scans/a.pdf").exists()


def test_ocr_text_replaces_the_scan_text(tmp_path):
    import ocr
    url = "https://www.cci.gov.in/images/antitrustorder/en/"
    rec = {"id": 5, "order_date": "2011-02-21", "files": [{"url": url + "scan.pdf", "ocr_needed": True},
                                                          {"url": url + "text.pdf", "ocr_needed": False}]}
    crawl.merge([rec], [], root=tmp_path / "antitrust-orders")
    (tmp_path / "text").mkdir()
    (tmp_path / "text/text.pdf.txt.gz").write_bytes(gzip.compress(b"a cartel"))
    assert [(r["id"], i) for r, i in ocr.todo(tmp_path)] == [(5, [0])]        # the scan has no OCR text yet
    (tmp_path / "ocr").mkdir()
    (tmp_path / "ocr/scan.pdf.txt.gz").write_bytes(gzip.compress(b"bid rigging under Section 3(3)(d)"))
    assert [(r["id"], i) for r, i in ocr.todo(tmp_path)] == [(5, [])]         # OCR text that the record does not show yet
    r = ocr.refresh(tmp_path, ocr.todo(tmp_path)[0][0], "tesseract 5")
    assert r["provisions"] == {"3(3)(d)": 1} and r["bid_rigging_mentions"] == 1 and r["cartel_mentions"] == 1
    assert r["files"][0]["ocr_chars"] == 33 and r["files"][0]["ocr_engine"] == "tesseract 5" and "ocr_chars" not in r["files"][1]
    crawl.merge([r], [], root=tmp_path / "antitrust-orders")
    assert ocr.todo(tmp_path) == []


def test_refresh_all_reads_fields_again_without_requests(tmp_path, monkeypatch):
    import ocr
    url = "https://www.cci.gov.in/images/antitrustorder/en/"
    crawl.merge([{"id": 1, "order_date": "2010-03-02", "parties": [], "files": [{"url": url + "a.pdf", "ocr_needed": False}]}],
                [], root=tmp_path / "antitrust-orders")
    (tmp_path / "text").mkdir()
    (tmp_path / "text/a.pdf.txt.gz").write_bytes(gzip.compress(b"Case No. 2/2010\ninformant Cinergy Picture (P) Ltd.\nORDER\n"))
    monkeypatch.setattr(crawl, "ROOT", tmp_path)
    monkeypatch.setattr(crawl, "DATA", tmp_path / "antitrust-orders")
    monkeypatch.setattr("sys.argv", ["ocr.py", "--refresh-all"])
    assert ocr.main() == 0
    r = json.loads((tmp_path / "antitrust-orders/2010.jsonl").read_text())
    assert r["parties"] == [{"role": "Informant", "name": "Cinergy Picture (P) Ltd"}]


def test_a_date_line_is_not_a_party():
    p = crawl.parties("Case No. 01/2013\nDate: 08.02. 2013\nM/s Example Traders Ltd.\nInformant\nAnd\nM/s Other Firm\nOpposite Party\nORDER\n")
    assert p == [{"role": "Informant", "name": "M/s Example Traders Ltd"}, {"role": "OP", "name": "M/s Other Firm"}]


def test_mirror_plans_only_new_pdfs_by_year():
    import mirror_pdfs
    rows = json.loads(text("list-2025-12.json"))["data"]
    all_ = mirror_pdfs.plan(rows, set())
    assert all_ and all(t.startswith("pdfs-2025") and n == u.rsplit("/", 1)[-1] for t, n, u, _ in all_)
    assert len({n for _, n, _, _ in all_}) == len(all_)
    assert mirror_pdfs.plan(rows, {all_[0][1]}) == all_[1:]


def test_two_columns_role_and_date_on_one_line():          # page 1 of order 290 (2012), as pypdf reads it
    t = "{Case No. 16/20101\nInformant: \t Date of Order: 3rd  July, 2012\nPrints India \t Through Mr A N Haksar,\nMr Ramji Srinivsan,\nOpposite Parties:\n1. Indian Association for the\n"
    assert crawl.parties(t)[0] == {"role": "Informant", "name": "Prints India"}
