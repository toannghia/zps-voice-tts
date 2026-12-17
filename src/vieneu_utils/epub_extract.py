"""
Trích văn bản từ file sách điện tử .epub - chỉ dùng thư viện chuẩn (zipfile + ElementTree + html.parser).

.epub là file zip chứa file cấu trúc OPF (liệt kê các chương theo đúng thứ tự đọc
trong ``<spine>``) và các file nội dung XHTML/HTML. Không dùng thư viện ngoài để
tránh thêm dependency và giữ nguyên cấu hình đóng gói PyInstaller.

Giữ đúng ranh giới đoạn văn: mỗi đoạn một khối, các đoạn cách nhau một dòng trống
để pipeline TTS tách câu/đoạn tự nhiên. Bỏ qua thẻ ``<script>``, ``<style>``,
``<svg>`` và chú thích phiên âm ``<rt>``/``<rp>`` trong ``<ruby>``.
"""

from __future__ import annotations

import io
import posixpath
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

# Chặn file zip "bom": mỗi thành phần XML/XHTML tối đa 64 MB, tổng cộng 256 MB.
MAX_XML_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024

_FONT_OBFUSCATION_ALGORITHMS = {
    "http://www.idpf.org/2008/embedding",
    "http://ns.adobe.com/pdf/enc#RC",
}

_HTML_MEDIA_TYPES = {
    "application/xhtml+xml",
    "text/html",
    "application/x-dtbook+xml",
}
_HTML_EXTENSIONS = {".xhtml", ".html", ".htm"}

_SKIP_TAGS = {"head", "script", "style", "noscript", "svg", "rt", "rp"}
_BLOCK_TAGS = {
    "p",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "blockquote",
    "section",
    "article",
    "header",
    "footer",
    "aside",
    "main",
    "dt",
    "dd",
    "pre",
    "figcaption",
    "hr",
}
_HEADING_TAGS = {"h1", "h2", "h3"}


class EpubError(ValueError):
    """File không phải .epub hợp lệ - thông báo tiếng Việt, hiển thị thẳng cho người dùng."""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_member(zf: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = zf.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_XML_BYTES:
        raise EpubError("Tài liệu .epub quá lớn để trích xuất.")
    return zf.read(info)


def _resolve_zip_member(
    zf: zipfile.ZipFile,
    lower_map: dict[str, str],
    base_dir: str,
    href: str,
) -> str | None:
    clean_href = href.split("#", 1)[0].strip()
    if not clean_href:
        return None

    candidates = []
    for raw in (urllib.parse.unquote(clean_href), clean_href):
        joined = posixpath.join(base_dir, raw) if base_dir else raw
        norm = posixpath.normpath(joined).lstrip("/")
        if norm and not norm.startswith(".."):
            candidates.append(norm)

    for cand in candidates:
        if cand in zf.namelist():
            return cand
        matched = lower_map.get(cand.lower())
        if matched is not None:
            return matched
    return None


def _check_drm(zf: zipfile.ZipFile, lower_map: dict[str, str]) -> None:
    enc_name = lower_map.get("meta-inf/encryption.xml")
    if not enc_name:
        return
    raw = _read_member(zf, enc_name)
    if not raw:
        return
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return

    for elem in root.iter():
        if _local_name(elem.tag) == "EncryptedData":
            method = None
            for child in elem.iter():
                if _local_name(child.tag) == "EncryptionMethod":
                    method = child.attrib.get("Algorithm")
                    break
            if method not in _FONT_OBFUSCATION_ALGORITHMS:
                raise EpubError(
                    "File .epub có mã hoá bảo vệ (DRM) nên không thể trích xuất nội dung."
                )


def _find_opf_path(zf: zipfile.ZipFile, lower_map: dict[str, str]) -> str:
    container_name = lower_map.get("meta-inf/container.xml")
    if container_name:
        raw = _read_member(zf, container_name)
        if raw:
            try:
                root = ET.fromstring(raw)
                for elem in root.iter():
                    if _local_name(elem.tag) == "rootfile":
                        full_path = elem.attrib.get("full-path", "").strip()
                        if full_path:
                            matched = lower_map.get(full_path.lstrip("/").lower())
                            if matched:
                                return matched
            except ET.ParseError:
                pass

    for name in zf.namelist():
        if name.lower().endswith(".opf"):
            return name

    raise EpubError("File .epub thiếu thông tin cấu trúc (không tìm thấy file .opf).")


def _spine_chapter_paths(zf: zipfile.ZipFile, lower_map: dict[str, str], opf_path: str) -> list[str]:
    raw_opf = _read_member(zf, opf_path)
    if raw_opf is None:
        raise EpubError("File .epub thiếu file cấu trúc OPF.")
    try:
        root = ET.fromstring(raw_opf)
    except ET.ParseError as e:
        raise EpubError(f"Cấu trúc file .epub bị hỏng: {e}") from e

    opf_dir = posixpath.dirname(opf_path)
    manifest: dict[str, tuple[str, str, set[str]]] = {}
    manifest_order: list[str] = []

    for elem in root.iter():
        if _local_name(elem.tag) == "item":
            item_id = elem.attrib.get("id", "")
            href = elem.attrib.get("href", "")
            media_type = elem.attrib.get("media-type", "").lower()
            props = set(elem.attrib.get("properties", "").split())
            if item_id and href:
                manifest[item_id] = (href, media_type, props)
                manifest_order.append(item_id)

    spine_refs: list[tuple[str, bool]] = []
    for elem in root.iter():
        if _local_name(elem.tag) == "itemref":
            idref = elem.attrib.get("idref", "")
            linear = elem.attrib.get("linear", "yes").lower() != "no"
            if idref:
                spine_refs.append((idref, linear))

    if spine_refs:
        has_linear = any(linear for _, linear in spine_refs)
        ordered_ids = [
            idref for idref, linear in spine_refs if (linear or not has_linear)
        ]
    else:
        ordered_ids = manifest_order

    non_nav_ids = [
        item_id
        for item_id in ordered_ids
        if item_id in manifest and "nav" not in manifest[item_id][2]
    ]
    if non_nav_ids:
        ordered_ids = non_nav_ids

    paths: list[str] = []
    seen: set[str] = set()
    for item_id in ordered_ids:
        entry = manifest.get(item_id)
        if not entry:
            continue
        href, media_type, _ = entry
        resolved = _resolve_zip_member(zf, lower_map, opf_dir, href)
        if not resolved or resolved in seen:
            continue
        ext = posixpath.splitext(resolved)[1].lower()
        if media_type in _HTML_MEDIA_TYPES or (not media_type and ext in _HTML_EXTENSIONS) or ext in _HTML_EXTENSIONS:
            paths.append(resolved)
            seen.add(resolved)

    if not paths:
        for name in sorted(zf.namelist()):
            if posixpath.splitext(name)[1].lower() in _HTML_EXTENSIONS:
                paths.append(name)

    return paths


class _ChapterHtmlParser(HTMLParser):
    """Chuyển XHTML/HTML của một chương thành danh sách đoạn văn sạch và tiêu đề."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.heading_title: str = ""
        self.head_title: str = ""

        self._skip_depth = 0
        self._in_title = False
        self._title_buf: list[str] = []
        self._in_heading: str | None = None
        self._heading_buf: list[str] = []

        self._buf: list[str] = []
        self._in_tr = False
        self._in_cell = False
        self._cells: list[str] = []

    def _flush_buf(self) -> None:
        if not self._buf:
            return
        raw = "".join(self._buf)
        self._buf.clear()
        lines = [" ".join(line.split()) for line in raw.split("\n")]
        cleaned = "\n".join(line for line in lines if line)
        if cleaned:
            self.blocks.append(cleaned)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = True
            return
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return

        if t == "br":
            self._buf.append("\n")
            return

        if t == "tr":
            self._flush_buf()
            self._in_tr = True
            self._cells.clear()
            return

        if t in ("td", "th") and self._in_tr:
            self._buf.clear()
            self._in_cell = True
            return

        if t in _BLOCK_TAGS:
            self._flush_buf()
            if t in _HEADING_TAGS and not self.heading_title:
                self._in_heading = t
                self._heading_buf.clear()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
            if not self.head_title:
                self.head_title = " ".join("".join(self._title_buf).split()).strip()
            self._title_buf.clear()
            return
        if t in _SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return

        if t in ("td", "th") and self._in_cell:
            cell_text = " ".join("".join(self._buf).split()).strip()
            self._buf.clear()
            if cell_text:
                self._cells.append(cell_text)
            self._in_cell = False
            return

        if t == "tr" and self._in_tr:
            if self._cells:
                self.blocks.append(", ".join(self._cells))
                self._cells.clear()
            self._in_tr = False
            return

        if t in _BLOCK_TAGS:
            if self._in_heading == t:
                candidate = " ".join("".join(self._heading_buf).split()).strip()
                if candidate and len(candidate) <= 120 and not self.heading_title:
                    self.heading_title = candidate
                self._in_heading = None
                self._heading_buf.clear()
            self._flush_buf()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_buf.append(data)
            return
        if self._skip_depth > 0:
            return
        self._buf.append(data)
        if self._in_heading is not None:
            self._heading_buf.append(data)

    def finish(self) -> tuple[str, str]:
        self._flush_buf()
        text = "\n\n".join(self.blocks)
        title = self.heading_title or self.head_title
        return text, title


def _decode_html(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def extract_epub(data: bytes) -> tuple[str, list[dict[str, str]]]:
    """Trả ``(toàn_bộ_văn_bản, danh_sách_chương)``.

    Mỗi phần tử trong ``danh_sách_chương`` là ``{"title": ..., "text": ...}``.
    File hỏng / DRM / không phải epub -> ``EpubError``.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise EpubError(
            "File không phải định dạng .epub hợp lệ (có thể bị hỏng hoặc được đổi đuôi)."
        ) from e

    with zf:
        lower_map = {name.lower(): name for name in zf.namelist()}
        _check_drm(zf, lower_map)
        opf_path = _find_opf_path(zf, lower_map)
        chapter_paths = _spine_chapter_paths(zf, lower_map, opf_path)

        total_bytes = 0
        chapters: list[dict[str, str]] = []

        for path in chapter_paths:
            raw = _read_member(zf, path)
            if not raw:
                continue
            total_bytes += len(raw)
            if total_bytes > MAX_TOTAL_BYTES:
                raise EpubError("Nội dung file .epub quá lớn để trích xuất.")

            parser = _ChapterHtmlParser()
            parser.feed(_decode_html(raw))
            parser.close()
            text, title = parser.finish()
            if not text.strip():
                continue

            chapter_title = title or f"Chương {len(chapters) + 1}"
            chapters.append({"title": chapter_title, "text": text})

        full_text = "\n\n".join(ch["text"] for ch in chapters)
        return full_text, chapters
