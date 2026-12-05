import csv
import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas import LABELS, MAX_BODY


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "history.sqlite3")) as test:
        yield test


def test_real_model_single_and_openapi(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["model_version"] == "1.0.0"
    assert client.get("/openapi.json").json()["paths"]["/api/analyze"]["post"]["requestBody"]
    response = client.post("/api/analyze", json={"text": "Спасибо, качество отличное!"})
    assert response.status_code == 201
    result = response.json()
    (prediction,) = result["predictions"]
    assert prediction["text"] == "Спасибо, качество отличное!"
    assert prediction["label"] == "positive"
    assert set(prediction["scores"]) == set(LABELS)
    assert sum(prediction["scores"].values()) == pytest.approx(1)
    assert sum(result["counts"].values()) == 1


def test_batch_persistence_export_and_cascade(tmp_path):
    path = tmp_path / "history.sqlite3"
    with TestClient(create_app(path)) as client:
        response = client.post(
            "/api/analyze/csv",
            content='text\n=1+1\n"Спасибо, супер!"\n'.encode(),
            headers={"Content-Type": "text/csv"},
        )
        assert response.status_code == 201
        run = response.json()
        run_id = run["id"]
        assert [p["position"] for p in run["predictions"]] == [1, 2]

    with TestClient(create_app(path)) as client:
        assert client.get("/api/runs").json()[0]["id"] == run_id
        assert client.get(f"/api/runs/{run_id}").json() == run
        exported = client.get(f"/api/runs/{run_id}/export")
        assert "attachment" in exported.headers["Content-Disposition"]
        rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig")), delimiter=";"))
        assert [row["text"] for row in rows] == ["'=1+1", "Спасибо, супер!"]
        assert client.delete(f"/api/runs/{run_id}").status_code == 204
        assert client.get(f"/api/runs/{run_id}").status_code == 404
        assert client.get(f"/api/runs/{run_id}/export").status_code == 404
        assert client.get("/api/runs").json() == []
    with sqlite3.connect(path) as database:
        assert database.execute("SELECT count(*) FROM predictions").fetchone()[0] == 0


@pytest.mark.parametrize("body", [{"text": " "}, {"text": "я" * 3001}, {"text": 1}, {"text": "\0"}])
def test_invalid_text_does_not_create_history(client, body):
    assert client.post("/api/analyze", json=body).status_code == 422
    assert client.get("/api/runs").json() == []


def test_reject_oversized_or_invalid_requests(client):
    assert client.post("/api/analyze/csv", content=b"a").status_code == 415
    oversized = b"x" * (MAX_BODY + 1)
    assert (
        client.post(
            "/api/analyze/csv", content=oversized, headers={"Content-Type": "text/csv"}
        ).status_code
        == 413
    )
    assert (
        client.post(
            "/api/analyze/csv", content=b"wrong\na", headers={"Content-Type": "text/csv"}
        ).status_code
        == 422
    )
    assert client.get("/api/runs").json() == []


def test_text_roundtrips_as_data(client):
    text = '<b>Проверка</b> "текст"'
    response = client.post(
        "/api/analyze", content=json.dumps({"text": text}), headers={"Content-Type": "application/json"}
    )
    assert response.json()["predictions"][0]["text"] == text
