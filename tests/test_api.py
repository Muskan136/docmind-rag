import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture()
def auth():
    return {"Authorization": "Bearer " + client.post("/api/auth/demo").json()["token"]}


def test_requires_auth():
    assert client.get("/api/kbs").status_code == 401


def test_signup_and_login():
    assert client.post("/api/auth/signup", json={"username": "muskan", "password": "secret1"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "muskan", "password": "nope-nope"}).status_code == 400
    assert client.post("/api/auth/login", json={"username": "muskan", "password": "secret1"}).status_code == 200


def test_sample_kb_ask_with_sources_and_feedback(auth):
    kb = client.get("/api/kbs", headers=auth).json()[0]
    assert kb["docs"] == 1 and kb["chunks"] > 10
    r = client.post(f"/api/kbs/{kb['id']}/ask", json={"question": "Why is accuracy misleading for fraud detection?"}, headers=auth).json()
    assert r["answer_type"] == "extractive" and "imbalanced" in r["sources"][0]["text"].lower() and r["terms"]
    assert client.post(f"/api/qa/{r['id']}/feedback", json={"value": 1}, headers=auth).status_code == 200
    s = client.get(f"/api/kbs/{kb['id']}/stats", headers=auth).json()
    assert s["questions"] == 1 and s["up"] == 1
    assert len(client.get(f"/api/kbs/{kb['id']}/history", headers=auth).json()) == 1


def test_upload_index_and_delete(auth):
    kid = client.post("/api/kbs", json={"name": "Notes"}, headers=auth).json()["id"]
    assert client.post(f"/api/kbs/{kid}/ask", json={"question": "anything"}, headers=auth).status_code == 400  # empty KB
    txt = b"The Kubernetes scheduler assigns pods to nodes based on resource requests.\n\nIngress controllers route external traffic to services inside the cluster."
    assert client.post(f"/api/kbs/{kid}/documents", files=[("files", ("k8s.txt", txt))], headers=auth).status_code == 200
    r = client.post(f"/api/kbs/{kid}/ask", json={"question": "what assigns pods to nodes?"}, headers=auth).json()
    assert r["sources"][0]["source"] == "k8s.txt"
    assert client.post(f"/api/kbs/{kid}/documents", files=[("files", ("x.exe", b"hi"))], headers=auth).status_code == 400
    doc = client.get(f"/api/kbs/{kid}", headers=auth).json()["documents"][0]
    assert client.delete(f"/api/documents/{doc['id']}", headers=auth).status_code == 200


def test_custom_evaluation(auth):
    kb = client.get("/api/kbs", headers=auth).json()[0]
    r = client.post(f"/api/kbs/{kb['id']}/eval/run", headers=auth).json()
    assert r["n"] >= 10 and r["summary"]["hybrid"]["hit@3"] >= 0.75 and len(r["questions"]) == r["n"]


def test_isolation_between_users(auth):
    kb = client.get("/api/kbs", headers=auth).json()[0]
    other = {"Authorization": "Bearer " + client.post("/api/auth/demo").json()["token"]}
    assert client.get(f"/api/kbs/{kb['id']}", headers=other).status_code == 404
    assert client.post(f"/api/kbs/{kb['id']}/ask", json={"question": "x"}, headers=other).status_code == 404
