"""Presentation regressions for the actual packaged screens."""
from datetime import datetime
from html import unescape
import re

from streamlit.testing.v1 import AppTest
from engine import ROOT, alerts, corpus, DATE_FIELDS
from reader import calendar, highlight, sheet


def test_all_archived_quotes_and_links():
    count = 0
    for pair in corpus():
        for c in alerts(pair):
            count += 1
            view = sheet(pair,c)
            for k, side in (("original","old"),("amendment","new")):
                assert f'{pair[k]}#page={c[side]["page"]}' in unescape(view)
                stripped = unescape(re.sub(r"</?mark>", "", highlight(c,side)))
                assert stripped == c[side]["text"]
            if c["field"] in DATE_FIELDS:
                assert 'class="dates"' in view and "<mark>" in view
            else:
                assert 'class="dates"' not in view
    assert count == 62


def test_calendar_cross_month_and_reverse():
    first, last = datetime(2028,2,28), datetime(2028,3,2)
    for a,b in ((first,last),(last,first)):
        markup = calendar(a,b)
        assert markup.count('cell span') == 4
        assert '<b>29</b>' in markup
        assert '<small>Mar</small>' in markup
        assert (markup.index("origin") < markup.index("revised")) == (a < b)
    assert not calendar(first,first)
    assert not calendar(first,datetime(2028,4,1))


def test_escaped_passage_and_no_unsafe_link():
    p = corpus()[0]
    c = alerts(p)[0]
    p['amendment'] = "javascript:alert('unsafe')"
    c['new']['text'] = '17-12-2026 <img src=x onerror=bad()>'
    html = sheet(p,c)
    assert "javascript:" not in html and "<img" not in html
    assert "&lt;img" in html


def test_no_imaginary_timing_for_conflict():
    p = corpus()[0]
    c = alerts(p)[0]
    c["ambiguous"] = True
    markup = sheet(p,c)
    assert "Check manually" in markup and 'class="calendar' not in markup
    assert "days later" not in markup


def test_queue_search_and_recovery(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setenv("TENDER_DB",str(tmp_path/"test-reader.sqlite3"))
    app = AppTest.from_file(str(ROOT/"app.py"),default_timeout=30).run()
    assert not app.exception
    assert len(app.radio[1].options)==71
    app.text_input[0].set_value("GPU server").run()
    assert not app.exception and len(app.radio[1].options)==1
    assert any("GPU server" in el.value for el in app.markdown)
    app.text_input[0].set_value("qzzzz_unmatched").run()
    assert not app.exception and app.info
    app.text_input[0].set_value("").run()
    assert not app.exception and len(app.radio[1].options)==71
    app.selectbox[1].set_value("Beam size").run()
    assert not app.exception and len(app.radio[1].options)==2
    assert any("110" in el.value and "<mark>" in el.value for el in app.markdown)

