"""다른 AI가 이미 정리해 보낸 카드를 저장한다. 추출(Apify)과 요약(Gemini)만 건너뛰고 나머지는 링크 저장과 같다."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from . import main, summarize, urls
from .models import Extracted


def _str(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _strs(v) -> list[str]:
    return [s for s in map(_str, v if isinstance(v, list) else []) if s]


def process(payload: dict, root: Path, today: str, deps=main.REAL) -> str:
    card = payload.get("card")
    card = card if isinstance(card, dict) else {}

    def extract(url):
        return Extracted(source_type=urls.classify(url), url=url, author=_str(card.get("source")),
                         text=_str(card.get("text")), thumbnail_url=_str(card.get("image")))

    def organize(ex, note, chosen, categories):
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
               "links": [l for l in links if l["url"].startswith(("https://", "http://"))]}
        if not summarize._valid(out):
            raise summarize.SummarizeError("AI가 보낸 카드가 형식에 맞지 않습니다")
        return out

    steps = SimpleNamespace(extract=extract, summarize=organize, cover=deps.cover, publish=deps.publish,
                            notion_save=deps.notion_save, notify=deps.notify,
                            wait_live=getattr(deps, "wait_live", lambda u: None))
    return main.process(_str(card.get("url")), _str(card.get("note")), "", root, today, deps=steps)


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    print(process(event.get("client_payload") or {}, Path.cwd(), today=main.today_kst()))
    sys.exit(0)
