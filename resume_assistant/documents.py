from __future__ import annotations

import base64
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree


class _ResumeHTMLParser(HTMLParser):
    """Turn resume HTML into structured plain text without executing content."""

    BLOCK_TAGS = {
        "address", "article", "aside", "blockquote", "dd", "div", "dl", "dt",
        "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4",
        "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre",
        "section", "table", "tbody", "tfoot", "thead", "tr", "ul",
    }
    SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.links: list[tuple[str, int]] = []

    def _newline(self) -> None:
        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        attributes = {key.lower(): value or "" for key, value in attrs}
        if tag in self.BLOCK_TAGS or tag == "br":
            self._newline()
        if tag == "li":
            self._newline()
            self.parts.append("• ")
        elif tag in {"td", "th"} and self.parts and not self.parts[-1].endswith(("\n", " | ")):
            self.parts.append(" | ")
        elif tag == "img" and attributes.get("alt", "").strip():
            self.parts.append(attributes["alt"].strip())
        elif tag == "a":
            href = attributes.get("href", "").strip()
            if href.startswith("mailto:"):
                href = href[7:].split("?", 1)[0]
            elif href.startswith("tel:"):
                href = href[4:]
            if href.startswith(("http://", "https://")) or "@" in href or re.search(r"\d{7,}", href):
                self.links.append((href, len(self.parts)))
            else:
                self.links.append(("", len(self.parts)))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth:
            return
        if tag == "a" and self.links:
            href, start = self.links.pop()
            visible = "".join(self.parts[start:])
            if href and href.lower() not in visible.lower():
                self.parts.append(f" {href}")
        if tag in {"td", "th"}:
            if self.parts and not self.parts[-1].endswith(("\n", " | ")):
                self.parts.append(" | ")
        elif tag in self.BLOCK_TAGS or tag == "li":
            self._newline()

    def handle_data(self, data: str) -> None:
        if self.skip_depth or not data:
            return
        self.parts.append(data)

    def text(self) -> str:
        value = "".join(self.parts).replace("\xa0", " ")
        value = re.sub(r"[ \t\f\v]+", " ", value)
        value = re.sub(r" *\n *", "\n", value)
        value = re.sub(r"\n{3,}", "\n\n", value)
        return "\n".join(line.strip(" |") for line in value.strip().splitlines())


def _docx_text(payload: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        xml = archive.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs = []
    for paragraph in root.iter(namespace + "p"):
        parts = [node.text or "" for node in paragraph.iter(namespace + "t")]
        if parts:
            paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def _pdf_text(payload: bytes) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise ValueError("读取 PDF 需要安装 pypdf：python3 -m pip install pypdf") from exc
    reader = PdfReader(io.BytesIO(payload))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _html_text(payload: bytes) -> str:
    header = payload[:8192].decode("ascii", errors="ignore")
    declared = re.search(r"charset\s*=\s*['\"]?([A-Za-z0-9._-]+)", header, re.I)
    encodings = [declared.group(1)] if declared else []
    encodings.extend(["utf-8-sig", "gb18030", "big5"])
    source = ""
    for encoding in encodings:
        try:
            source = payload.decode(encoding)
            break
        except (LookupError, UnicodeDecodeError):
            continue
    if not source:
        source = payload.decode("utf-8", errors="replace")
    parser = _ResumeHTMLParser()
    try:
        parser.feed(source)
        parser.close()
    except Exception as exc:
        raise ValueError("HTML 简历结构无法解析") from exc
    return parser.text()


def normalize_text_input(text: str) -> str:
    """Accept pasted plain text or HTML source and return visible resume text."""
    value = str(text or "")
    looks_like_html = bool(
        re.search(r"^\s*<!doctype\s+html\b|<html\b|<body\b", value, re.I)
        or re.search(r"<(?:section|article|div|h[1-6]|table|ul|ol)\b[^>]*>.*?</", value, re.I | re.S)
    )
    return _html_text(value.encode("utf-8")) if looks_like_html else value


def extract_text(filename: str, encoded: str) -> str:
    try:
        payload = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("文件内容不是有效的 Base64") from exc
    if len(payload) > 10 * 1024 * 1024:
        raise ValueError("文件不能超过 10 MB")

    suffix = Path(filename).suffix.lower()
    if suffix == ".docx":
        text = _docx_text(payload)
    elif suffix == ".pdf":
        text = _pdf_text(payload)
    elif suffix in {".html", ".htm", ".xhtml"}:
        text = _html_text(payload)
    elif suffix in {".txt", ".md"}:
        text = payload.decode("utf-8", errors="replace")
    else:
        raise ValueError("当前支持 HTML、PDF、DOCX、TXT 和 Markdown")

    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("没有从文件中提取到文字；扫描版 PDF 暂不支持 OCR")
    return text
