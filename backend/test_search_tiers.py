from fastapi.testclient import TestClient

from .main import create_app


def test_search_tiers_and_highlights(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        for title, content in [("完整", "API发生电费发"), ("关键词", "API 发生 电费"),
                               ("部分", "API接口说明")]:
            client.post("/api/v1/notes", json={"title": title, "content": content})
        result = client.get("/api/v1/items", params={"q": "API发生电费发"}).json()
        assert result["items"][0]["matchType"] == "full"
        assert result["matchCounts"]["partial"] >= 1
        partial = next(i for i in result["items"] if i["title"] == "部分")
        assert "api" in partial["matchTerms"]
