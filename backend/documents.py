from pathlib import Path
import re

import mutagen
from docx import Document
from docx.table import Table
from pypdf import PdfReader


DOCUMENTS = {"txt", "md", "pdf", "docx"}
MEDIA = {"mp3": "audio", "wav": "audio", "mp4": "video"}


def text_blocks(text):
    blocks = []
    for paragraph in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n")):
        if paragraph.strip():
            blocks.append({"text": paragraph, "label": f"第 {len(blocks) + 1} 段"})
    return blocks


def word_blocks(path):
    blocks = []
    table_number = 0
    paragraph = 0
    for element in Document(path).iter_inner_content():
        if isinstance(element, Table):
            table_number += 1
            for number, row in enumerate(element.rows, 1):
                text = " | ".join(cell.text for cell in row.cells)
                if text.strip():
                    blocks.append({"text": text, "label": f"表 {table_number} · 第 {number} 行"})
        elif element.text.strip():
            paragraph += 1
            blocks.append({"text": element.text, "label": f"第 {paragraph} 段"})
    return blocks


def parse(path: Path, fmt: str):
    if fmt in MEDIA:
        media = mutagen.File(path)
        if media is None or media.info.length <= 0:
            raise ValueError("无法读取媒体时长")
        return [], round(media.info.length * 1000)
    if fmt == "pdf":
        reader = PdfReader(path)
        blocks = []
        for page, source in enumerate(reader.pages, 1):
            text = source.extract_text() or ""
            if text.strip():
                blocks.append({"page": page, "label": f"第 {page} 页", "text": text})
        return blocks, None
    if fmt == "docx":
        return word_blocks(path), None
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return text_blocks(data.decode(encoding)), None
        except UnicodeDecodeError:
            continue
    raise ValueError("请使用 UTF-8 或 GB18030 编码的文本文件")


def make_segments(item, blocks):
    segments = []
    for index, block in enumerate(blocks):
        text = block["text"]
        start = 0
        while start < len(text):
            end = min(start + 600, len(text))
            if end < len(text):
                cuts = list(re.finditer(r"[。！？\n]", text[start + 350:end]))
                if cuts:
                    end = start + 350 + cuts[-1].end()
            content = text[start:end].strip()
            if content:
                segments.append({**block, "id": f"p{index}-{start}", "text": content,
                                 "kind": "body", "offset": start})
            if end == len(text):
                break
            start = end - 60
    if item["remark"].strip():
        segments.append({"id": "remark", "kind": "remark", "label": "用户备注",
                         "text": item["remark"]})
    for marker in item["markers"]:
        seconds = marker["ms"] // 1000
        segments.append({"id": marker["id"], "kind": "marker", "text": marker["text"],
                         "ms": marker["ms"], "label": f"手工标记 · {seconds // 60:02}:{seconds % 60:02}"})
    return segments
