import time

from fastapi.testclient import TestClient

from .main import create_app


def test_curation_review_and_version_reset(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        base = "/api/v1"
        def note(title, content):
            return client.post(base + "/notes", json={"title": title, "content": content}).json()
        left = note("退款规范", "退款申请需要人工审核。")
        right = note("退款规范副本", "退款申请需要人工审核。")
        for _ in range(200):
            result = client.get(base + "/curation").json()
            if not result["indexing"]:
                break
            time.sleep(0.01)
        assert result["total"] == 1
        pair = result["items"][0]
        assert pair["kind"] == "same_text"
        body = {"leftId": pair["left"]["id"], "leftVersion": 1,
                "rightId": pair["right"]["id"], "rightVersion": 1}
        assert client.post(base + "/curation/compare", json=body).status_code == 200
        assert client.post(base + "/curation/review", json={**body, "action": "related"}).status_code == 200
        assert client.get(base + "/curation").json()["total"] == 0
        assert client.get(base + "/curation?includeReviewed=true").json()["total"] == 1
        client.patch(base + "/items/" + right["id"], json={
            "version": 1, "title": right["title"], "tags": [], "content": "退款申请需要人工审核。"})
        assert client.get(base + "/curation").json()["total"] == 1
        assert client.post(base + "/curation/compare", json=body).status_code == 409
        assert client.get(base + "/items/" + left["id"]).status_code == 200


def test_tag_review_apply(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        base = "/api/v1"
        item = client.post(base + "/notes", json={"title": "退款", "content": "人工审核", "tags": ["订单"]}).json()
        response = client.post(base + "/curation/tags/apply", json={
            "itemId": item["id"], "version": 1, "tags": ["订单", "退款", "退款"]})
        assert response.status_code == 200
        assert response.json()["tags"] == ["订单", "退款"]
        assert response.json()["version"] == 2
        assert client.post(base + "/curation/tags/apply", json={
            "itemId": item["id"], "version": 1, "tags": []}).status_code == 409


def test_incremental_index_persists_and_removes(tmp_path):
    def settled(client):
        for _ in range(200):
            result = client.get("/api/v1/curation").json()
            if not result["indexing"]:
                return result
            time.sleep(0.01)
        raise AssertionError("index did not settle")
    with TestClient(create_app(tmp_path)) as client:
        base = "/api/v1"
        a = client.post(base + "/notes", json={"title": "A", "content": "退款申请人工审核"}).json()
        b = client.post(base + "/notes", json={"title": "B", "content": "退款申请人工审核"}).json()
        assert settled(client)["total"] == 1
        assert (tmp_path / "curation-index.json").exists()
        client.delete(base + "/items/" + b["id"] + "?version=1")
        assert settled(client)["total"] == 0
        assert client.get(base + "/items/" + a["id"]).status_code == 200
        assert client.post(base + "/curation/rebuild").status_code == 202
        settled(client)
    with TestClient(create_app(tmp_path)) as client:
        assert settled(client)["total"] == 0
