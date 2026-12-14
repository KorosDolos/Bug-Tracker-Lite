import importlib
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BT_DB", str(tmp_path / "test.db"))
    import app.main as m
    importlib.reload(m)
    with TestClient(m.app) as c:
        yield c


def user(c, name, role):
    return c.post("/users", json={"name": name, "email": f"{name}@x.com", "role": role}).json()["user_id"]


def test_full_lifecycle(client):
    rep, dev, adm = user(client, "rep", "REPORTER"), user(client, "dev", "DEVELOPER"), user(client, "adm", "ADMIN")
    bug = client.post("/bugs", json={"title": "Login fails", "reporter_id": rep, "priority": "HIGH"}).json()
    assert bug["status"] == "OPEN"
    bid = bug["bug_id"]
    for s in ["IN_PROGRESS", "RESOLVED", "REOPENED", "IN_PROGRESS", "RESOLVED", "CLOSED"]:
        r = client.patch(f"/bugs/{bid}", json={"actor_id": dev, "status": s})
        assert r.status_code == 200 and r.json()["status"] == s
    assert len(client.get(f"/bugs/{bid}").json()["history"]) == 6
    assert client.delete(f"/bugs/{bid}", params={"actor_id": dev}).status_code == 403
    assert client.delete(f"/bugs/{bid}", params={"actor_id": adm}).status_code == 204
    assert client.get(f"/bugs/{bid}").status_code == 404


def test_invalid_transition_rejected(client):
    rep = user(client, "rep", "REPORTER")
    bid = client.post("/bugs", json={"title": "Crash on save", "reporter_id": rep}).json()["bug_id"]
    r = client.patch(f"/bugs/{bid}", json={"actor_id": rep, "status": "CLOSED"})
    assert r.status_code == 400


def test_assign_comment_filter_stats(client):
    rep, dev = user(client, "rep", "REPORTER"), user(client, "dev", "DEVELOPER")
    bid = client.post("/bugs", json={"title": "Slow dashboard", "reporter_id": rep}).json()["bug_id"]
    client.post("/bugs", json={"title": "Typo in footer", "reporter_id": rep, "priority": "LOW"})
    client.patch(f"/bugs/{bid}", json={"actor_id": rep, "assignee_id": dev})
    assert client.post(f"/bugs/{bid}/comments", json={"user_id": dev, "text": "Looking into it"}).status_code == 201
    detail = client.get(f"/bugs/{bid}").json()
    assert detail["assignee_id"] == dev and detail["comments"][0]["author"] == "dev"
    assert [b["bug_id"] for b in client.get("/bugs", params={"assignee_id": dev}).json()] == [bid]
    assert len(client.get("/bugs", params={"q": "footer"}).json()) == 1
    assert client.get("/stats").json()["by_status"] == {"OPEN": 2}


def test_validation(client):
    assert client.post("/bugs", json={"title": "Ghost", "reporter_id": 99}).status_code == 404
    user(client, "a", "ADMIN")
    assert client.post("/users", json={"name": "b", "email": "A@x.com", "role": "ADMIN"}).status_code == 409
