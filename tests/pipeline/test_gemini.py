from scrap import gemini


class Resp:
    def __init__(self, status, text="", data=None):
        self.status_code, self.text, self._data = status, text, data

    def json(self):
        return self._data


def test_falls_back_to_next_model_on_overload(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    calls = []

    def post(url, **kw):
        calls.append(url)
        if len(calls) <= 2:
            return Resp(503, "busy")
        return Resp(200, data={"candidates": [{"content": {"parts": [{"text": "답"}]}}]})

    monkeypatch.setattr(gemini.requests, "post", post)
    assert gemini.generate([{"text": "q"}]) == "답"
    # 첫 모델을 한 번 더 시도한 뒤에 다음 모델로 넘어간다.
    assert "gemini-3.8-flash" in calls[0] and "gemini-3.8-flash" in calls[1] and "gemini-3.6-flash" in calls[2]
    assert len(calls) == 3


def test_retries_first_model_once_and_recovers(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    waits, calls = [], []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)

    def post(url, **kw):
        calls.append(url)
        if len(calls) == 1:
            return Resp(503, "busy")
        return Resp(200, data={"candidates": [{"content": {"parts": [{"text": "답"}]}}]})

    monkeypatch.setattr(gemini.requests, "post", post)
    assert gemini.generate([{"text": "q"}]) == "답"
    assert len(calls) == 2 and all("gemini-3.8-flash" in c for c in calls) and waits == [gemini.RETRY_WAIT]


def test_missing_model_and_timeout_skip_the_retry(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    calls = []

    def post(url, **kw):
        calls.append(url)
        if len(calls) == 1:
            return Resp(404, "no model")
        if len(calls) == 2:
            raise gemini.requests.Timeout()
        return Resp(200, data={"candidates": [{"content": {"parts": [{"text": "답"}]}}]})

    monkeypatch.setattr(gemini.requests, "post", post)
    assert gemini.generate([{"text": "q"}]) == "답"
    assert ["3.8-flash" in calls[0], "3.6-flash" in calls[1], "3.5-flash-lite" in calls[2]] == [True, True, True]


def test_configured_model_goes_first(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    assert gemini.models() == ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"]


def test_generate_sends_system_and_schema_and_raises_when_blocked(monkeypatch):
    import pytest

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    sent = []

    def post(url, **kw):
        sent.append(kw["json"])
        return Resp(200, data={"promptFeedback": {"blockReason": "SAFETY"}})

    monkeypatch.setattr(gemini.requests, "post", post)
    with pytest.raises(gemini.Blocked, match="SAFETY"):
        gemini.generate([{"text": "q"}], system="지시", schema={"type": "OBJECT"})
    assert sent[0]["system_instruction"] == {"parts": [{"text": "지시"}]}
    assert sent[0]["generationConfig"] == {"responseMimeType": "application/json", "responseSchema": {"type": "OBJECT"}}
    sent.clear()
    monkeypatch.setattr(gemini.requests, "post", lambda url, **kw: sent.append(kw["json"]) or Resp(
        200, data={"candidates": [{"content": {"parts": [{"text": "답"}]}}]}))
    assert gemini.generate([{"text": "q"}]) == "답" and "generationConfig" not in sent[0]
