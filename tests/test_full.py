import json
from engine import ROOT, corpus, canonical_id, alerts, ingest
import pymupdf

def changes(a,b):
    def doc(body):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((30,30),"BID-1234\n"+body,fontsize=9)
            return pdf.tobytes()
    return alerts(ingest("BID-1234","Fixture",doc(a),doc(b)))

def test_snapshot():
    rows=json.loads((ROOT/"data/review.json").read_text())
    assert len({r["event"] for r in rows})==len(rows)==71
    assert {canonical_id(p["tid"]) for p in corpus()}=={r["tid"] for r in rows}
    assert sum(r["old"]["page"] is None for r in rows)==1

def test_quantity():
    rows=changes("Quantity: 205\nQuantity: 185","Quantity: 205\nQuantity: 209\nA second item\nQuantity: 185\nQuantity: 190")
    assert [(x["old"]["value"],x["new"]["value"]) for x in rows]==[("Quantity: 205","Quantity: 209"),("Quantity: 185","Quantity: 190")]

def test_waiver():
    r,=changes("The bidder shall furnish an EMD (Earnest\nMoney Deposit) for Rs.1,25,000/-","The Earnest Money\nDeposit (EMD) stands\nwaived off and is not\nrequired to be submitted by the bidder.")
    assert "1,25,000" in r["old"]["text"] and "waived" in r["new"]["text"]

def test_wrapping():
    assert not changes("Warranty: 5 years on the detector","Warranty: 5 years on the\ndetector")
    assert len(changes("Warranty: 5 years","Warranty: 6 years"))==1

def test_reference_pages():
    audit=json.loads((ROOT/"data/full-audit.json").read_text())
    assert len(audit)==50
    assert sum(len(x['predictions']) for x in audit)==71
    assert sum(t["pages_hit"] for x in audit for t in x["targets"])==62


def test_reinstated_obligation():
    for prefix in ("No ", "No longer "):
        change, = changes(prefix + "warranty is required", "Warranty is required")
        assert change["field"] == "Warranty"


def test_amount_is_not_a_fragment():
    for amount in ("10,000", "10.50"):
        change, = changes("EMD: Rs. " + amount, "EMD: Rs. 10")
        assert change["field"] == "Bid security"


def test_wrapped_emd_deadline():
    heading = "EMD submission deadline\n"
    change, = changes(heading + "10 May 2026", heading + "12 May 2026")
    assert change["field"] == "Submission deadline"
    assert change["old"]["value"] == "2026-05-10"
    assert change["new"]["value"] == "2026-05-12"


def test_warranty_stops_before_deadline():
    text = "Warranty shall cover parts,\n{}\nSubmission deadline: 10 May 2026"
    change, = changes(text.format("labour"), text.format("labour and travel"))
    assert change["field"] == "Warranty"
    assert change["new"]["text"].endswith("travel")


def test_render_archived_deletion():
    from reader import sheet
    pairs = {canonical_id(p["tid"]): p for p in corpus()}
    rows = json.loads((ROOT / "data/review.json").read_text())
    deletion = next(r for r in rows if r["new"]["text"] == "Deleted")
    pane = sheet(pairs[deletion["tid"]], deletion).split('class="pane new"')[1]
    assert "Local Supplier" in pane and "Deleted" in pane
