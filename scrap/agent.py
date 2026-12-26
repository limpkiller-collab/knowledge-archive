"""다른 AI가 이미 정리해 보낸 카드를 저장·수정·삭제한다.

추출(Apify)과 요약(Gemini)만 건너뛰고 저장은 링크와 같다. 수정과 삭제는 AI가 등록한 카드에만 된다.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from . import delete, html_store, main, notion_store, summarize, urls
from .models import Card, Extracted

REAL = SimpleNamespace(**vars(main.REAL), notion_delete=notion_store.delete)


def _str(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _strs(v) -> list[str]:
    return [s for s in map(_str, v if isinstance(v, list) else []) if s]


def _extract(card: dict, url: str, had_photo: bool = False) -> Extracted:
    images = _strs(card.get("images"))
    ex = Extracted(source_type=urls.classify(url), url=url, author=_str(card.get("source")), text=_str(card.get("text")),
                   thumbnail_url=_str(card.get("image")) or (images or [""])[0], images=images, gallery=True)
    if url.startswith(html_store.NO_SOURCE):
        photo = bool(ex.thumbnail_url) or had_photo
        ex.source_type = "photo" if photo else "memo"
        ex.author = ex.author or ("보낸 사진" if photo else "직접 정리")
    return ex


def _organize(card: dict, categories: list[str]) -> dict:
    tags = _strs(card.get("tags"))[:5]
    links = [{"label": _str(l.get("label")) or _str(l.get("url")), "url": _str(l.get("url"))}
             for l in card.get("links") or [] if isinstance(l, dict)]
    sections = [{"title": _str(s.get("title")), "body": _str(s.get("body"))}
                for s in card.get("sections") or [] if isinstance(s, dict)]
    out = {"title": _str(card.get("title")), "summary": _str(card.get("summary")),
           "key_points": _strs(card.get("key_points")), "tags": tags,
           "cover_word": _str(card.get("cover_word")) or (tags or [_str(card.get("title"))])[0],
           "category": card.get("category") if card.get("category") in categories else "etc",
           "slug": card.get("slug") if summarize.SLUG.match(_str(card.get("slug"))) else "card",
           "sections": [s for s in sections if s["title"] and s["body"]],
           "links": [l for l in links if l["url"].startswith(("https://", "http://"))], "ai": True}
    if not summarize._valid(out):
        raise summarize.SummarizeError("AI가 보낸 카드가 형식에 맞지 않습니다")
    return out


def _create(card: dict, root: Path, today: str, deps) -> str:
    made = {}

    def extract(url):
        made["ex"] = _extract(card, url)
        return made["ex"]

    def cover(card_id, url, folder):
        path = deps.cover(card_id, url, folder)
        if url and not path:
            made["ex"].warnings.append("표지 그림을 받지 못했습니다")
        return path

    steps = SimpleNamespace(extract=extract, summarize=lambda ex, note, chosen, categories: _organize(card, categories),
                            cover=cover, images=deps.images, publish=deps.publish, notion_save=deps.notion_save,
                            notify=deps.notify, wait_live=deps.wait_live)
    return main.process(_str(card.get("url")), _str(card.get("note")), "", root, today, deps=steps)


def _replace(card: dict, entry: dict, root: Path, deps) -> str:
    """카드 주소와 저장한 날짜는 그대로 두고 내용만 바꾼다. 그림을 새로 보내지 않으면 있던 그림을 쓴다."""
    ex = _extract(card, entry["sourceUrl"], had_photo=bool(entry.get("cover")))
    try:
        out = _organize(card, [c["name"] for c in json.loads((root / "categories.json").read_text(encoding="utf-8"))])
    except summarize.SummarizeError as e:
        deps.notify("수정 실패", f"{e}\n{entry['sourceUrl']}")
        return "실패"
    card_id, problems = entry["id"], []
    new = Card(id=card_id, title=out["title"], summary=out["summary"], key_points=out["key_points"], category=out["category"],
               tags=out["tags"], cover_word=out["cover_word"], source_type=ex.source_type,
               source=ex.author or main.SOURCE_NAMES[ex.source_type], source_url=entry["sourceUrl"], date=entry["date"],
               cover=entry.get("cover") or "", images=entry.get("images") or [], ai=True, sections=out["sections"],
               links=[l for l in out["links"] if l["url"] != entry["sourceUrl"]])
    if ex.thumbnail_url:
        cover = deps.cover(card_id, ex.thumbnail_url, root)
        if cover:
            for old in (root / "covers" / card_id).glob("[0-9][0-9].jpg"):  # 직접 추가한 이미지(u-*)는 남긴다
                old.unlink()
            new.cover, new.images = cover, deps.images(card_id, ex.images, root) if len(ex.images) > 1 else []
        else:
            problems.append("새 그림을 받지 못해 있던 그림을 그대로 뒀습니다")
    html_store.save(new, root)
    deps.publish(root, f"scrap: 수정 {new.title}")
    try:
        deps.notion_save(new.source_url, "완료", _str(card.get("note")), card=new, raw_text=ex.text, replace=True)
    except Exception as e:
        print(f"notion update failed: {type(e).__name__}")
        problems.append("노션에는 반영하지 못했습니다")
    deps.notify("부분 수정" if problems else "수정 완료", "\n".join([new.title, *problems]), main.SITE + entry["file"])
    return "부분 완료" if problems else "완료"


def process(payload: dict, root: Path, today: str, deps=REAL) -> str:
    card = payload.get("card")
    card = card if isinstance(card, dict) else {}
    action = payload.get("action") or "create"
    if action == "create":
        return _create(card, root, today, deps)
    word = {"update": "수정", "delete": "삭제"}[action]
    try:
        entry = html_store.find_by_url(urls.normalize(_str(card.get("url"))), root)
    except ValueError:
        entry = None
    if not entry or not entry.get("ai"):
        deps.notify(f"{word} 실패", ("AI가 등록한 카드가 아닙니다" if entry else "그 주소의 카드가 없습니다") + f"\n{_str(card.get('url'))}")
        return "거절" if entry else "없음"
    return _replace(card, entry, root, deps) if action == "update" else delete.process(entry["id"], root, deps)


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    print(process(event.get("client_payload") or {}, Path.cwd(), today=main.today_kst()))
    sys.exit(0)
