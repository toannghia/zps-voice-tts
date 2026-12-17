import pytest
from fastapi.testclient import TestClient

from tests.test_epub_extract import make_epub
from vieneu_utils.page_cleanup import strip_page_headers


def test_strips_repeated_headers_and_page_numbers():
    pages = [
        "Tên Truyện Hay - Trang 1\nĐoạn văn một.\n- 1 -",
        "Tên Truyện Hay - Trang 2\nĐoạn văn hai.\n- 2 -",
        "Tên Truyện Hay - Trang 3\nĐoạn văn ba.\n- 3 -",
        "Tên Truyện Hay - Trang 4\nĐoạn văn bốn.\n- 4 -",
    ]
    cleaned, removed = strip_page_headers(pages, allow_digit_norm=True)
    assert removed == 8
    assert cleaned == [
        "Đoạn văn một.",
        "Đoạn văn hai.",
        "Đoạn văn ba.",
        "Đoạn văn bốn.",
    ]


def test_strips_alternating_even_odd_headers():
    pages = [
        "Tác Giả A\nHôm nay trời nắng đẹp.",
        "Tên Sách B\nGió thổi nhẹ qua hàng cây.",
        "Tác Giả A\nDòng sông lững lờ trôi.",
        "Tên Sách B\nTiếng chim hót vang khu rừng.",
        "Tác Giả A\nÁnh chiều tà buông xuống.",
        "Tên Sách B\nMàn đêm dần bao phủ.",
    ]
    cleaned, removed = strip_page_headers(pages, allow_digit_norm=True)
    assert removed == 6
    assert cleaned == [
        "Hôm nay trời nắng đẹp.",
        "Gió thổi nhẹ qua hàng cây.",
        "Dòng sông lững lờ trôi.",
        "Tiếng chim hót vang khu rừng.",
        "Ánh chiều tà buông xuống.",
        "Màn đêm dần bao phủ.",
    ]


def test_preserves_chapter_headings_and_paragraph_breaks():
    pages = [
        "Chương 1\n\nNội dung một.\n\nĐoạn tiếp.\n\ntruyenfull.vn",
        "Chương 2\n\nNội dung hai.\n\nĐoạn tiếp.\n\ntruyenfull.vn",
        "Chương 3\n\nNội dung ba.\n\nĐoạn tiếp.\n\ntruyenfull.vn",
    ]
    cleaned, removed = strip_page_headers(pages, allow_digit_norm=True)
    assert removed == 3
    assert cleaned[0] == "Chương 1\n\nNội dung một.\n\nĐoạn tiếp."
    assert cleaned[1] == "Chương 2\n\nNội dung hai.\n\nĐoạn tiếp."
    assert cleaned[2] == "Chương 3\n\nNội dung ba.\n\nĐoạn tiếp."


def test_endpoint_epub_strip_headers_toggle():
    from apps import web_stream as ws

    epub = make_epub([
        ("c1", "c1.xhtml", "<html><body><p>Nguồn: sachhay.vn</p><h1>Chương 1</h1><p>Một.</p></body></html>"),
        ("c2", "c2.xhtml", "<html><body><p>Nguồn: sachhay.vn</p><h1>Chương 2</h1><p>Hai.</p></body></html>"),
        ("c3", "c3.xhtml", "<html><body><p>Nguồn: sachhay.vn</p><h1>Chương 3</h1><p>Ba.</p></body></html>"),
    ])

    with TestClient(ws.app) as client:
        res_skip = client.post(
            "/api/pdf/extract",
            files={"file": ("truyen.epub", epub)},
            data={"strip_headers": "true"},
        )
        assert res_skip.status_code == 200
        body_skip = res_skip.json()
        assert body_skip["removed_headers"] == 3
        assert "sachhay.vn" not in body_skip["text"]

        res_keep = client.post(
            "/api/pdf/extract",
            files={"file": ("truyen.epub", epub)},
            data={"strip_headers": "false"},
        )
        assert res_keep.status_code == 200
        body_keep = res_keep.json()
        assert body_keep["removed_headers"] == 0
        assert "sachhay.vn" in body_keep["text"]
