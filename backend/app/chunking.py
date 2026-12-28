import re
from dataclasses import dataclass


@dataclass
class TextChunk:
    text: str
    section: str
    content_type: str


def _is_table_line(line: str) -> bool:
    return "|" in line and line.strip().startswith("|")


def _content_type(text: str) -> str:
    lower = text.lower()
    if "|" in text and re.search(r"\|\s*:?-{2,}", text):
        return "table"
    if any(word in lower for word in ("chart", "figure", "axis", "legend", "bar graph", "line graph")):
        return "chart_or_figure"
    if any(symbol in text for symbol in ("∑", "√", "≤", "≥", "≈", "∫")):
        return "formula"
    return "text"


def _split_long_block(text: str, max_chars: int, overlap: int) -> list[str]:
    # Split oversized table blocks row-wise while repeating headers; otherwise use word boundaries.
    lines = text.splitlines()
    if lines and all(_is_table_line(line) for line in lines if line.strip()):
        header = lines[:2] if len(lines) > 2 else lines[:1]
        body = lines[len(header):]
        pieces: list[str] = []
        current = list(header)
        for line in body:
            candidate = "\n".join(current + [line])
            if len(candidate) > max_chars and len(current) > len(header):
                pieces.append("\n".join(current))
                current = list(header) + [line]
            else:
                current.append(line)
        if len(current) > len(header):
            pieces.append("\n".join(current))
        return pieces or [text]

    words = text.split()
    pieces = []
    current: list[str] = []
    count = 0
    for word in words:
        addition = len(word) + (1 if current else 0)
        if current and count + addition > max_chars:
            pieces.append(" ".join(current))
            # Keep a small trailing overlap so sentence context is not lost.
            tail: list[str] = []
            tail_len = 0
            for old_word in reversed(current):
                if tail_len + len(old_word) + 1 > overlap:
                    break
                tail.insert(0, old_word)
                tail_len += len(old_word) + 1
            current = tail
            count = sum(len(item) + 1 for item in current)
        current.append(word)
        count += addition
    if current:
        pieces.append(" ".join(current))
    return pieces


def chunk_page(text: str, max_chars: int = 1800, overlap: int = 180) -> list[TextChunk]:
    """Chunk a single page while preserving section headings and table blocks.

    Chunks never cross page boundaries. That invariant makes page citations reliable.
    Markdown tables are grouped as atomic blocks and oversized tables repeat their headers.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    blocks: list[tuple[str, str]] = []
    section = ""
    current: list[str] = []
    current_kind = "paragraph"

    def flush() -> None:
        nonlocal current
        block = "\n".join(current).strip()
        if block:
            blocks.append((block, section))
        current = []

    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,6}\s+", stripped):
            flush()
            section = re.sub(r"^#{1,6}\s+", "", stripped).strip()
            blocks.append((stripped, section))
            current_kind = "paragraph"
            continue
        kind = "table" if _is_table_line(line) else "paragraph"
        if not stripped:
            flush()
            current_kind = "paragraph"
            continue
        if current and kind != current_kind:
            flush()
        current_kind = kind
        current.append(line)
    flush()

    output: list[TextChunk] = []
    for block, block_section in blocks:
        pieces = [block] if len(block) <= max_chars else _split_long_block(block, max_chars, overlap)
        for piece in pieces:
            output.append(TextChunk(text=piece.strip(), section=block_section, content_type=_content_type(piece)))
    return [chunk for chunk in output if chunk.text]


def chunk_page_fixed(text: str, max_chars: int = 1800, overlap: int = 180) -> list[TextChunk]:
    """Fixed-window baseline that still respects page provenance.

    The windows use character counts as a lightweight token-budget approximation and
    overlap by `overlap` characters. Unlike the hierarchical strategy, headings and
    table rows are not treated as semantic boundaries.
    """
    normalized = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    if not normalized:
        return []
    output: list[TextChunk] = []
    start = 0
    while start < len(normalized):
        end = min(start + max_chars, len(normalized))
        if end < len(normalized):
            boundary = normalized.rfind(" ", start, end)
            if boundary > start + int(max_chars * 0.65):
                end = boundary
        value = normalized[start:end].strip()
        if value:
            output.append(TextChunk(text=value, section="", content_type=_content_type(value)))
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return output
