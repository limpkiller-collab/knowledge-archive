"""대시홈 피드(update_feed.py)가 scraps.json 에서 그대로 읽는 값. 이름이나 형식이 바뀌면 홈에서 카드가 조용히 사라진다."""
import json
import re
from pathlib import Path

from scrap import html_store
from test_html_store import make_card, setup_repo

ROOT = Path(__file__).resolve().parents[2]


def problems(entry, root):
    bad = [k for k in ("id", "title", "summary") if not isinstance(entry.get(k), str) or not entry[k].strip()]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.get("date") or ""):
        bad.append("date")
    if not re.fullmatch(r"cards/[^/]+\.html", entry.get("file") or "") or not (root / entry["file"]).is_file():
        bad.append("file")
    cover = entry.get("cover")
    if not isinstance(cover, str) or (cover and not (root / cover).is_file()):
        bad.append("cover")
    return bad


def test_saved_and_edited_entry_keeps_dashhome_fields(tmp_path):
    root = setup_repo(tmp_path)
    html_store.save(make_card(), root)
    html_store.update("scrap-20261122-coat", root, "새 제목", "패션", ["코트"])
    entry, = json.loads((root / "scraps.json").read_text(encoding="utf-8"))
    assert problems(entry, root) == []


def test_published_entries_keep_dashhome_fields():
    entries = json.loads((ROOT / "scraps.json").read_text(encoding="utf-8"))
    assert isinstance(entries, list) and entries
    assert {e.get("id"): p for e in entries if (p := problems(e, ROOT))} == {}


def test_problems_reports_missing_fields(tmp_path):
    assert problems({"name": "이름이 바뀐 제목"}, tmp_path) == ["id", "title", "summary", "date", "file", "cover"]
