"""What this family scrapes: the antitrust orders of the Competition Commission of India (CCI), www.cci.gov.in.

FAMILY must equal the repo name (s1d-labs/<FAMILY>) and the family on scrape.s1d.me/runners.
One queue item = one month of order dates, from 2010-01 (the first order on the site's list) to this month, newest first.
"""
import json
from datetime import date
from pathlib import Path

FAMILY = json.loads((Path(__file__).parent / "scrape.json").read_text())["family"]
SITE = "https://www.cci.gov.in"
_today = date.today()
MONTHS = [f"{y}-{m:02d}" for y in range(2010, _today.year + 1) for m in range(1, 13) if (y, m) <= (_today.year, _today.month)]

PROJECTS = [
    {
        "name": f"{FAMILY}-antitrust-orders",
        "title": "CCI antitrust orders: parties, sections of the Act, bid-rigging and cartel words, tender ids",
        "task": "crawl",
        "target": "www.cci.gov.in",
        "env": {"SITE": SITE},
        "probe": f"{FAMILY}:www.cci.gov.in",
        "unit_label": "month", "record_label": "order",
        # lab rule for a new project: 2 workers, 2 s or more between requests; the list call shares 60 a minute with every visitor
        "max_workers": 2, "threads": 1, "delay_ms": 3000,
        "items": [{"key": m, "payload": {"month": m, "expected": 6}} for m in reversed(MONTHS)],   # 1,246 orders / 204 months
    },
]

# robots.txt is a static file: the check does not use the list call's limit of 60 requests a minute
PROBES = [{"name": f"{FAMILY}:www.cci.gov.in", "url": f"{SITE}/robots.txt", "expect": "User-agent"}]
