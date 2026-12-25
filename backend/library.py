from concurrent.futures import ThreadPoolExecutor
import hashlib
import mimetypes
from pathlib import Path
import shutil
from uuid import uuid4

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

from .documents import DOCUMENTS, MEDIA, make_segments, parse
from .storage import now, summary
from . import taxonomy
from .search import match_details


router = APIRouter()
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[Text, Field(max_length=240)]
Tag = Annotated[Text, Field(max_length=50)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Note(Input):
    title: Title
    content: Text
    tags: list[Tag] = Field(default_factory=list, max_length=30)


class Edit(Input):
    version: int
    title: Title
    tags: list[Tag] = Field(max_length=30)
    remark: str = ""
    content: Text | None = None


class Marker(Input):
    version: int
    ms: int = Field(ge=0)
    text: Text


@router.get("/tags")
def tags(request: Request):
    lib = request.app.state.lib
    with lib.lock:
        return sorted({tag for item in lib.items.values() for tag in item["tags"]})


@router.get("/items")
def items(request: Request, q: str = "", kind: str = "", tag: str = "", page: int = 1):
    lib = request.app.state.lib
    with lib.lock:
        selected = {key: item for key, item in lib.items.items()
                    if (not kind or item["kind"] == kind) and (not tag or tag in item["tags"])}
        hits = {}
        if q.strip():
            ranked = lib.index.search(q, selected)
            priority = {"full": 0, "keywords": 1, "partial": 2}
            for key, segment in ranked:
                tier, words = match_details(q, segment["text"])
                previous = hits.get(key)
                if previous is None or priority[tier] < priority[previous["tier"]]:
                    hits[key] = {"segment": segment, "tier": tier, "words": words}
            ordered = sorted(hits, key=lambda key: priority[hits[key]["tier"]])
        else:
            ordered = sorted(selected, key=lambda key: (selected[key]["updated"], key), reverse=True)
        start = (max(1, page) - 1) * 20
        rows = []
        for key in ordered[start:start + 20]:
            row = summary(selected[key])
            if key in hits:
                hit = hits[key]
                segment = hit["segment"]
                text = segment["text"]
                folded = text.casefold()
                positions = [folded.find(word) for word in hit["words"] if word in folded]
                position = max(0, min(positions, default=0) - 28)
                row["hit"] = {**segment, "text": text[position:position + 110]}
                row["matchType"] = hit["tier"]
                _, title_words = match_details(q, " ".join([selected[key]["title"], *selected[key]["tags"]]))
                row["matchTerms"] = list(dict.fromkeys([*hit["words"], *title_words]))
            rows.append(row)
        counts = {tier: sum(hit["tier"] == tier for hit in hits.values())
                  for tier in ("full", "keywords", "partial")}
        return {"items": rows, "total": len(ordered), "matchCounts": counts}


@router.post("/notes", status_code=201)
def new_note(request: Request, body: Note):
    lib = request.app.state.lib
    item = lib.save(lib.create(body.title, "note", "document", list(dict.fromkeys(body.tags)),
                               content=body.content))
    if request.app.state.auto_tagging:
        request.app.state.pool.submit(taxonomy.run_tagging, lib, item["id"], item["version"])
    return item


@router.get("/items/{item_id}")
def detail(request: Request, item_id: str, version: int | None = None):
    return request.app.state.lib.get(item_id, version)


@router.patch("/items/{item_id}")
def edit(request: Request, item_id: str, body: Edit):
    lib = request.app.state.lib
    with lib.lock:
        current = lib.get(item_id, body.version)
        if body.content is not None and current["format"] != "note":
            raise HTTPException(422, "只允许修改笔记正文")
        changes = body.model_dump(exclude_none=True)
        changes.update(version=body.version + 1, tags=list(dict.fromkeys(body.tags)))
        taxonomy.feedback(lib, current, changes["tags"])
        changes["personalTags"] = taxonomy.personal_tags(changes["tags"])
        return lib.save({**current, **changes})


@router.delete("/items/{item_id}")
def delete(request: Request, item_id: str, version: int):
    request.app.state.lib.delete(item_id, version)
    return {"deleted": True}


@router.get("/items/{item_id}/file")
def original(request: Request, item_id: str, download: bool = False, version: int | None = None):
    lib = request.app.state.lib
    item = lib.get(item_id, version)
    directory = lib.root / "items" / item_id
    if item["format"] == "note":
        path = directory / f'{item["version"]}.md'
        name = item["title"] + ".md"
    else:
        path = directory / "original"
        name = item["filename"]
    if not path.is_file():
        raise HTTPException(404, "原文件已丢失")
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=mime, filename=name,
                        content_disposition_type="attachment" if download else "inline")


def update_marker(lib, item_id, version, marker_id=None, value=None):
    with lib.lock:
        item = lib.get(item_id, version)
        if item["kind"] not in ("audio", "video"):
            raise HTTPException(422, "只有音视频支持时间标记")
        markers = [mark for mark in item["markers"] if mark["id"] != marker_id]
        if marker_id and len(markers) == len(item["markers"]):
            raise HTTPException(404, "标记不存在")
        if value:
            if value.ms > item["duration"]:
                raise HTTPException(422, "标记时间超出媒体时长")
            markers.append({"id": marker_id or uuid4().hex, "text": value.text, "ms": value.ms})
        markers.sort(key=lambda mark: mark["ms"])
        return lib.save({**item, "version": version + 1, "markers": markers})


@router.post("/items/{item_id}/markers")
def add_marker(request: Request, item_id: str, body: Marker):
    return update_marker(request.app.state.lib, item_id, body.version, value=body)


@router.patch("/items/{item_id}/markers/{marker_id}")
def change_marker(request: Request, item_id: str, marker_id: str, body: Marker):
    return update_marker(request.app.state.lib, item_id, body.version, marker_id, body)


@router.delete("/items/{item_id}/markers/{marker_id}")
def remove_marker(request: Request, item_id: str, marker_id: str, version: int):
    return update_marker(request.app.state.lib, item_id, version, marker_id)


def process(lib, job_id, app_state=None):
    with lib.lock:
        job = lib.jobs[job_id]
        job.update(status="processing")
        lib.save_job(job)
    path = lib.root / "uploads" / job_id
    try:
        fmt = job["format"]
        blocks, duration = parse(path, fmt)
        with lib.lock:
            existing = next((item for item in lib.items.values()
                             if item.get("digest") == job["digest"]), None)
            if existing:
                job.update(status="duplicate", itemId=existing["id"], message="该文件已存在")
            else:
                item = lib.create(job["filename"], fmt, MEDIA.get(fmt, "document"), [],
                                  filename=job["filename"], duration=duration, digest=job["digest"],
                                  sourcePath=job.get("relativePath", job["filename"]))
                if not blocks and fmt in DOCUMENTS:
                    item["status"] = "preview"
                item["segments"] = make_segments(item, blocks)
                directory = lib.root / "items" / item["id"]
                directory.mkdir()
                shutil.copyfile(path, directory / "original")
                lib.save(item)
                job.update(status="completed", itemId=item["id"])
                if app_state and app_state.auto_tagging:
                    app_state.pool.submit(taxonomy.run_tagging, lib, item["id"], item["version"])
            lib.save_job(job)
            path.unlink(missing_ok=True)
    except Exception as error:
        with lib.lock:
            job.update(status="failed", message=f"无法处理此文件，请检查格式或文件内容。{str(error)[:120]}")
            lib.save_job(job)


@router.post("/imports", status_code=202)
def upload(request: Request, file: UploadFile, relativePath: str = Form(default="")):
    lib = request.app.state.lib
    name = Path(file.filename or "").name
    if relativePath:
        parts = relativePath.replace("\\", "/").split("/")
        if (len(relativePath) > 1024 or any(part in ("", ".", "..") for part in parts)
                or parts[-1] != name or any(ord(char) < 32 for char in relativePath)):
            raise HTTPException(422, "文件相对路径无效")
        relativePath = "/".join(parts)
    fmt = Path(name).suffix.lower().lstrip(".")
    if fmt not in DOCUMENTS and fmt not in MEDIA:
        raise HTTPException(415, "支持 TXT、MD、PDF、DOCX、MP3、WAV、MP4")
    limit = 1024 * 1024 * (200 if fmt in MEDIA else 30)
    job_id = uuid4().hex
    path = lib.root / "uploads" / job_id
    digest = hashlib.sha256()
    total = 0
    try:
        with path.open("wb") as target:
            while data := file.file.read(1024 * 1024):
                total += len(data)
                if total > limit:
                    raise HTTPException(413, "文件超过大小限制")
                target.write(data)
                digest.update(data)
        if total == 0:
            raise HTTPException(422, "文件为空")
    except Exception:
        path.unlink(missing_ok=True)
        raise
    job = {"id": job_id, "filename": name, "digest": digest.hexdigest(), "format": fmt,
           "status": "waiting", "message": "", "created": now(), "relativePath": relativePath or name}
    with lib.lock:
        lib.save_job(job)
        request.app.state.pool.submit(process, lib, job_id, request.app.state)
        return dict(job)


@router.get("/imports")
def import_list(request: Request):
    lib = request.app.state.lib
    with lib.lock:
        return [dict(job) for job in lib.jobs.values() if job["status"] in ("failed", "waiting", "processing")]


@router.get("/imports/{job_id}")
def import_status(request: Request, job_id: str):
    job = request.app.state.lib.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "任务不存在")
    return dict(job)


@router.post("/imports/{job_id}/retry")
def retry(request: Request, job_id: str):
    lib = request.app.state.lib
    with lib.lock:
        job = import_status(request, job_id)
        if job["status"] != "failed" or not (lib.root / "uploads" / job_id).is_file():
            raise HTTPException(409, "该任务无法重试，请重新导入")
        job.update(status="waiting", message="")
        lib.save_job(job)
        request.app.state.pool.submit(process, lib, job_id, request.app.state)
        return dict(job)
