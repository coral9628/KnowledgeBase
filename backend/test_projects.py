from fastapi.testclient import TestClient

from .main import create_app
from .qa import Draft, Fact


def test_project_history_and_scope(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        api = "/api/v1"
        source = client.post(api + "/notes", json={"title": "发布规范", "content": "项目甲上线需要测试报告"}).json()
        other = client.post(api + "/notes", json={"title": "其他项目", "content": "项目乙上线需要审批"}).json()
        project = client.post(api + "/projects", json={"name": "项目甲"}).json()
        path = api + "/projects/" + project["id"]
        event = {"title": "发布评审", "type": "meeting", "occurred": "2026-12-01",
                 "summary": "项目甲上线需要测试报告", "itemIds": [source["id"]]}
        result = client.post(path + "/events", json=event)
        assert result.status_code == 201
        assert len(result.json()["events"]) == 1
        assert client.post(path + "/events", json={**event, "occurred": "bad"}).status_code == 422
        assert client.post(path + "/events", json={**event, "relatedIds": ["unknown"]}).status_code == 422
        client.patch(api + "/items/" + source["id"], json={
            "version": 1, "title": "发布规范", "content": "项目甲改用验收报告", "tags": []})
        timeline = client.get(path).json()
        assert timeline["events"][0]["sources"][0]["state"] == "updated"
        snapshot = client.get(path + "/sources/" + source["id"] + "/1").json()
        assert snapshot["content"] == "项目甲上线需要测试报告"
        from .qa import candidates, Question
        evidence = candidates(client.app.state.lib, Question(question="项目乙上线需要审批",
            scope="project", value=project["id"]))
        assert all(part["itemId"] != other["id"] for part in evidence)
        assert client.delete(api + "/items/" + source["id"] + "?version=2").status_code == 200
        assert client.get(path).json()["events"][0]["sources"][0]["state"] == "deleted"
        assert client.get(path + "/sources/" + source["id"] + "/1").status_code == 404
    with TestClient(create_app(tmp_path)) as client:
        assert len(client.get(path).json()["events"]) == 1


def test_folder_import_paths(tmp_path):
    import time
    with TestClient(create_app(tmp_path)) as client:
        response = client.post("/api/v1/imports", files={"file": ("需求.md", b"sample content")},
                               data={"relativePath": "项目/需求/需求.md"})
        assert response.status_code == 202
        job_id = response.json()["id"]
        for _ in range(200):
            job = client.get("/api/v1/imports/" + job_id).json()
            if job["status"] not in ("waiting", "processing"):
                break
            time.sleep(0.025)
        assert job["status"] == "completed"
        item = client.get("/api/v1/items/" + job["itemId"]).json()
        assert item["sourcePath"] == "项目/需求/需求.md"
        invalid = client.post("/api/v1/imports", files={"file": ("a.txt", b"test")},
                              data={"relativePath": "../a.txt"})
        assert invalid.status_code == 422
