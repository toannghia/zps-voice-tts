"""
Loại bỏ tiêu đề đầu trang (running header), chân trang (footer) và số trang lặp
khi trích xuất văn bản từ PDF hoặc EPUB nhiều trang/chương.

Nguyên tắc an toàn:
- Chỉ xoá dòng ngắn nằm ở đầu hoặc cuối trang/chương và lặp lại trên nhiều trang
  (tối thiểu 3 trang và >= 40% tổng số trang có chữ, giúp bắt được cả header
  chẵn/lẻ xen kẽ trong sách).
- Không xoá tiêu đề chương (ví dụ "Chương 1", "Chương 2", "Phần 1").
"""

from __future__ import annotations

import math
import re

_MAX_HEADER_LEN = 120
_EDGE_LINES = 2

_CHAPTER_HEADING_RE = re.compile(
    r"^(?:chương|phần|bài|mục|tập|quyển|hồi|chapter|part|section|book|vol\.?)\s*#(?:\s*[:.\-–—]?\s*)?$"
)
_PAGE_NUMBER_RE = re.compile(
    r"^(?:(?:trang|page|tr\.?|p\.?)\s*)?\d+(?:\s*/\s*\d+)?$|^[-–—]\s*\d+\s*[-–—]$",
    re.IGNORECASE,
)


def _normalize_candidate(line: str, allow_digit_norm: bool) -> str:
    s = " ".join(line.split()).strip().lower()
    if not s or len(s) > _MAX_HEADER_LEN:
        return ""
    if allow_digit_norm:
        norm = re.sub(r"\d+", "#", s)
        if _CHAPTER_HEADING_RE.fullmatch(norm):
            return s
        return norm
    return s


def strip_page_headers(
    pages: list[str],
    *,
    allow_digit_norm: bool = True,
) -> tuple[list[str], int]:
    """Trả ``(danh_sách_trang_đã_lọc, số_dòng_đã_bỏ)``."""
    raw_pages = [p.replace("\r\n", "\n").replace("\r", "\n").split("\n") for p in pages]
    non_empty_indices = [[i for i, line in enumerate(lines) if line.strip()] for lines in raw_pages]
    non_empty_count = sum(1 for idxs in non_empty_indices if idxs)
    if non_empty_count < 2:
        return pages, 0

    top_keys: set[str] = set()
    bottom_keys: set[str] = set()

    if non_empty_count >= 3:
        threshold = max(3, math.ceil(non_empty_count * 0.4))
        top_counts: dict[str, int] = {}
        bottom_counts: dict[str, int] = {}

        for raw_lines, idxs in zip(raw_pages, non_empty_indices):
            if not idxs:
                continue
            top_line = raw_lines[idxs[0]].strip()
            top_key = _normalize_candidate(top_line, allow_digit_norm)
            if top_key:
                top_counts[top_key] = top_counts.get(top_key, 0) + 1
            if len(idxs) >= 4 and _PAGE_NUMBER_RE.match(top_line):
                second_key = _normalize_candidate(raw_lines[idxs[1]], allow_digit_norm)
                if second_key and second_key != top_key:
                    top_counts[second_key] = top_counts.get(second_key, 0) + 1

            bot_line = raw_lines[idxs[-1]].strip()
            bot_key = _normalize_candidate(bot_line, allow_digit_norm)
            if bot_key:
                bottom_counts[bot_key] = bottom_counts.get(bot_key, 0) + 1
            if len(idxs) >= 4 and _PAGE_NUMBER_RE.match(bot_line):
                prev_key = _normalize_candidate(raw_lines[idxs[-2]], allow_digit_norm)
                if prev_key and prev_key != bot_key:
                    bottom_counts[prev_key] = bottom_counts.get(prev_key, 0) + 1

        top_keys = {k for k, c in top_counts.items() if c >= threshold}
        bottom_keys = {k for k, c in bottom_counts.items() if c >= threshold}

    removed = 0
    cleaned_pages: list[str] = []

    for orig_page, raw_lines, idxs in zip(pages, raw_pages, non_empty_indices):
        if not idxs:
            cleaned_pages.append(orig_page)
            continue

        start = 0
        limit_top = min(_EDGE_LINES, len(idxs))
        while start < limit_top:
            line = raw_lines[idxs[start]].strip()
            key = _normalize_candidate(line, allow_digit_norm)
            is_page_num = start == 0 and bool(_PAGE_NUMBER_RE.match(line))
            if (key and key in top_keys) or is_page_num:
                start += 1
                removed += 1
            else:
                break

        end = len(idxs)
        limit_bottom = max(start, len(idxs) - _EDGE_LINES)
        while end > limit_bottom:
            line = raw_lines[idxs[end - 1]].strip()
            key = _normalize_candidate(line, allow_digit_norm)
            is_page_num = end == len(idxs) and bool(_PAGE_NUMBER_RE.match(line))
            if (key and key in bottom_keys) or is_page_num:
                end -= 1
                removed += 1
            else:
                break

        if start >= end:
            cleaned_pages.append("")
        else:
            cleaned_pages.append("\n".join(raw_lines[idxs[start] : idxs[end - 1] + 1]))

    return cleaned_pages, removed
