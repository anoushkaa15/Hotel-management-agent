import os
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine

from agents.supervisor import plan
from config import now
from database.store import commit, connect, history, init
from graph.workflow import workflow
from integrations import foursquare
from rag.index import build, chunks


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("FOURSQUARE_API_KEY", raising=False)
    monkeypatch.setenv("EMBEDDING_MODEL", "offline")


@pytest.fixture
def db(tmp_path):
    engine = (
        connect()
        if os.getenv("TEST_MYSQL") == "1"
        else create_engine(f"sqlite:///{tmp_path}/test.db")
    )
    init(engine)
    init(engine)
    return engine


def test_router():
    assert plan(
        {
            "text": "Can you tell me whether the hotel has a spa and book me an appointment tomorrow at 5 PM?"
        }
    )["routes"] == ["info", "booking"]
    assert plan({"text": "Find cafes within 2 km"})["routes"] == ["nearby"]


def test_conversation(db):
    g = workflow(db)
    state = {"guest": str(uuid4())}

    def ask(q):
        state.update(g.invoke({**state, "text": q}))
        return state["reply"]

    assert "guide.md" in ask(
        "Tell me whether the hotel has a spa and book tomorrow at 5 PM"
    )
    assert "confirm" in ask("Sam")
    assert not history(db, state["guest"])
    assert "Confirmed" in ask("yes")
    record = history(db, state["guest"])[0]
    ident = record["id"]
    assert ident in ask("my bookings")
    assert "taken" in ask("Book spa tomorrow at 5 PM")
    ask("discard")
    ask("move " + ident + " to tomorrow at 6 PM")
    assert "18:00" in ask("confirm")
    assert history(db, state["guest"])[0]["start"].hour == 18
    with pytest.raises(ValueError):
        commit(db, "other", {**record, "action": "cancel"})
    ask("cancel " + ident)
    assert "Cancelled" in ask("confirm")
    assert history(db, state["guest"])[0]["status"] == "Cancelled"


def test_race(db):
    from concurrent.futures import ThreadPoolExecutor

    p = {
        "action": "book",
        "service": "Restaurant",
        "name": "Test",
        "start": (now() + timedelta(days=3)).replace(
            hour=12, minute=0, second=0, microsecond=0
        ),
    }

    def book(_):
        guest = str(uuid4())
        try:
            return guest, commit(db, guest, p)
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        winners = list(filter(None, pool.map(book, range(2))))
    assert len(winners) == 1
    guest, ident = winners[0]
    commit(db, guest, {"action": "cancel", "id": ident, "revision": 1})


def test_index(tmp_path):
    (tmp_path / "spa.txt").write_text("Spa treatments available daily.")
    (tmp_path / "food.md").write_text("Breakfast at seven.\n\nDinner at six.")
    assert len(list(chunks(tmp_path))) == 3
    lookup = build(tmp_path, tmp_path / "index", "offline")
    assert lookup("massage")[0][1]["source"] == "spa.txt"
    assert not lookup("volcano")


def test_places(monkeypatch):
    assert "key" in foursquare.search("tea")
    monkeypatch.setenv("FOURSQUARE_API_KEY", "test")

    def response(status, body):
        monkeypatch.setattr(
            httpx,
            "get",
            lambda url, **kw: httpx.Response(
                status, json=body, request=httpx.Request("GET", url)
            ),
        )
        return foursquare.search("tea")

    assert "limit" in response(429, {})
    assert "unavailable" in response(500, {})
    assert "unavailable" in response(200, {"unexpected": []})
    assert "No nearby" in response(200, {"results": []})
    assert "40 m" in response(200, {"results": [{"name": "Test", "distance": 40}]})


def test_ui(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("LOCAL_SQLITE", "1")
    engine = create_engine(f"sqlite:///{tmp_path}/ui.db")
    init(engine)
    monkeypatch.setattr("database.store.connect", lambda: engine)
    app = AppTest.from_file(os.path.abspath("app.py"), default_timeout=30).run()
    assert not app.exception
    app.chat_input[0].set_value("Book spa tomorrow at 5 pm").run()
    app.chat_input[0].set_value("Sam").run()
    next(b for b in app.button if b.label == "Confirm").click().run()
    assert not app.exception
    assert "Confirmed" in app.session_state["conversation"]["reply"]


def test_planner_cannot_authorize(monkeypatch, db):
    import json

    monkeypatch.setattr(
        "agents.supervisor.generate",
        lambda *args: json.dumps(
            {
                "routes": ["booking"],
                "decision": "confirm",
                "service": "Spa",
                "action": "book",
                "time": "17:00",
                "date": str((now() + timedelta(days=2)).date()),
                "name": "Sam",
            }
        ),
    )
    guest = str(uuid4())
    state = workflow(db).invoke({"guest": guest, "text": "I'd like a treatment"})
    assert state["pending"]["ready"]
    assert not history(db, guest)


def test_gemini_failure(monkeypatch):
    from integrations.gemini import generate

    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: httpx.Response(
            200, json={"candidates": []}, request=httpx.Request("POST", url)
        ),
    )
    assert generate("test", "test") is None


@pytest.mark.skipif(
    not os.getenv("TEST_MODEL"),
    reason="Set TEST_MODEL to a Sentence Transformers path or model ID",
)
def test_semantic(tmp_path):
    lookup = build("knowledge", tmp_path / "semantic", os.environ["TEST_MODEL"])
    assert any("gym" in doc for doc, _ in lookup("Where can I exercise?"))
