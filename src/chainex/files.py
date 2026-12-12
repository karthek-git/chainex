"""Text from the attachments of a message: .txt, .eml, .csv and .pdf."""

from __future__ import annotations

import base64
import binascii
import io
import re
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser

MAX_FILE_BYTES = 5_000_000
MAX_CHARS = 60_000


@dataclass
class ExtractedFile:
    name: str
    text: str
    note: str = ""


def _decode(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="replace")


def _strip_html(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", text)


def _eml(payload: bytes) -> str:
    message = BytesParser(policy=policy.default).parsebytes(payload)
    lines = [f"{header}: {message[header]}" for header in ("From", "To", "Cc", "Date", "Subject") if message[header]]
    body = message.get_body(preferencelist=("plain", "html"))
    if body is not None:
        content = body.get_content()
        lines += ["", _strip_html(content) if body.get_content_type() == "text/html" else content]
    names = [part.get_filename() for part in message.iter_attachments() if part.get_filename()]
    if names:
        lines.append(f"\n[Attachments not read: {', '.join(names)}]")
    return "\n".join(lines)


def _pdf(payload: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(payload))
    return "\n\n".join(f"[Page {number}]\n{page.extract_text() or ''}" for number, page in enumerate(reader.pages, 1))


def extract(files: list[dict] | None) -> list[ExtractedFile]:
    """Never raises: a file that cannot be read is reported to the AI step, which then tells the planner."""
    result = []
    for item in files or []:
        name = str(item.get("name") or "file")
        try:
            payload = base64.b64decode(item.get("content_base64") or "", validate=False)
        except (binascii.Error, ValueError):
            result.append(ExtractedFile(name, "", "The file content is not valid base64."))
            continue
        if len(payload) > MAX_FILE_BYTES:
            result.append(ExtractedFile(name, "", "The file is too large to read."))
            continue
        extension = name.lower().rsplit(".", 1)[-1] if "." in name else ""
        try:
            text = _eml(payload) if extension == "eml" else _pdf(payload) if extension == "pdf" else _decode(payload)
        except Exception as error:  # a damaged file must not break the call
            result.append(ExtractedFile(name, "", f"The file could not be read ({type(error).__name__})."))
            continue
        note = "The text was cut." if len(text) > MAX_CHARS else ""
        result.append(ExtractedFile(name, text[:MAX_CHARS], note))
    return result
