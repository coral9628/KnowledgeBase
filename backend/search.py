from collections import Counter, defaultdict
from math import log
import re

import jieba


STOP = {"什么", "请问", "帮我", "一下", "的", "了", "是", "和", "吗", "有哪些", "如何", "怎么", "哪天"}


def terms(text):
    value = text.casefold()
    words = {word for word in jieba.lcut(value) if word.strip() and word not in STOP
             and re.search(r"\w", word)}
    for span in re.findall(r"[\u4e00-\u9fff]{2,}", value):
        words.update(span[i:i+2] for i in range(len(span) - 1) if span[i:i+2] not in STOP)
    return words


class Index:
    def __init__(self):
        self.postings = defaultdict(dict)
        self.counts = {}
        self.lengths = {}
        self.total_length = 0
        self.keys = {}
        self.segments = {}

    def remove(self, item_id):
        for key in self.keys.pop(item_id, []):
            self.total_length -= self.lengths.pop(key)
            for word in self.counts.pop(key):
                self.postings[word].pop(key, None)
                if not self.postings[word]:
                    del self.postings[word]
            del self.segments[key]

    def replace(self, item):
        self.remove(item["id"])
        entries = [*item["segments"], {"id": "meta", "kind": "meta", "label": "资料信息",
                   "text": " ".join([item["title"], *item["tags"], item.get("sourcePath", "")])}]
        keys = []
        for segment in entries:
            key = (item["id"], segment["id"])
            keys.append(key)
            self.segments[key] = segment
            counts = Counter(word for word in jieba.lcut(segment["text"].casefold()) if word.strip())
            counts.update(terms(segment["text"]))
            self.counts[key] = counts
            self.lengths[key] = sum(counts.values())
            self.total_length += self.lengths[key]
            for word, count in counts.items():
                self.postings[word][key] = count
        self.keys[item["id"]] = keys

    def search(self, question, allowed, evidence=False):
        query = question.strip().casefold()
        words = terms(query)
        scores = Counter()
        total = max(len(self.segments), 1)
        average = self.total_length / total or 1
        for word in words:
            posting = self.postings.get(word, {})
            weight = log(1 + (total - len(posting) + 0.5) / (len(posting) + 0.5))
            for key, count in posting.items():
                if key[0] not in allowed:
                    continue
                if evidence and self.segments[key]["kind"] == "meta":
                    continue
                length = self.lengths[key]
                scores[key] += weight * count * 2.2 / (count + 1.2 * (0.25 + 0.75 * length / average))
        for key in scores:
            if query in self.segments[key]["text"].casefold():
                scores[key] += 4
        return [(key[0], self.segments[key]) for key, _ in scores.most_common()]


def match_details(query, text):
    query = query.strip().casefold()
    value = text.casefold()
    primary = {word for word in jieba.lcut(query) if word.strip() and word not in STOP
               and re.search(r"\w", word) and (len(word) > 1 or len(query) == 1)}
    if not primary:
        primary = terms(query)
    matched = sorted((word for word in terms(query) | primary
                      if word in value and (len(word) > 1 or len(query) == 1)),
                     key=lambda word: (-len(word), word))
    if query and query in value:
        return "full", [query, *[word for word in matched if word != query]]
    if primary and all(word in value for word in primary):
        return "keywords", matched
    return "partial", matched
