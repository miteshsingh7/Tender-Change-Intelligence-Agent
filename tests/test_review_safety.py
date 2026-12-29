import pytest
import pymupdf
from copy import deepcopy
from streamlit.testing.v1 import AppTest
import database as db
from engine import ROOT, alerts, ingest, verified, matches


def pair(a,b,tid="TENDER 2025-26/148"):
    def pdf(text):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((20,30),"TENDER/2025-26/148\n"+text)
            return doc.tobytes()
    return ingest(tid,"Imported tender",pdf(a),pdf(b))


def test_unmatched_is_explicit():
    p=pair("Deadline: 10-10-2026 15:00","EMD: INR 1000")
    c,=alerts(p)
    assert c["ambiguous"] and c["old"]["page"] is None
    assert c["old"]["text"]=="" and verified(p,c)
    forged=deepcopy(c)
    forged["old"]["page"]=1
    assert not verified(p,forged)


def test_only_recognized_id_separator_is_interchangeable():
    rows=[dict(page=1,text="TENDER 2025-26/148")]
    assert matches(rows,"TENDER/2025-26/148")
    assert not matches(rows,"TENDER/2025-26/14")
    assert not matches(rows,"TENDER/2025-26/148-A")
    assert not matches(rows,"TENDER/202526/148")


def test_format_and_real_change():
    assert not alerts(pair("EMD: Rs. 1,00,000.00","EMD: INR 100000"))
    assert len(alerts(pair("EMD: INR 1,00,000","EMD: INR 100001")))==1


def test_conflict_is_visible_and_cited():
    found=alerts(pair("Deadline: 02-07-2026 10:00","Deadline: 03-07-2026 10:00\nDeadline: 04-07-2026 10:00"))
    assert len(found)==2
    for c, other in zip(found,reversed(found)):
        assert c["ambiguous"] and c["alternatives"]==[other["new"]]


def test_missing_time_and_backdated_year():
    old="Deadline: 01-03-2026 15:00"
    for new in ("Deadline: 12-03-2026", "Deadline: 01-03-2025 15:00"):
        item,=alerts(pair(old,new))
        assert item["ambiguous"] and item["warnings"]


def test_ui_with_new_requirement(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setenv("TENDER_DB",str(tmp_path/"review.db"))
    db.setup()
    db.save_pair(pair("Deadline: 11-02-2026", "EMD: INR 35,000"))
    app=AppTest.from_file(str(ROOT/"app.py"),default_timeout=30).run()
    assert not app.exception and any("No matching" in w.value for w in app.warning)
    assert any("No matching clause" in m.value for m in app.markdown)
    app.radio[0].set_value("Compare PDFs").run()
    assert not app.exception and app.warning
    app.radio[0].set_value("Review queue").run()
    app.button[2].click().run()
    app.selectbox[0].set_value("Dismissed").run()
    assert not app.exception and app.warning

