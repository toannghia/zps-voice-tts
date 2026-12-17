import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from vieneu_utils.epub_extract import MAX_TOTAL_BYTES, MAX_XML_BYTES, EpubError, extract_epub


def make_epub(
    chapters: list[tuple[str, str, str]] | None = None,
    *,
    opf_dir: str = "OEBPS",
    include_container: bool = True,
    include_opf: bool = True,
    encryption_xml: str | None = None,
    extra_files: dict[str, bytes | str] | None = None,
) -> bytes:
    """Tạo file .epub tối giản trong bộ nhớ.

    ``chapters`` là danh sách ``(item_id, href, xhtml_body_or_full_doc)``.
    """
    buf = io.BytesIO()
    chapters = chapters or []
    prefix = f"{opf_dir}/" if opf_dir else ""

    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        if include_container:
            z.writestr(
                "META-INF/container.xml",
                '<?xml version="1.0"?>'
                '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                "<rootfiles>"
                f'<rootfile full-path="{prefix}content.opf" '
                'media-type="application/oebps-package+xml"/>'
                "</rootfiles></container>",
            )
        if encryption_xml is not None:
            z.writestr("META-INF/encryption.xml", encryption_xml)

        if include_opf:
            manifest_items = []
            spine_items = []
            for item_id, href, content in chapters:
                manifest_items.append(
                    f'<item id="{item_id}" href="{href}" media-type="application/xhtml+xml"/>'
                )
                spine_items.append(f'<itemref idref="{item_id}"/>')
            opf = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                "<metadata/>"
                f"<manifest>{''.join(manifest_items)}</manifest>"
                f"<spine>{''.join(spine_items)}</spine>"
                "</package>"
            )
            z.writestr(f"{prefix}content.opf", opf)

        for _, href, content in chapters:
            import urllib.parse

            clean = urllib.parse.unquote(href.split("#", 1)[0])
            z.writestr(f"{prefix}{clean}", content)

        if extra_files:
            for name, data in extra_files.items():
                z.writestr(name, data)

    return buf.getvalue()


def test_extract_chapters_in_spine_order():
    # Đặt tên file ngược bảng chữ cái để đảm bảo lấy đúng thứ tự spine.
    ch1 = "<html><head><title>C1</title></head><body><h1>Chương 1: Khởi đầu</h1><p>Ngày xửa ngày xưa.</p></body></html>"
    ch2 = "<html><body><h2>Chương 2: Lên đường</h2><p>Đoạn một.</p><p>Đoạn hai.</p></body></html>"
    data = make_epub([("c1", "z_first.xhtml", ch1), ("c2", "a_second.xhtml", ch2)])

    full_text, chapters = extract_epub(data)
    assert len(chapters) == 2
    assert chapters[0]["title"] == "Chương 1: Khởi đầu"
    assert chapters[0]["text"] == "Chương 1: Khởi đầu\n\nNgày xửa ngày xưa."
    assert chapters[1]["title"] == "Chương 2: Lên đường"
    assert chapters[1]["text"] == "Chương 2: Lên đường\n\nĐoạn một.\n\nĐoạn hai."
    assert full_text == f"{chapters[0]['text']}\n\n{chapters[1]['text']}"


def test_html_cleanup_entities_breaks_ruby_and_scripts():
    html = (
        "<html><head><style>body{color:red}</style><title>Truyện</title></head>"
        "<body>"
        "<script>alert(1)</script>"
        "<p>Xin&nbsp;chào &ldquo;thế giới&rdquo;!<br/>Dòng   tiếp theo.</p>"
        "<p>Chữ <ruby>Hán<rt>hàn</rt></ruby> tự.</p>"
        "<table><tr><th>Tên</th><th>Tuổi</th></tr><tr><td>An</td><td>20</td></tr></table>"
        "</body></html>"
    )
    text, chapters = extract_epub(make_epub([("c1", "ch1.xhtml", html)]))
    assert len(chapters) == 1
    assert chapters[0]["title"] == "Truyện"
    assert text == (
        "Xin chào “thế giới”!\nDòng tiếp theo.\n\n"
        "Chữ Hán tự.\n\n"
        "Tên, Tuổi\n\n"
        "An, 20"
    )


def test_url_encoded_href_resolved():
    html = "<html><body><h1>Chương Một</h1><p>Nội dung tiếng Việt.</p></body></html>"
    data = make_epub([("c1", "Ch%C6%B0%C6%A1ng%201.xhtml", html)])
    text, chapters = extract_epub(data)
    assert len(chapters) == 1
    assert "Nội dung tiếng Việt." in text


def test_skips_nav_and_non_linear_when_linear_chapters_exist():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf"/></rootfiles></container>',
        )
        z.writestr(
            "content.opf",
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            "<manifest>"
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="cov" href="cover.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            "</manifest>"
            "<spine>"
            '<itemref idref="cov" linear="no"/>'
            '<itemref idref="nav"/>'
            '<itemref idref="c1"/>'
            "</spine></package>",
        )
        z.writestr("cover.xhtml", "<html><body><p>Bìa sách</p></body></html>")
        z.writestr("nav.xhtml", "<html><body><p>Mục lục</p></body></html>")
        z.writestr("ch1.xhtml", "<html><body><h1>Chương 1</h1><p>Chính văn.</p></body></html>")

    text, chapters = extract_epub(buf.getvalue())
    assert len(chapters) == 1
    assert text == "Chương 1\n\nChính văn."


def test_drm_rejected_but_font_obfuscation_allowed():
    drm_xml = (
        '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
        '<enc:EncryptedData><enc:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></enc:EncryptedData>'
        "</encryption>"
    )
    drm_epub = make_epub([("c1", "c1.xhtml", "<html><body><p>x</p></body></html>")], encryption_xml=drm_xml)
    with pytest.raises(EpubError, match="DRM"):
        extract_epub(drm_epub)

    font_xml = (
        '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
        '<enc:EncryptedData><enc:EncryptionMethod Algorithm="http://www.idpf.org/2008/embedding"/></enc:EncryptedData>'
        "</encryption>"
    )
    font_epub = make_epub([("c1", "c1.xhtml", "<html><body><p>Đọc bình thường.</p></body></html>")], encryption_xml=font_xml)
    text, _ = extract_epub(font_epub)
    assert text == "Đọc bình thường."


def test_invalid_or_missing_opf_raises_epub_error():
    with pytest.raises(EpubError):
        extract_epub(b"not a zip")

    no_opf = make_epub([], include_container=False, include_opf=False)
    with pytest.raises(EpubError, match="opf"):
        extract_epub(no_opf)


def test_oversized_member_and_total_rejected(monkeypatch):
    import vieneu_utils.epub_extract as m

    data = make_epub([("c1", "c1.xhtml", "<html><body><p>Nội dung dài hơn mười byte.</p></body></html>")])

    monkeypatch.setattr(m, "MAX_XML_BYTES", 10)
    with pytest.raises(EpubError, match="quá lớn"):
        extract_epub(data)
    assert MAX_XML_BYTES > 10

    monkeypatch.undo()
    monkeypatch.setattr(m, "MAX_TOTAL_BYTES", 10)
    with pytest.raises(EpubError, match="quá lớn"):
        extract_epub(data)
    assert MAX_TOTAL_BYTES > 10


# ---------------------------------------------------------------- endpoint


@pytest.fixture
def client():
    from apps import web_stream as ws

    with TestClient(ws.app) as c:
        yield c


def upload(client, name, data):
    return client.post("/api/pdf/extract", files={"file": (name, data)})


def test_endpoint_epub(client):
    epub = make_epub([
        ("c1", "c1.xhtml", "<html><body><h1>Chương 1</h1><p>Xin chào.</p></body></html>"),
        ("c2", "c2.xhtml", "<html><body><h1>Chương 2</h1><p>Tạm biệt.</p></body></html>"),
    ])
    res = upload(client, "Truyện hay.EPUB", epub)
    assert res.status_code == 200
    body = res.json()
    assert body["filename"] == "Truyện hay.EPUB"
    assert body["page_count"] == 2
    assert len(body["chapters"]) == 2
    assert body["chapters"][0]["title"] == "Chương 1"
    assert body["chapters"][1]["title"] == "Chương 2"
    assert body["text"] == "Chương 1\n\nXin chào.\n\nChương 2\n\nTạm biệt."


def test_endpoint_bad_or_empty_epub(client):
    assert upload(client, "hong.epub", b"xyz").status_code == 400
    empty_epub = make_epub([("c1", "c1.xhtml", "<html><body><p>   </p></body></html>")])
    empty = upload(client, "trong.epub", empty_epub)
    assert empty.status_code == 400
    assert "không có chữ" in empty.json()["detail"]
