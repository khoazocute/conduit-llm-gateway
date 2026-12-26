"""K2b: tiền tố metadata của đoạn = tên tài liệu + các cấp tiêu đề. Không gọi LLM, không tốn phí.

Tiền tố chỉ dùng để LẬP CHỈ MỤC (embedding khi bật `metadata_prefix`, BM25 khi bật `bm25_metadata` ở backend).
`chunk_text` gốc giữ nguyên, nên trích dẫn và vị trí (start_char, end_char) không đổi.

Ví dụ: "Luật Đất đai > Chương II > Điều 12. Những hành vi bị nghiêm cấm".
"""

import os
import re
import unicodedata

# Trần độ dài tiền tố: đủ cho tên bài + 2-3 cấp tiêu đề, không để tiêu đề dài bất thường chiếm phần embedding.
PREFIX_MAX_CHARS = 300
SEPARATOR = " > "
ELLIPSIS = "…"

_MD_TITLE = re.compile(r"^#\s+(\S.*?)\s*#*\s*$")
_UUID_LIKE = re.compile(r"^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def _clean(value: str) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFC", value)).strip()


def title_from_filename(filename: str | None) -> str | None:
    """Tên file bỏ phần mở rộng, '_' thành dấu cách. None nếu tên không mang nghĩa: không có chữ cái nào
    (mã arXiv "1601.02403") hoặc giống UUID."""
    if not filename:
        return None
    stem = os.path.splitext(os.path.basename(filename.replace("\\", "/")))[0]
    stem = _clean(stem.replace("_", " "))
    if not stem or _UUID_LIKE.match(stem.replace(" ", "")):
        return None
    if not any(ch.isalpha() for ch in stem):
        return None
    return stem


def document_title(filename: str | None, normalized_text: str) -> str | None:
    """Tên tài liệu đáng tin cậy nhất có được, theo thứ tự:
    1. Dòng đầu văn bản là tiêu đề Markdown cấp 1 ("# Tên bài") -> lấy dòng đó (Qasper, ConditionalQA).
    2. Tên file có chữ (MLQA: tên bài Wikipedia).
    3. Không có -> None (tiền tố chỉ còn các cấp tiêu đề).
    """
    first_line = next((line for line in normalized_text.split("\n") if line.strip()), "")
    m = _MD_TITLE.match(first_line.strip())
    if m:
        return _clean(m.group(1))
    return title_from_filename(filename)


def chunk_prefix(title: str | None, heading_path: list[str] | None) -> str | None:
    """Ghép tên tài liệu và các cấp tiêu đề. Bỏ cấp trùng cấp liền trước (tiêu đề "# Tên bài" vừa là tên tài liệu
    vừa là heading_path[0]). Quá PREFIX_MAX_CHARS -> giữ tên tài liệu và cấp tiêu đề cuối."""
    parts: list[str] = []
    if title:
        parts.append(_clean(title))
    for heading in heading_path or []:
        heading = _clean(heading)
        if not heading or (parts and heading.casefold() == parts[-1].casefold()):
            continue
        parts.append(heading)
    if not parts:
        return None
    prefix = SEPARATOR.join(parts)
    if len(prefix) > PREFIX_MAX_CHARS and len(parts) > 2:
        prefix = SEPARATOR.join([parts[0], ELLIPSIS, parts[-1]])
    if len(prefix) > PREFIX_MAX_CHARS:
        prefix = prefix[: PREFIX_MAX_CHARS - 1].rstrip() + ELLIPSIS
    return prefix


def index_text(prefix: str | None, text: str) -> str:
    """Chuỗi đưa vào embedding khi bật metadata_prefix: tiền tố, dòng trống, nội dung gốc."""
    return f"{prefix}\n\n{text}" if prefix else text
