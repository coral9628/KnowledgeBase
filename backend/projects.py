"""Project timelines and explicit links to library sources."""
from datetime import datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from .library import Input, Text, Title
from .storage import now, read, write

router = APIRouter()
EventType = Literal["prd", "meeting", "commit", "release", "decision", "standard", "environment", "issue"]


class ProjectInput(Input):
    name: Title
    description: str = ""


class EventInput(Input):
    title: Title
    type: EventType
    occurred: str
    summary: Text
    itemIds: list[str] = Field(default_factory=list, max_length=50)
    relatedIds: list[str] = Field(default_factory=list, max_length=50)
    reference: str = ""


def folder(lib):
    path = lib.root / "projects"
    path.mkdir(exist_ok=True)
    return path


def load(lib, project_id):
    if len(project_id) != 32 or any(c not in "0123456789abcdef" for c in project_id):
        raise HTTPException(404, "项目不存在")
    path = folder(lib) / (project_id + ".json")
    if not path.is_file():
        raise HTTPException(404, "项目不存在")
    return read(path)


def save(lib, project):
    project["updated"] = now()
    write(folder(lib) / (project["id"] + ".json"), project)


def linked_items(lib, project_id):
    project = load(lib, project_id)
    return {link["itemId"] for event in project["events"] for link in event["sources"]
            if link["itemId"] in lib.items}


def public(lib, project):
    result = {**project, "events": []}
    for event in sorted(project["events"], key=lambda e: (e["occurred"], e["created"]), reverse=True):
        sources = []
        for source in event["sources"]:
            item = lib.items.get(source["itemId"])
            state = "deleted" if not item else "updated" if item["version"] != source["version"] else "valid"
            sources.append({**source, "state": state})
        result["events"].append({**event, "sources": sources})
    return result


@router.get("/projects")
def projects(request: Request):
    lib = request.app.state.lib
    with lib.lock:
        entries = [read(path) for path in folder(lib).glob("*.json")]
        return [{k: p[k] for k in ("id", "name", "description", "updated")} |
                {"eventCount": len(p["events"])} for p in sorted(entries, key=lambda p: p["updated"], reverse=True)]


@router.post("/projects", status_code=201)
def create(request: Request, body: ProjectInput):
    lib = request.app.state.lib
    with lib.lock:
        project = {"id": uuid4().hex, **body.model_dump(), "created": now(), "events": []}
        save(lib, project)
        return project


@router.get("/projects/{project_id}")
def detail(request: Request, project_id: str):
    lib = request.app.state.lib
    with lib.lock:
        return public(lib, load(lib, project_id))


@router.post("/projects/{project_id}/events", status_code=201)
def add_event(request: Request, project_id: str, body: EventInput):
    lib = request.app.state.lib
    with lib.lock:
        project = load(lib, project_id)
        try:
            occurred = datetime.strptime(body.occurred, "%Y-%m-%d").date().isoformat()
        except ValueError:
            raise HTTPException(422, "事件日期应为 YYYY-MM-DD")
        existing = {event["id"] for event in project["events"]}
        if not set(body.relatedIds).issubset(existing):
            raise HTTPException(422, "关联事件不属于当前项目")
        sources = []
        for item_id in dict.fromkeys(body.itemIds):
            item = lib.get(item_id)
            sources.append({"itemId": item_id, "version": item["version"], "title": item["title"]})
        # 将事件说明作为可检索的本地记录，保留其独立引用位置。
        record = lib.create(body.title, "note", "document", [], content=(
            f"{project['name']} · {occurred} · {body.type}\n\n{body.summary}"
            + (f"\n\n编号 {body.reference}" if body.reference else "")))
        lib.save(record)
        if request.app.state.auto_tagging:
            from .taxonomy import run_tagging
            request.app.state.pool.submit(run_tagging, lib, record["id"], record["version"])
        sources.append({"itemId": record["id"], "version": record["version"], "title": record["title"]})
        project["events"].append({"id": uuid4().hex, "title": body.title, "type": body.type,
                                  "occurred": occurred, "summary": body.summary,
                                  "reference": body.reference, "sources": sources,
                                  "relatedIds": list(dict.fromkeys(body.relatedIds)), "created": now()})
        save(lib, project)
        return public(lib, project)


@router.get("/projects/{project_id}/sources/{item_id}/{version}")
def historical_source(request: Request, project_id: str, item_id: str, version: int):
    lib = request.app.state.lib
    with lib.lock:
        project = load(lib, project_id)
        if not any(s["itemId"] == item_id and s["version"] == version
                   for e in project["events"] for s in e["sources"]):
            raise HTTPException(404, "关联资料不存在")
        item = lib.get(item_id)
        if item["version"] == version:
            return item
        path = lib.root / "items" / item_id / f"snapshot-{version}.json"
        if not path.is_file():
            raise HTTPException(404, "该历史版本未保存")
        return read(path)
