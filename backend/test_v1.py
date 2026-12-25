import asyncio
import json

import httpx
from io import BytesIO
import time
import wave

from docx import Document
from fastapi.testclient import TestClient
import pytest
from reportlab.pdfgen.canvas import Canvas

from . import qa
from .main import create_app
from .qa import Draft, Fact


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as api:
        yield api


def note(api, text, tags=None):
    response = api.post("/api/v1/notes", json={"title": "项目记录", "content": text, "tags": tags or []})
    assert response.status_code == 201, response.text
    return response.json()


def wait(api, path):
    for _ in range(200):
        result = api.get(path).json()
        if result["status"] not in {"searching", "generating", "waiting", "processing"}:
            return result
        time.sleep(0.025)
    raise AssertionError(result)


def upload(api, filename, data):
    result = api.post("/api/v1/imports", files={"file": (filename, data)})
    assert result.status_code == 202, result.text
    return wait(api, "/api/v1/imports/" + result.json()["id"])


def ask(api, question, **kwargs):
    response = api.post("/api/v1/answers", json={"question": question, **kwargs})
    assert response.status_code == 202, response.text
    return wait(api, "/api/v1/answers/" + response.json()["id"])


async def model(question, evidence, correction):
    return Draft(facts=[Fact(text=part["text"], evidence=index, quote=part["text"])
                        for index, part in enumerate(evidence, 1)])


def test_notes_search_and_restart(tmp_path):
    with TestClient(create_app(tmp_path)) as api:
        first = note(api, "项目甲的交付要求是测试报告", ["项目甲"])
        second = note(api, "项目乙的交付要求是申请单", ["项目乙"])
        assert api.get("/api/v1/items", params={"q": "测试报告", "tag": "项目乙"}).json()["total"] == 0
        assert api.get("/api/v1/tags").json() == ["项目乙", "项目甲"]
        assert api.patch("/api/v1/items/" + first["id"], json={
            "version": 1, "content": "交付清单", "title": "新标题", "tags": []
        }).status_code == 200
        assert api.delete("/api/v1/items/" + first["id"] + "?version=1").status_code == 409
        assert api.delete("/api/v1/items/" + second["id"] + "?version=1").status_code == 200
    with TestClient(create_app(tmp_path)) as api:
        assert api.get("/api/v1/items", params={"q": "测试报告"}).json()["total"] == 0
        assert api.get("/api/v1/items", params={"q": "交付清单"}).json()["total"] == 1


def test_imports(client):
    first = upload(client, "工作记录.txt", "支付流程".encode())
    assert first["status"] == "completed"
    duplicate = upload(client, "另一个名字.txt", "支付流程".encode())
    assert duplicate["status"] == "duplicate"
    assert duplicate["itemId"] == first["itemId"]
    assert upload(client, "工作记录.txt", "不同内容".encode())["status"] == "completed"
    assert upload(client, "错误.pdf", b"invalid")["status"] == "failed"
    assert client.get("/api/v1/items").json()["total"] == 2


def test_pdf_word_and_media(client):
    client.app.state.generate = model
    stream = BytesIO()
    pdf = Canvas(stream)
    pdf.drawString(100, 700, "first page")
    pdf.showPage()
    pdf.drawString(100, 700, "release 66")
    pdf.save()
    upload(client, "合同.pdf", stream.getvalue())
    result = ask(client, "release")
    assert result["citations"][0]["page"] == 2
    doc = Document()
    doc.add_paragraph("项目简介")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "部署步骤"
    stream = BytesIO()
    doc.save(stream)
    upload(client, "手册.docx", stream.getvalue())
    assert ask(client, "部署步骤")["citations"][0]["label"] == "表 1 · 第 1 行"
    stream = BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", ""))
        wav.writeframes(bytes(32000))
    item = upload(client, "会议.wav", stream.getvalue())
    path = "/api/v1/items/" + item["itemId"]
    assert client.get(path + "/file", headers={"Range": "bytes=0-9"}).status_code == 206
    assert ask(client, "会议时间", scope="item", value=item["itemId"])["status"] == "empty"
    assert client.post(path + "/markers", json={"ms": 1234, "text": "会议时间已改", "version": 1}).status_code == 200
    source = ask(client, "会议时间")["citations"][0]
    assert source["ms"] == 1234 and source["kind"] == "marker"


def test_citations_versions_and_deletion(client):
    client.app.state.generate = model
    one = note(client, "上线日期为6月18日", ["项目A"])
    note(client, "上线日期为6月20日", ["项目B"])
    first = ask(client, "上线日期", scope="tag", value="项目A")
    second = ask(client, "上线日期", scope="tag", value="项目B")
    assert len(first["citations"]) == 1
    assert first["citations"][0]["itemId"] == one["id"]
    assert second["citations"][0]["itemId"] != one["id"]
    url = "/api/v1/answers/" + first["id"] + "/citations/1"
    assert client.get(url).json()["state"] == "valid"
    path = "/api/v1/items/" + one["id"]
    client.patch(path, json={"version": 1, "title": "记录", "content": "上线日期已调整", "tags": ["项目A"]})
    assert client.get(url).json()["state"] == "updated"
    client.delete(path + "?version=2")
    assert client.get(url).json()["state"] == "deleted"
    assert client.get(url).json()["text"] == ""
    assert ask(client, "上线日期", scope="tag", value="项目A")["status"] == "empty"


def test_invalid_evidence_and_cancellation(client):
    note(client, "上线时间为5月")
    async def invented(question, evidence, correction):
        return Draft(facts=[Fact(text="上线时间为9月", evidence=1, quote="上线时间为5月")])
    client.app.state.generate = invented
    answer = ask(client, "上线时间")
    assert answer["status"] == "failed" and not answer["citations"]

    async def delayed(question, evidence, correction):
        await asyncio.sleep(10)
    client.app.state.generate = delayed
    response = client.post("/api/v1/answers", json={"question": "上线时间"}).json()
    url = "/api/v1/answers/" + response["id"]
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert client.get(url).json()["facts"] == []


def test_source_snapshots_and_repeated_references(client):
    note(client, "上线时间为6月18日。交付物为测试报告。")

    async def multiple(question, evidence, correction):
        return Draft(facts=[
            Fact(text="上线时间为6月18日", evidence=1, quote="上线时间为6月18日"),
            Fact(text="交付物为测试报告", evidence=1, quote="交付物为测试报告")
        ])

    client.app.state.generate = multiple
    result = ask(client, "上线时间")
    assert len(result["citations"]) == 1
    assert [item["number"] for item in result["facts"]] == [1, 1]
    assert result["citations"][0]["text"] == "上线时间为6月18日\n交付物为测试报告"

def test_online_model_config_and_citations(client, tmp_path, monkeypatch):
    config = tmp_path / ".env"
    monkeypatch.setattr(qa, "ENV_FILE", config)
    for name in ("KB_API_KEY", "KB_MODEL", "KB_API_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    config.write_text("KB_API_KEY=\n", encoding="utf-8")
    note(client, "上线时间为6月18日。")
    requests = []

    async def send(self, url, **kwargs):
        requests.append((url, kwargs))
        content = json.dumps({"facts": [
            {"text": "上线时间为6月18日", "evidence": 1, "quote": "上线时间为6月18日"}
        ]})
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", send)
    assert not client.get("/api/v1/health").json()["modelAvailable"]
    offline = ask(client, "上线时间")
    assert offline["status"] == "failed" and offline["candidates"]
    assert not requests

    config.write_text("KB_API_KEY=test-only\nKB_API_BASE_URL=https://example.invalid/v1/\n"
                      "KB_MODEL=test-model\n", encoding="utf-8-sig")
    assert client.get("/api/v1/health").json()["modelAvailable"]
    answer = ask(client, "上线时间")
    assert answer["status"] == "completed" and answer["citations"][0]["number"] == 1
    assert len(requests) == 1
    url, options = requests[0]
    assert url == "https://example.invalid/v1/chat/completions"
    assert options["headers"]["Authorization"] == "Bearer test-only"
    assert options["json"]["model"] == "test-model"
    assert options["json"]["response_format"] == {"type": "json_object"}
    assert "test-only" not in json.dumps(answer)
    assert "test-only" not in client.get("/api/v1/health").text


def test_online_model_auth_failure(client, monkeypatch):
    monkeypatch.setenv("KB_API_KEY", "test-only")
    monkeypatch.setenv("KB_API_BASE_URL", "https://example.invalid/v1")
    note(client, "上线时间为6月18日。")

    async def reject(self, url, **kwargs):
        return httpx.Response(401, request=httpx.Request("POST", url), text="test-only")

    monkeypatch.setattr(httpx.AsyncClient, "post", reject)
    answer = ask(client, "上线时间")
    assert answer["status"] == "failed" and "认证失败" in answer["message"]
    assert "test-only" not in json.dumps(answer)
    assert answer["candidates"]

