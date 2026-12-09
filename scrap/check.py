"""요약 모델이 제대로 정리하는지 손으로 확인한다. 카드를 저장하지 않고 결과만 출력한다.

CHECK_URL: 기사 주소, CHECK_IMAGE: 리포 안의 이미지 경로, CHECK_PDF=1: 시험용 PDF 한 장. 준 것만 확인한다.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

from . import extract, files, summarize


def _show(name: str, ex) -> None:
    categories = [c["name"] for c in json.loads(Path("categories.json").read_text(encoding="utf-8"))]
    try:
        out = summarize.run(ex, "", "", categories)
        print(f"== {name}\n{json.dumps(out, ensure_ascii=False, indent=1)}")
    except Exception as e:  # 확인용이라 어떤 실패든 보여 주고 다음으로 넘어간다
        print(f"== {name}\n실패: {type(e).__name__}: {e}")


def _sample_pdf() -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (900, 500), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(["Quarterly notes", "1. Revenue grew 12 percent year over year.",
                              "2. Churn fell from 4.1 to 3.2 percent.", "3. Hiring freeze ends in March.",
                              "Details: https://example.com/q3-report"]):
        d.text((40, 40 + i * 60), line, fill="black")
    buf = io.BytesIO()
    img.save(buf, "PDF")
    return buf.getvalue()


if __name__ == "__main__":
    if os.environ.get("CHECK_URL"):
        _show("링크", extract.run(os.environ["CHECK_URL"]))
    if os.environ.get("CHECK_IMAGE"):
        _show("사진", files.prepare([Path(os.environ["CHECK_IMAGE"]).read_bytes()])[0])
    if os.environ.get("CHECK_PDF"):
        _show("PDF", files.prepare([_sample_pdf()])[0])
