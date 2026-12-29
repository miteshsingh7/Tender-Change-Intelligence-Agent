from copy import deepcopy
import json

import pytest
import pymupdf
from streamlit.testing.v1 import AppTest

import database as db
from engine import ROOT, CLOSE, OPEN, alerts, candidates, clock, corpus, ingest, verified
from evaluate import evaluate
from collect import allowed


def pdf(*pages):
    with pymupdf.open() as doc:
        for lines in pages:
            page = doc.new_page()
            if lines:
                page.insert_text((50, 50), lines)
        return doc.tobytes()


TID = "2026_TEST_125_1"


def sample():
    return ingest(TID, "Test tender",
                  pdf(TID, "Bid submission end date: 12-Jan-2026 03:00 PM\nEMD: INR 50,000\nWarranty: 12 months"),
                  pdf(TID+"\nBid submission end date: 12-Jan-2026 15:00\nExtended until 15-01-2026 at 15:00 hours",
                      "EMD: INR 40,000\nWarranty: 24 months"))


def test_roundtrip_and_evidence():
    pair = sample()
    found = alerts(pair)
    assert [c["field"] for c in found] == [CLOSE, "Bid security", "Warranty"]
    c = found[0]
    assert c["new"]["value"] == "2026-01-15 15:00"
    assert (c["old"]["page"], c["new"]["page"]) == (2, 1)
    assert verified(pair, c)
    for k, v in [("page", 3), ("text", "made up"), ("value", "2026-03-15 14:00")]:
        wrong = deepcopy(c)
        wrong["new"][k] = v
        assert not verified(pair, wrong)


def test_multirow_and_no_inferred_deletion():
    original = pdf(TID+"\nDate / Time of closing\n11-12-2025, 1100 hrs\nOpening of bids 11-12-2025 11:30\nEMD: INR 400")
    amendment = pdf(TID+"\nDate of closing\n18-12-2025, 1100 hrs\nOpening of bids 18-12-2025 11:30")
    assert [c["field"] for c in alerts(ingest(TID, "", original, amendment))] == [CLOSE, OPEN]


def test_mismatch_and_partial_id():
    with pytest.raises(ValueError, match="ID"):
        ingest(TID, "", pdf(TID), pdf(TID+"0"))


def test_missing_text_and_corrupt_file():
    with pytest.raises(ValueError, match="OCR"):
        ingest(TID, "", pdf(TID), pdf(""))
    with pytest.raises(ValueError, match="PDF"):
        ingest(TID, "", b"not pdf", pdf(TID))


def test_normalized_deadlines():
    assert clock("12/11/2026, 15.00 hrs") == clock("12 Nov 2026 at 3:00 PM")
    assert clock("31-02-2025") == []
    assert clock("10/12/2025 12:30 am") == ["2025-12-10 00:30"]


def test_domain_gate():
    hosts = {"iitpkd.ac.in"}
    assert allowed("https://iitpkd.ac.in/x.pdf", hosts)
    for url in ("https://iitpkd.ac.in.example.com/a.pdf","http://iitpkd.ac.in/x.pdf",
                "https://iitpkd.ac.in:123/x.pdf","https://iitpkd.ac.in/x.html","file:///tmp/a.pdf"):
        assert not allowed(url, hosts)


def test_corpus_integrity():
    data = corpus()
    labels = json.loads((ROOT/"data/labels.json").read_text())
    assert len({p["tid"] for p in data}) == len(data) == len(labels) == 50
    urls = {p[k] for p in data for k in ("original", "amendment")}
    assert len(urls) == 100
    assert all(allowed(url, {"iitpkd.ac.in"}) for url in urls)
    assert sum(v["split"]=="test" for v in labels.values()) == 10
    for p in data:
        for item in labels[p["tid"]]["changes"]:
            assert p["before"][item["old_index"]]["page"] == item["old_page"]
            assert p["after"][item["new_index"]]["page"] == item["new_page"]
        assert all(verified(p, c) for c in alerts(p))
    assert evaluate() == json.loads((ROOT/"data/results.json").read_text())


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("TENDER_DB", str(tmp_path/"test.db"))
    db.setup()


def test_persistence_and_deduplication(workspace):
    pair = sample()
    for _ in range(2):
        db.watch(TID, True)
        db.save_pair(pair)
        db.decide("id", "Confirmed", "ok")
    watched, decisions, saved = db.state()
    assert saved == [pair] and watched == {TID}
    assert decisions["id"][:2] == ("Confirmed","ok")
    db.watch(TID, False)
    assert not db.state()[0]


def test_review_flow(workspace):
    app = AppTest.from_file(str(ROOT/"app.py"), default_timeout=30).run()
    assert not app.exception
    initial = int(app.metric[1].value)
    app.button[0].click().run()
    assert app.metric[3].value == "1"
    app.text_input[1].set_value("Reviewed source")
    app.button[1].click().run()
    assert int(app.metric[1].value) == initial-1
    app.selectbox[0].set_value("Confirmed").run()
    assert app.text_input[1].value == "Reviewed source"
    app.button[3].click().run()
    assert int(app.metric[1].value) == initial
    for name in ["Watchlist", "Evaluation", "Compare PDFs"]:
        app.radio[0].set_value(name).run()
        assert not app.exception

