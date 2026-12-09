from __future__ import annotations

import os
import time

import requests

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]
RETRYABLE = (404, 429, 500, 503)  # 과부하·한도 초과·모델 없음이면 다음 모델로 넘어간다
BUSY = (429, 500, 503)  # 잠깐 기다리면 풀리는 오류. 첫 모델은 한 번 더 시도한다
RETRY_WAIT = 8


def models() -> list[str]:
    first = os.environ.get("GEMINI_MODEL") or FALLBACK_MODELS[0]
    return [first] + [m for m in FALLBACK_MODELS if m != first]


class Blocked(Exception):
    """모델이 답을 내놓지 않았다 (안전 필터에 걸렸거나 답이 비었다)."""


def _text(data: dict) -> str:
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        reason = ((data.get("promptFeedback") or {}).get("blockReason")
                  or (candidates[0].get("finishReason") if candidates else "") or "EMPTY")
        raise Blocked(str(reason))
    return text


def generate(parts: list[dict], timeout: int = 150, system: str = "", schema: dict | None = None) -> str:
    """Gemini에 요청해 글 답변을 받는다. 첫 모델이 과부하면 한 번 더 시도하고, 그래도 안 되면 다음 모델로 넘어간다.

    system을 주면 지시문으로 넣고, schema를 주면 그 형식의 JSON으로만 답하게 한다.
    """
    body = {"contents": [{"parts": parts}]}
    if system:
        body["system_instruction"] = {"parts": [{"text": system}]}
    if schema:
        body["generationConfig"] = {"responseMimeType": "application/json", "responseSchema": schema}
    last = None
    queue = models()
    retried = False
    while queue:
        model = queue.pop(0)
        try:
            resp = requests.post(ENDPOINT.format(model=model), json=body, timeout=timeout,
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        except requests.RequestException as e:
            print(f"gemini {model}: {type(e).__name__}")
            last = e
            retried = True
            if queue:
                time.sleep(5)
            continue
        if resp.status_code < 400:
            print(f"gemini {model}: ok")
            return _text(resp.json())
        print(f"gemini {model}: http {resp.status_code} {' '.join(resp.text.split())[:200]}")
        last = requests.HTTPError(f"gemini http {resp.status_code}")
        if resp.status_code not in RETRYABLE:
            break
        if not retried and resp.status_code in BUSY:
            # 품질이 가장 좋은 첫 모델을 바로 포기하지 않는다. 시간 초과는 다시 기다리지 않고 넘어간다.
            retried = True
            queue.insert(0, model)
            time.sleep(RETRY_WAIT)
        elif queue:
            time.sleep(5)
        retried = True
    raise last
