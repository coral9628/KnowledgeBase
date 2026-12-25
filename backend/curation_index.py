"""Persist duplicate candidates and refresh only changed documents."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from . import curation
from .storage import read, write


class CurationIndex:
    def __init__(self, lib):
        self.lib = lib
        self.path = lib.root / "curation-index.json"
        saved = read(self.path) if self.path.exists() else {}
        self.versions = saved.get("versions", {})
        self.pairs = saved.get("pairs", {})
        self.has_text = saved.get("hasText", {})
        self.dirty = 0
        self.pending = set()
        self.running = False
        self.closed = False
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="curation")
        with lib.lock:
            self.pending.update(key for key, item in lib.items.items()
                                if self.versions.get(key) != item["version"])
            self.pending.update(key for key in self.versions if key not in lib.items)
            lib.on_change = self.changed
            self.start_locked()

    def start_locked(self):
        if self.pending and not self.running and not self.closed:
            self.running = True
            self.pool.submit(self.work)

    def changed(self, item_id):
        with self.lib.lock:
            if self.closed:
                return
            self.pending.add(item_id)
            self.start_locked()

    def rebuild(self):
        with self.lib.lock:
            self.pending.update(self.lib.items)
            self.pending.update(self.versions)
            self.start_locked()
            return len(self.pending)

    def flush_locked(self):
        if self.dirty:
            try:
                write(self.path, {"versions": self.versions, "pairs": self.pairs, "hasText": self.has_text})
                self.dirty = 0
            except OSError:
                import logging
                logging.exception("Could not persist curation index")

    def work(self):
        while True:
            with self.lib.lock:
                if not self.pending or self.closed:
                    self.flush_locked()
                    self.running = False
                    return
                item_id = self.pending.pop()
                item = self.lib.items.get(item_id)
                others = list(self.lib.items.values())
            try:
                matches = {}
                if item:
                    text = curation.normalize(curation.document_text(item))
                    if text:
                        grams = curation.shingles(text)
                        for other in others:
                            if other["id"] == item_id:
                                continue
                            value = curation.normalize(curation.document_text(other))
                            if not value:
                                continue
                            if text == value:
                                score, kind = 1.0, "same_text"
                            else:
                                other_grams = curation.shingles(value)
                                score = len(grams & other_grams) / len(grams | other_grams)
                                if score < 0.72:
                                    continue
                                kind = "similar"
                            left, right = sorted((item["id"], other["id"]))
                            matches[left + ":" + right] = {
                                "leftId": left, "rightId": right,
                                "leftVersion": item["version"] if left == item_id else other["version"],
                                "rightVersion": item["version"] if right == item_id else other["version"],
                                "score": round(score, 4), "kind": kind}
                with self.lib.lock:
                    current = self.lib.items.get(item_id)
                    if (current and (not item or current["version"] != item["version"])) or (item and not current):
                        self.pending.add(item_id)
                        continue
                    self.pairs = {key: pair for key, pair in self.pairs.items()
                                  if item_id not in (pair["leftId"], pair["rightId"])}
                    for key, pair in matches.items():
                        left = self.lib.items.get(pair["leftId"])
                        right = self.lib.items.get(pair["rightId"])
                        if left and right and left["version"] == pair["leftVersion"] and right["version"] == pair["rightVersion"]:
                            self.pairs[key] = pair
                    if current:
                        self.versions[item_id] = current["version"]
                        self.has_text[item_id] = bool(curation.normalize(curation.document_text(current)))
                    else:
                        self.versions.pop(item_id, None)
                        self.has_text.pop(item_id, None)
                    self.dirty += 1
                    if self.dirty >= 50:
                        self.flush_locked()
            except Exception:
                # Leave the version unindexed so a rebuild or restart can retry.
                import logging
                logging.exception("Curation index update failed")

    def results(self, decisions, include_reviewed):
        with self.lib.lock:
            result = []
            for pair in self.pairs.values():
                left = self.lib.items.get(pair["leftId"])
                right = self.lib.items.get(pair["rightId"])
                if not left or not right or left["version"] != pair["leftVersion"] or right["version"] != pair["rightVersion"]:
                    continue
                key = curation.review_key(left, right)
                decision = decisions.get(key)
                if decision and not include_reviewed:
                    continue
                result.append({"key": key, "left": curation.describe(left), "right": curation.describe(right),
                               "score": pair["score"], "kind": pair["kind"], "decision": decision})
            result.sort(key=lambda p: (-p["score"], p["key"]))
            scanned = sum(1 for key, present in self.has_text.items()
                          if present and key in self.lib.items and self.versions.get(key) == self.lib.items[key]["version"])
            return result, scanned, self.running

    def close(self):
        with self.lib.lock:
            self.closed = True
            self.lib.on_change = None
        self.pool.shutdown(wait=True)
