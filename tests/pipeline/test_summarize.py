import pytest
from scrap import summarize
from scrap.models import Extracted

CATS = ["경제·투자", "테크", "etc"]
GOOD = {"title": "제목", "summary": "한 줄", "key_points": ["a", "b", "c"], "category": "테크",
        "tags": ["x", "y", "z"], "cover_word": "에이전트", "slug": "agent-prompt"}


def ex(**kw):
    return Extracted(source_type="article", url="https://e.com/a", text="본문", **kw)


def test_returns_validated_result():
    assert summarize.run(ex(), "", "", CATS, call_model=lambda p: dict(GOOD)) == {**GOOD, "links": []}


def test_chosen_category_overrides_model():
    out = summarize.run(ex(), "", "경제·투자", CATS, call_model=lambda p: dict(GOOD))
    assert out["category"] == "경제·투자"


def test_unknown_category_becomes_etc():
    out = summarize.run(ex(), "", "", CATS, call_model=lambda p: {**GOOD, "category": "없는것"})
    assert out["category"] == "etc"


def test_retries_once_then_fails():
    calls = []
    def bad(p):
        calls.append(1)
        return {**GOOD, "key_points": []}
    with pytest.raises(summarize.SummarizeError):
        summarize.run(ex(), "", "", CATS, call_model=bad)
    assert len(calls) == 2


def test_bad_slug_is_replaced():
    out = summarize.run(ex(), "", "", CATS, call_model=lambda p: {**GOOD, "slug": "한글 슬러그!"})
    assert out["slug"] == "card"


def test_long_transcript_is_truncated_with_warning():
    e = ex(transcript="가" * 130000)
    seen = {}

    def fake(p):
        seen["p"] = p
        return dict(GOOD)

    summarize.run(e, "", "", CATS, call_model=fake)
    assert len(seen["p"]["text"]) < 125000
    assert any("잘라" in w for w in e.warnings)


def test_links_keep_only_urls_found_in_text():
    text = "첫째 https://github.com/a/b. 둘째 (https://example.com/x?y=1) 다시 https://github.com/a/b"
    suggested = [{"label": "프로젝트 A", "url": "https://github.com/a/b"}, {"label": "지어낸 것", "url": "https://evil.example/z"}]
    assert summarize.pick_links(text, suggested) == [
        {"label": "프로젝트 A", "url": "https://github.com/a/b"},
        {"label": "example.com", "url": "https://example.com/x?y=1"},
    ]
    assert summarize.pick_links("링크 없음", suggested) == []


def test_call_gemini_sends_files_inline_and_parses_json(monkeypatch):
    import json

    seen = {}

    def generate(parts, timeout, system, schema):
        seen.update(parts=parts, system=system, schema=schema)
        return json.dumps(GOOD)

    monkeypatch.setattr(summarize.gemini, "generate", generate)
    payload = {"text": "본문", "images": [], "blocks": [{"mime_type": "application/pdf", "data": "QUJD"}]}
    assert summarize.call_gemini(payload) == GOOD
    assert seen["parts"] == [{"inline_data": {"mime_type": "application/pdf", "data": "QUJD"}}, {"text": "본문"}]
    assert seen["system"] == summarize.SYSTEM and seen["schema"] == summarize.SCHEMA


def test_call_gemini_reports_blocked_broken_and_oversized(monkeypatch):
    payload = {"text": "본문", "images": [], "blocks": []}

    def blocked(*a, **kw):
        raise summarize.gemini.Blocked("SAFETY")

    monkeypatch.setattr(summarize.gemini, "generate", blocked)
    with pytest.raises(summarize.SummarizeError):
        summarize.call_gemini(payload)
    monkeypatch.setattr(summarize.gemini, "generate", lambda *a, **kw: "{깨진 답")
    assert summarize.call_gemini(payload) == {}
    monkeypatch.setattr(summarize, "MAX_INLINE_BYTES", 2)
    with pytest.raises(summarize.SummarizeError):
        summarize.call_gemini({**payload, "blocks": [{"mime_type": "application/pdf", "data": "QUJDREVG"}]})
