import json

import requests

from scrap import agent, notion_store
from scrap.models import Card
from test_main import Fakes, root  # noqa: F401 (root는 fixture)

CARD = {"url": "https://e.com/a?utm_source=x", "title": "제목 <b>", "summary": "한 줄", "key_points": ["첫째", "둘째"],
        "category": "테크", "tags": ["AI"], "slug": "my-card", "source": "예시 매체", "note": "비밀 메모", "text": "원문 전체",
        "links": [{"label": "참고", "url": "https://ok.com/"}, {"label": "나쁨", "url": "javascript:alert(1)"}]}


def send(root, fakes, **change):  # noqa: F811
    return agent.process({"card": {**CARD, **change}}, root, "2026-12-26", deps=fakes)


def test_saves_without_calling_any_model(root, monkeypatch):  # noqa: F811
    def no_network(*a, **k):
        raise AssertionError("외부 호출")
    monkeypatch.setattr(requests, "get", no_network)
    monkeypatch.setattr(requests, "post", no_network)
    f = Fakes()
    assert send(root, f) == "완료"
    entry, = json.loads((root / "scraps.json").read_text(encoding="utf-8"))
    assert entry["id"] == "scrap-20261226-my-card" and entry["sourceUrl"] == "https://e.com/a"
    assert entry["category"] == "테크" and entry["source"] == "예시 매체" and entry["coverWord"] == "AI"
    html = (root / entry["file"]).read_text(encoding="utf-8")
    assert "https://ok.com/" in html and "javascript:" not in html and "제목 &lt;b&gt;" in html
    public = html + json.dumps(entry, ensure_ascii=False)
    assert "비밀 메모" not in public and "원문 전체" not in public
    assert f.notion and f.notes[0][0] == "저장 완료"


def test_same_url_is_saved_once(root):  # noqa: F811
    f = Fakes()
    send(root, f)
    assert send(root, f, title="다른 제목") == "중복"
    assert len(json.loads((root / "scraps.json").read_text(encoding="utf-8"))) == 1


def test_unknown_category_and_slug_fall_back(root):  # noqa: F811
    send(root, Fakes(), category="없는 분류", slug="../x")
    entry, = json.loads((root / "scraps.json").read_text(encoding="utf-8"))
    assert entry["category"] == "etc" and entry["id"] == "scrap-20261226-card"
    assert len(json.loads((root / "categories.json").read_text(encoding="utf-8"))) == 2


def test_broken_card_is_reported_not_saved(root):  # noqa: F811
    for change in ({"title": ""}, {"key_points": []}, {"key_points": "글"}, {"summary": 5}, {"url": "ftp://x"}, {"url": None}):
        f = Fakes()
        assert send(root, f, **change) == "실패", change
        assert f.notes[0][0] == "저장 실패"
    assert agent.process({}, root, "2026-12-26", deps=Fakes()) == "실패"
    assert json.loads((root / "scraps.json").read_text(encoding="utf-8")) == []


def test_long_sections_are_rendered_safely(root):  # noqa: F811
    send(root, Fakes(), sections=[{"title": "소제목 <i>", "body": "첫 문단\n둘째 줄\n\n둘째 문단 <script>"}, {"title": "", "body": "버림"}, "x"])
    entry, = json.loads((root / "scraps.json").read_text(encoding="utf-8"))
    html = (root / entry["file"]).read_text(encoding="utf-8")
    assert "<h2>소제목 &lt;i&gt;</h2>\n<p>첫 문단\n둘째 줄</p>\n<p>둘째 문단 &lt;script&gt;</p></section>" in html
    assert "버림" not in html and "sections" not in entry  # 목록 파일은 커지지 않는다


def test_largest_card_fits_one_notion_request():
    card = Card("id", "제목", "요약", ["a"] * 7, "테크", [], "x", "article", "s", "https://e.com", "2026-12-26",
                images=["a"], links=[{"label": "a", "url": "https://e.com"}] * 10, sections=[{"title": "t", "body": "가" * 5000}] * 12)
    assert len(notion_store._children(card, "원문", [])) <= 100
