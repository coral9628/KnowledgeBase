from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from threading import RLock
from uuid import uuid4

from fastapi import HTTPException

from .documents import make_segments, text_blocks
from .search import Index


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def summary(item):
    return {key: value for key, value in item.items() if key not in ("segments", "content")}


class Library:
    def __init__(self, root: Path):
        self.root = root
        self.lock = RLock()
        self.on_change = None
        self.index = Index()
        self.items = {}
        self.answers = {}
        self.jobs = {}
        for folder in ("items", "answers", "imports", "uploads"):
            (root / folder).mkdir(exist_ok=True, parents=True)
        for file in (root / "answers").glob("*.json"):
            answer = read(file)
            if answer["status"] in ("searching", "generating"):
                answer.update(status="failed", message="上次生成已中断，请重试")
                write(file, answer)
            self.answers[answer["id"]] = answer
        for file in (root / "imports").glob("*.json"):
            job = read(file)
            if job["status"] in ("waiting", "processing"):
                job.update(status="failed", message="导入已中断，可重新处理")
                write(file, job)
            self.jobs[job["id"]] = job
        for directory in (root / "items").iterdir():
            if not directory.is_dir():
                continue
            if (directory / "deleted").exists():
                self.finish_delete(directory.name)
                continue
            current = directory / "current.json"
            if current.exists():
                item = read(current)
                self.items[item["id"]] = item
                self.index.replace(item)

    def get(self, item_id, version=None):
        item = self.items.get(item_id)
        if not item:
            raise HTTPException(404, "资料不存在")
        if version is not None and item["version"] != version:
            raise HTTPException(409, "资料已更新，请刷新后重试")
        return item

    def save(self, item):
        with self.lock:
            directory = self.root / "items" / item["id"]
            directory.mkdir(exist_ok=True)
            previous = self.items.get(item["id"])
            if previous:
                snapshot = directory / f'snapshot-{previous["version"]}.json'
                if not snapshot.exists():
                    write(snapshot, previous)
            if item["format"] == "note":
                note = directory / f'{item["version"]}.md'
                note.write_text(item["content"], encoding="utf-8")
                item["segments"] = make_segments(item, text_blocks(item["content"]))
            else:
                blocks = [part for part in item["segments"] if part["kind"] == "body"]
                item["segments"] = blocks + make_segments(item, [])
            item["updated"] = now()
            write(directory / f'snapshot-{item["version"]}.json', item)
            write(directory / "current.json", item)
            self.items[item["id"]] = item
            self.index.replace(item)
            if self.on_change:
                self.on_change(item["id"])
            return item

    def create(self, title, fmt, kind, tags, **kwargs):
        return {"id": uuid4().hex, "version": 1, "title": title, "format": fmt,
                "tags": tags, "kind": kind, "remark": "", "markers": [],
                "created": now(), "status": "completed", "segments": [], **kwargs}

    def save_answer(self, answer):
        write(self.root / "answers" / f'{answer["id"]}.json', answer)
        self.answers[answer["id"]] = answer

    def save_job(self, job):
        write(self.root / "imports" / f'{job["id"]}.json', job)
        self.jobs[job["id"]] = job

    def finish_delete(self, item_id):
        for answer in list(self.answers.values()):
            if not any(c["itemId"] == item_id for c in answer["citations"] + answer["candidates"]):
                continue
            for citation in answer["citations"] + answer["candidates"]:
                if citation["itemId"] == item_id:
                    citation.update(text="", state="deleted")
            self.save_answer(answer)
        for job in list(self.jobs.values()):
            if job.get("itemId") == item_id:
                (self.root / "imports" / f'{job["id"]}.json').unlink(missing_ok=True)
                self.jobs.pop(job["id"])
        shutil.rmtree(self.root / "items" / item_id)

    def delete(self, item_id, version):
        with self.lock:
            self.get(item_id, version)
            (self.root / "items" / item_id / "deleted").touch()
            self.items.pop(item_id)
            self.index.remove(item_id)
            self.finish_delete(item_id)
            if self.on_change:
                self.on_change(item_id)
