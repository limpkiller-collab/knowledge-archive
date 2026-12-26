import json

import requests

from scrap import agent, notion_store
from scrap.models import Card
from test_main import Fakes as LinkFakes, root  # noqa: F401 (root는 fixture)

CARD = {"url": "https://e.com/a?utm_source=x", "title": "제목 <b>", "summary": "한 줄", "key_points": ["첫째", "둘째"],
        "category": "테크", "tags": ["AI"], "slug": "my-card", "source": "예시 매체", "note": "비밀 메모", "text": "원문 전체",
        "links": [{"label": "참고", "url": "https://ok.com/"}, {"label": "나쁨", "url": "javascript:alert(1)"}]}


class Fakes(LinkFakes):
    """그림 주소에 bad가 들어 있으면 못 받은 것으로 친다."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.saved, self.deleted = [], []

    def cover(self, card_id, url, root):
        if not url or "bad" in url:
            return ""
        (root / "covers").mkdir(exist_ok=True)
        (root / f"covers/{card_id}.jpg").write_text(url, encoding="utf-8")
        return f"covers/{card_id}.jpg"

    def images(self, card_id, urls, root):
        (root / "covers" / card_id).mkdir(parents=True, exist_ok=True)
        out = [f"covers/{card_id}/{i:02d}.jpg" for i in range(1, len(urls) + 1)]
        for p in out:
            (root / p).write_text("x", encoding="utf-8")
        return out

    def notion_save(self, url, status, note, replace=False, **kw):
        super().notion_save(url, status, note, **kw)
        self.saved.append((note, replace))

    def notion_delete(self, url):
        self.deleted.append(url)

    def wait_live(self, url):
        pass


def entries(root):  # noqa: F811
    return json.loads((root / "scraps.json").read_text(encoding="utf-8"))


def act(root, fakes, action, **change):  # noqa: F811
    return agent.process({"action": action, "card": {**CARD, **change}}, root, "2026-12-30", deps=fakes)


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


def test_update_keeps_address_date_place_and_series(root):  # noqa: F811
    send(root, Fakes(), images=["https://i.com/1.jpg", "https://i.com/2.jpg"])
    send(root, Fakes(), url="https://e.com/b", slug="later")
    rows = entries(root)
    rows[1]["series"] = "묶음"
    (root / "scraps.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    f = Fakes()
    assert act(root, f, "update", title="새 제목", summary="새 요약", slug="other", note="") == "완료"
    row = entries(root)[1]
    assert (row["id"], row["date"], row["title"], row["series"], row["ai"]) == ("scrap-20261226-my-card", "2026-12-26", "새 제목", "묶음", True)
    assert len(entries(root)) == 2 and len(row["images"]) == 2 and row["cover"]  # 그림은 그대로
    assert "새 요약" in (root / row["file"]).read_text(encoding="utf-8")
    assert f.saved == [("", True)] and f.notes[0][0] == "수정 완료"
    f = Fakes()
    assert act(root, f, "update", images=["https://i.com/bad.jpg"]) == "부분 완료" and entries(root)[1]["cover"]
    assert act(root, Fakes(), "update", image="https://i.com/3.jpg") == "완료"
    assert "images" not in entries(root)[1] and not list((root / "covers/scrap-20261226-my-card").glob("*.jpg"))
    assert act(root, Fakes(), "update", title="") == "실패" and entries(root)[1]["title"] == "제목 &lt;b&gt;"


def test_only_ai_cards_can_be_changed(root):  # noqa: F811
    from scrap import main
    main.process("https://e.com/a", "", "", root, "2026-12-26", deps=LinkFakes())  # 단축어로 담은 카드
    before = entries(root)
    for action in ("update", "delete"):
        f = Fakes()
        assert act(root, f, action) == "거절" and not f.published
        assert act(root, Fakes(), action, url="https://none.com/") == "없음"
        assert act(root, Fakes(), action, url="") == "없음"
    assert entries(root) == before


def test_delete_removes_card_images_and_notion_page(root):  # noqa: F811
    send(root, Fakes(), images=["https://i.com/1.jpg", "https://i.com/2.jpg"])
    f = Fakes()
    assert agent.process({"action": "delete", "card": {"url": CARD["url"]}}, root, "2026-12-30", deps=f) == "완료"
    assert entries(root) == [] and f.deleted == ["https://e.com/a"]
    assert not list(root.glob("cards/*")) and not list(root.glob("covers/**/*.jpg"))


def test_card_without_source_link(root):  # noqa: F811
    url = agent.html_store.NO_SOURCE + "abc123"
    assert send(root, Fakes(), url=url, source="", images=["https://i.com/1.jpg"]) == "완료"
    row, = entries(root)
    html = (root / row["file"]).read_text(encoding="utf-8")
    assert row["sourceUrl"] == url and row["sourceType"] == "photo" and "출처: 보낸 사진" in html and "원문 보기" not in html
    assert act(root, Fakes(), "update", url=url, source="") == "완료"  # 그림을 다시 보내지 않아도 사진 카드로 남는다
    assert (entries(root)[0]["sourceType"], entries(root)[0]["source"]) == ("photo", "보낸 사진")
    assert send(root, Fakes(), url=url + "4", source="") == "완료" and entries(root)[0]["sourceType"] == "memo"


def test_missing_image_is_reported_and_can_be_sent_again(root):  # noqa: F811
    f = Fakes()
    assert send(root, f, image="https://i.com/bad.jpg") == "부분 완료" and "표지 그림" in f.notes[0][1]
    assert send(root, Fakes(), image="https://i.com/1.jpg") == "완료" and len(entries(root)) == 1


def test_notion_update_replaces_body_and_keeps_note(monkeypatch):
    calls = []

    class Client:
        def __init__(self, auth):
            self.databases = self.data_sources = self.pages = self.blocks = self
            self.children = type("C", (), {"list": lambda s, **k: {"results": [{"id": "b1"}, {"id": "b2"}], "has_more": False, "next_cursor": None},
                                           "append": lambda s, **k: calls.append(("append", len(k["children"])))})()
        retrieve = lambda s, **k: {"data_sources": [{"id": "d"}]}
        query = lambda s, **k: {"results": [{"id": "p"}]}
        update = lambda s, **k: calls.append(("update", "메모" in k["properties"])) or {"id": "p", "url": "u"}
        delete = lambda s, **k: calls.append(("delete", k["block_id"]))

    monkeypatch.setattr(notion_store, "Client", Client)
    monkeypatch.setenv("NOTION_TOKEN", "x")
    monkeypatch.setenv("NOTION_DATABASE_ID", "x")
    card = Card("id", "제목", "요약", ["a"], "테크", [], "x", "article", "s", "https://e.com", "2026-12-26")
    notion_store.save("https://e.com", "완료", "", card=card, replace=True)
    assert calls == [("delete", "b1"), ("delete", "b2"), ("update", False), ("append", 1)]
    calls.clear()
    notion_store.save("https://e.com", "완료", "", card=card)
    assert calls == [("update", True), ("append", 1)]
