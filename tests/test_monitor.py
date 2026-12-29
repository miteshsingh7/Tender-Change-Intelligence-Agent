import pytest, database as db, monitor, semantic
from types import SimpleNamespace
from streamlit.testing.v1 import AppTest

@pytest.fixture
def workspace(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setenv("TENDER_DB",str(tmp_path/"test.db"))
    db.setup()

def test_empty(workspace,monkeypatch):
    monkeypatch.setattr(monitor.subprocess,"run",lambda *a,**kw:pytest.fail("unexpected network"))
    assert monitor.check()

def test_failure(workspace,monkeypatch):
    db.watch("TEST-123",True)
    monkeypatch.setattr(monitor.subprocess,"run",lambda *a,**kw:SimpleNamespace(returncode=1))
    assert not monitor.check()
    with db.session() as run:
        assert "Incomplete" in run("SELECT message FROM checks").fetchone()[0]

def test_watch_before_import(workspace):
    ui=AppTest.from_file(str(db.ROOT/"app.py"),default_timeout=30).run()
    ui.radio[0].set_value("Watchlist").run()
    ui.text_input[0].set_value("test-123")
    ui.button[0].click().run()
    assert not ui.exception and "TEST-123" in db.state()[0]

def test_exact():
    assert semantic.assess("Delivery within 60 days","Delivery within 60 days")=="same"
    with pytest.raises(ValueError):
        semantic.assess("","abc")

def test_bad_output(monkeypatch):
    monkeypatch.setenv("TENDER_GGUF","dummy")
    monkeypatch.setattr(semantic.subprocess,"run",lambda *a,**kw:SimpleNamespace(stdout='{"verdict":"confirm"}'))
    with pytest.raises(ValueError):
        semantic.assess("60 days","90 days")
