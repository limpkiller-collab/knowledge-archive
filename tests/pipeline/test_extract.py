import pytest
from scrap import extract
from scrap.models import ExtractError


def test_instagram_post_maps_fields():
    item = {"caption": "캡션", "ownerUsername": "acct", "timestamp": "2026-11-20T01:00:00Z",
            "displayUrl": "https://cdn/1.jpg", "images": ["https://cdn/1.jpg", "https://cdn/2.jpg"]}
    ex = extract._from_instagram("https://www.instagram.com/p/A/", "instagram_post", item, transcribe=None)
    assert (ex.text, ex.author, ex.thumbnail_url) == ("캡션", "acct", "https://cdn/1.jpg")
    assert ex.images == ["https://cdn/1.jpg", "https://cdn/2.jpg"] and ex.published_at == "2026-11-20"


def test_reel_transcription_failure_becomes_warning():
    def boom(url, audio_url=""):
        raise RuntimeError("stt down")
    item = {"caption": "캡션", "videoUrl": "https://cdn/v.mp4", "displayUrl": "https://cdn/t.jpg"}
    ex = extract._from_instagram("https://www.instagram.com/reel/A/", "instagram_reel", item, transcribe=boom)
    assert ex.transcript == "" and any("음성" in w for w in ex.warnings)
    assert ex.images == ["https://cdn/t.jpg"]


def test_youtube_uses_video_notes_and_thumbnail():
    ex = extract._from_youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ", watch=lambda u: "영상 내용 정리")
    assert ex.transcript == "영상 내용 정리" and ex.source_type == "youtube"
    assert ex.thumbnail_url == "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"


def test_youtube_failure_raises():
    def boom(u):
        raise RuntimeError("video too long")
    with pytest.raises(ExtractError):
        extract._from_youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ", watch=boom)


def test_empty_article_raises():
    with pytest.raises(ExtractError):
        extract._from_article("https://e.com/a", html="<html><body></body></html>")


def test_reel_without_video_url_warns():
    item = {"caption": "캡션", "displayUrl": "https://cdn/t.jpg"}
    ex = extract._from_instagram("https://www.instagram.com/reel/A/", "instagram_reel", item, transcribe=None)
    assert any("영상 파일" in w for w in ex.warnings)


def test_partial_instagram_data_is_used_with_warning():
    item = {"caption": "캡션", "error": "restricted_page", "_partial": True}
    ex = extract._from_instagram("https://www.instagram.com/p/A/", "instagram_post", item, transcribe=None)
    assert ex.text == "캡션" and any("일부 정보" in w for w in ex.warnings)


def test_reel_passes_video_and_audio_urls():
    seen = {}

    def fake(video, audio=""):
        seen["args"] = (video, audio)
        return "받아쓴 내용"

    item = {"caption": "캡션", "videoUrl": "https://cdn/v.mp4", "audioUrl": "https://cdn/a.m4a", "displayUrl": "https://cdn/t.jpg"}
    ex = extract._from_instagram("https://www.instagram.com/reel/A/", "instagram_reel", item, transcribe=fake)
    assert seen["args"] == ("https://cdn/v.mp4", "https://cdn/a.m4a") and ex.transcript == "받아쓴 내용" and ex.warnings == []


def test_instagram_images_fall_back_to_child_posts():
    item = {"caption": "c", "displayUrl": "https://cdn/1.jpg",
            "childPosts": [{"displayUrl": "https://cdn/1.jpg"}, {"displayUrl": "https://cdn/2.jpg"}, {}]}
    ex = extract._from_instagram("https://www.instagram.com/p/A/", "instagram_post", item, transcribe=None)
    assert ex.images == ["https://cdn/1.jpg", "https://cdn/2.jpg"]


THREADS_HTML = """<html><head>
<meta property="og:title" content="&#xcea1;&#xd2f4; (&#064;captain_0fficial) on Threads" />
<meta property="og:url" content="https://www.threads.com/&#064;captain_0fficial/post/DgDAaCPj_-4" />
<meta property="og:description" content="첫 줄 &amp; 둘째
https://github.com/a/b" />
<meta property="og:image" content="https://cdn/x.jpg?a=1&amp;b=2" />
</head></html>"""


def test_threads_reads_preview_meta():
    ex = extract._from_threads("https://www.threads.com/share/_r6yYuEnH", THREADS_HTML)
    assert ex.source_type == "threads" and ex.author == "captain_0fficial"
    assert ex.url == "https://www.threads.com/@captain_0fficial/post/DgDAaCPj_-4"
    assert ex.text == "첫 줄 & 둘째\nhttps://github.com/a/b"
    assert ex.thumbnail_url == "https://cdn/x.jpg?a=1&b=2" and ex.images == [ex.thumbnail_url]


def test_threads_without_text_raises():
    with pytest.raises(ExtractError):
        extract._from_threads("https://www.threads.com/share/x", "<html><head></head></html>")


EMBED_HTML = """<div class="x"><span class="BodyTextContainer"><span>첫 줄
</span><a href="https://l.facebook.com/l.php?u=https%3A%2F%2Fgithub.com%2Fa%2Fb&amp;h=AUD" target="_blank">github.com/a…</a><span>
둘째 </span><a href="https://www.threads.com/search?q=tag">#태그</a></span>
<div class="MediaContainer"><div class="MediaScrollImageContainer"><img class="img" src="https://cdn/1.jpg?a=1&amp;b=2" height="300" /></div>
<div class="MediaScrollImageContainer"><video controls="1"><source src="https://cdn/v.mp4" /></video></div>
<div class="MediaScrollImageContainer"><img class="img" src="https://cdn/2.jpg" /></div></div>
<div class="PostDateContainer"><img src="https://cdn/after.jpg" /></div></div>"""


def test_threads_embed_gives_full_text_links_and_all_media():
    calls = []
    ex = extract._from_threads("https://www.threads.com/share/x", THREADS_HTML, EMBED_HTML,
                               transcribe=lambda v, a: calls.append(v) or "받아쓴 말")
    assert ex.text == "첫 줄\nhttps://github.com/a/b\n둘째 #태그"
    assert ex.images == ["https://cdn/1.jpg?a=1&b=2", "https://cdn/2.jpg"] and ex.thumbnail_url == ex.images[0]
    assert ex.media_url == "https://cdn/v.mp4" and calls == ["https://cdn/v.mp4"] and ex.transcript == "받아쓴 말"


def test_threads_video_transcription_failure_becomes_warning():
    def boom(v, a):
        raise ValueError("too large")
    ex = extract._from_threads("https://www.threads.com/share/x", THREADS_HTML, EMBED_HTML, transcribe=boom)
    assert ex.transcript == "" and len(ex.warnings) == 1


def test_restricted_page_uses_preview_description(monkeypatch):
    # 연령 제한 게시물에 Apify가 실제로 주는 모양: caption·displayUrl 없이 description·image·user만 온다.
    item = {"url": "https://www.instagram.com/p/A/", "error": "restricted_page",
            "errorDescription": "Restricted access, only partial data available.",
            "user": {"username": "someone"}, "image": "https://cdn/t.jpg",
            "description": '25 likes, 30 comments - someone on December 15, 2026: "첫 줄\n\n#태그". '}

    class Resp:
        status_code = 200

        def json(self):
            return [dict(item)]

    monkeypatch.setenv("APIFY_TOKEN", "x")
    monkeypatch.setattr(extract.requests, "post", lambda *a, **k: Resp())
    got = extract._apify(extract.IG_ACTOR, {})
    assert got["_partial"] and got["caption"] == "첫 줄\n\n#태그"
    ex = extract._from_instagram("https://www.instagram.com/p/A/", "instagram_post", got, transcribe=None)
    assert ex.text == "첫 줄\n\n#태그" and ex.author == "someone" and ex.thumbnail_url == "https://cdn/t.jpg"
    assert any("일부 정보" in w for w in ex.warnings)


def test_restricted_page_without_content_still_fails(monkeypatch):
    class Resp:
        status_code = 200

        def json(self):
            return [{"url": "https://www.instagram.com/reel/A/", "error": "restricted_page"}]

    monkeypatch.setenv("APIFY_TOKEN", "x")
    monkeypatch.setattr(extract.requests, "post", lambda *a, **k: Resp())
    with pytest.raises(extract.ExtractError):
        extract._apify(extract.IG_ACTOR, {})


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, str(body)

    def json(self):
        return self._body


def test_apify_timeout_is_retried_once(monkeypatch):
    from scrap import extract
    calls = []
    answers = [_Resp(408, {"error": {"type": "run-timeout-exceeded"}}), _Resp(200, [{"caption": "ok"}])]
    monkeypatch.setenv("APIFY_TOKEN", "t")
    monkeypatch.setattr(extract.requests, "post", lambda *a, **k: calls.append(1) or answers.pop(0))
    assert extract._apify("actor", {})["caption"] == "ok"
    assert len(calls) == 2


def test_apify_timeout_twice_raises(monkeypatch):
    import pytest
    from scrap import extract
    from scrap.models import ExtractError
    monkeypatch.setenv("APIFY_TOKEN", "t")
    monkeypatch.setattr(extract.requests, "post", lambda *a, **k: _Resp(408, {"error": {}}))
    with pytest.raises(ExtractError, match="시간 초과"):
        extract._apify("actor", {})
