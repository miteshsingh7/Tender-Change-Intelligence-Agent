"""Copy to the unzipped project root and run python -m pytest -q test_tender_edges.py.

These are deliberately strict acceptance tests. A failure identifies a review need,
not a crash. All files are synthetic and held in memory. No network or DB required.
"""
import pymupdf
import pytest
from engine import alerts, ingest, CLOSE

ID = "2026_ABC_1001_1"
D = "Deadline: 12/01/2026 15:00"
SEC = "Bid security"


def pdf(text):
    with pymupdf.open() as d:
        p = d.new_page()
        p.insert_text((32, 32), text, fontsize=10)
        return d.tobytes()


def compare(a, b):
    pair = ingest(ID, "Acceptance fixture", pdf(ID+"\n"+a), pdf(ID+"\n"+b))
    return [(x["field"], x["new"]["value"]) for x in alerts(pair)]


@pytest.mark.parametrize("old,new,expected", [
    (D, D+"\nExtended until 16/01/2026 10:00", [(CLOSE, "2026-01-16 10:00")]),
    (D, "Deadline: 11/01/2026 13:15", [(CLOSE, "2026-01-11 13:15")]),
    (D, "Deadline: 12/01/2026 12:00", [(CLOSE, "2026-01-12 12:00")]),
    (D, "Deadline: 12 Jan 2026 3:00 PM", []),
    (D+"\nWarranty: 2 years", "Deadline: 18/01/2026 15:00", [(CLOSE,"2026-01-18 15:00")]),
    (D, "Deadline not extended to 19/01/2026 15:00", []),
    ("EMD: INR 50,000", "EMD: INR 50000", []),
    ("EMD: INR 20,000", "EMD: Not required", [(SEC, "EMD: Not required")]),
    (D, "EMD: INR 20,000", [(SEC, "EMD: INR 20,000")]),
    (D, "Deadline: 20/01/2026 15:00\nEMD: INR 50,000",
     [(CLOSE, "2026-01-20 15:00"), (SEC, "EMD: INR 50,000")]),
    (D, "Deadline: 18/01/2026", [(CLOSE, "2026-01-18")]),
    (D, "Last Date/Time for submission of bids\n12-01-2026, 15:00\nhours\n19-01-2026, 17:00 hours",
     [(CLOSE, "2026-01-19 17:00")]),
], ids=["repeated-header","earlier","time-only","same-time","partial-amendment",
        "negated-extension","numeric-format","waived-deposit","new-deposit",
        "new-deposit-and-date","date-without-time","multiline-table"])
def test_alerts(old, new, expected):
    assert compare(old, new) == expected


def test_competing_deadlines():
    # If two dates compete, do not mark both as supported without an ambiguity flag.
    pair = ingest(ID, "Conflict", pdf(ID+"\n"+D),
                  pdf(ID+"\nDeadline: 16/01/2026 11:00\nDeadline: 17/01/2026 11:00"))
    supported = [c for c in alerts(pair) if c["field"] == CLOSE and not c.get("ambiguous")]
    assert len(supported) < 2, "Both dates presented without a conflict flag"


def test_image_only_page():
    with pymupdf.open(stream=pdf(ID+"\n"+D), filetype="pdf") as full, pymupdf.open() as scan:
        page = scan.new_page()
        page.insert_image(page.rect, pixmap=full[0].get_pixmap())
        with pytest.raises(ValueError, match="OCR"):
            ingest(ID, "Scanned notice", scan.tobytes(), pdf(ID+"\n"+D))


def test_archive_id_vs_document_id():
    # An archive-style space replaces the slash after TENDER. Either map the two
    # forms deterministically or correct the source manifest before ingestion.
    printed = "TENDER/2025-26/148"
    import json
    from engine import ROOT
    manifest = json.loads((ROOT/"data/pairs.json").read_text())
    row = next(p for p in manifest if p["tid"].endswith("2025-26/148"))
    p = ingest(row["tid"], row["title"], pdf(printed+"\n"+D), pdf(printed+"\nDeadline: 20/01/2026 15:00"))
    assert alerts(p)[0]["new"]["value"] == "2026-01-20 15:00"

