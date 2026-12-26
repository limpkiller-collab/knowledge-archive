from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Extracted:
    source_type: str  # article | instagram_post | instagram_reel | youtube | threads | photo | pdf
    url: str
    title: str = ""
    author: str = ""
    published_at: str = ""
    text: str = ""
    images: list[str] = field(default_factory=list)
    transcript: str = ""
    thumbnail_url: str = ""
    media_url: str = ""
    warnings: list[str] = field(default_factory=list)
    gallery: bool = False  # 이미지를 모두 저장해 카드에서 넘겨 본다
    attachments: list[dict] = field(default_factory=list)  # 직접 보낸 사진·PDF. 요약 모델에 그대로 넘길 첨부 ({mime_type, data})


@dataclass
class Card:
    id: str
    title: str
    summary: str
    key_points: list[str]
    category: str
    tags: list[str]
    cover_word: str
    source_type: str
    source: str
    source_url: str
    date: str
    cover: str = ""
    images: list[str] = field(default_factory=list)  # 게시물에 들어 있던 이미지 전체(스와이프 갤러리)
    ai: bool = False  # 다른 AI가 등록한 카드. 등록 API로는 이 카드만 고치고 지울 수 있다
    links: list[dict] = field(default_factory=list)  # 본문에 적혀 있던 링크 [{label, url}]
    sections: list[dict] = field(default_factory=list)  # 긴 글의 본문 [{title, body}]. AI가 직접 등록한 카드에만 있다


class ExtractError(Exception):
    """내용을 가져오지 못했을 때. 메시지는 알림에 그대로 쓴다."""
