"""
Router: quyết định nên xử lý lệnh theo rule-first (không gọi LLM)
hay chuyển qua LLM tool-calling.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional


class RouteType(str, Enum):
    WEB_SEARCH = "web_search"
    YOUTUBE_SEARCH = "youtube_search"
    FIND_FILE = "find_file"
    OPEN_FILE_PATH = "open_file"
    FALLBACK_TO_LLM = "fallback_to_llm"
    DELETE_FILE_NAME = "delete_file_name"

@dataclass
class RouteDecision:
    type: RouteType
    args: Dict[str, Any]
    reason: str = ""
    confidence: float = 0.8


# ---------- Heuristics / rules ----------

WEB_HINTS = {
    "google", "tra cứu", "search", "tìm kiếm",
    "wiki", "wikipedia", "tin tức", "news", "review",
    "hướng dẫn", "tutorial", "cách làm", "là gì", "định nghĩa",
    "giá bao nhiêu", "mua ở đâu", "ở đâu", "near me",
}

MEDIA_HINTS = {
    "nhạc", "bài hát", "song", "mv", "video",
    "youtube", "lyric", "lyrics", "mp3", "spotify", "soundcloud",
}

FILE_HINTS = {
    "file", "tệp", "tập tin", "thư mục", "folder", "tài liệu", "document",
    "trong máy", "trên máy", "desktop", "documents", "downloads",
}

EXT_HINTS = {
    "pdf", "doc", "docx", "xlsx", "ppt", "pptx", "txt", "csv",
    "png", "jpg", "jpeg", "mp4", "mp3", "zip", "rar",
}

YOUTUBE_HINTS = {"ytb", "youtube", "yt"}

OPEN_FILE_VERBS = {"mở", "open"}

DELETE_VERBS = {"xóa", "delete", "remove"}

MEDIA_VERBS = {"mở", "nghe", "bật", "phát", "xem", "play", "open"}

PATH_PATTERNS = [
    r"[A-Za-z]:\\",      # C:\...
    r"\\\\",             # \\server\share
]


def _has_path(text: str) -> bool:
    return any(re.search(p, text) for p in PATH_PATTERNS)


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _strip_leading_action(text: str) -> str:
    """
    Cắt phần động từ đầu câu để lấy query sạch (tìm/mở/nghe/xem...).
    """
    t = _normalize(text)
    prefixes = [
        "tìm kiếm ",
        "tìm trên google ",
        "tìm trên mạng ",
        "tìm google ",
        "google ",
        "search ",
        "tìm ",
        "mở ",
        "nghe ",
        "bật ",
        "phát ",
        "xem ",
        "play ",
        "open ",
    ]
    for p in prefixes:
        if t.startswith(p):
            return t[len(p):].strip()
    return t


def _extract_extensions(text: str) -> Optional[list[str]]:
    t = _normalize(text)
    found = []
    for ext in EXT_HINTS:
        if re.search(rf"(\.{ext}\b)|(\b{ext}\b)", t):
            found.append(ext)
    return found or None


def _extract_browser(text: str) -> str:
    t = _normalize(text)
    if "chrome" in t:
        return "chrome"
    if "edge" in t:
        return "edge"
    if "default" in t:
        return "default"
    return "default"


def _clean_youtube_query(text: str) -> str:
    q = _strip_leading_action(text)
    for k in ["trên ytb", "trên youtube", "ytb", "youtube", "yt"]:
        q = q.replace(k, " ")
    for k in ["bằng chrome", "bằng edge", "bằng default", "mở bằng chrome", "mở bằng edge"]:
        q = q.replace(k, " ")
    return " ".join(q.split()).strip()


def _looks_like_filename(text: str) -> bool:
    t = _normalize(text)
    if any(re.search(rf"(\.{ext}\b)|(\b{ext}\b)", t) for ext in EXT_HINTS):
        return True
    if any(h in t for h in ["file", "tệp", "tập tin"]):
        return True
    return False


def route(user_text: str) -> RouteDecision:
    raw = user_text or ""
    t = _normalize(raw)

    # (1) Nếu user đưa path rõ ràng -> mở file luôn
    if _has_path(raw):
        m = re.search(r"([A-Za-z]:\\[^\n\r]+)", raw)
        path = m.group(1).strip().strip('"') if m else raw.strip().strip('"')
        return RouteDecision(
            type=RouteType.OPEN_FILE_PATH,
            args={"path": path},
            reason="Detected Windows path.",
            confidence=0.95,
        )

    has_search_word = any(w in t for w in ["tìm", "tìm kiếm", "search", "google", "tra cứu"])
    has_media_verb = any(re.search(rf"\b{re.escape(v)}\b", t) for v in MEDIA_VERBS)

    has_media = any(w in t for w in MEDIA_HINTS)
    has_web_hint = any(w in t for w in WEB_HINTS)
    has_file_hint = any(w in t for w in FILE_HINTS)
    exts = _extract_extensions(t)
    has_ext_hint = exts is not None

    # (A) YouTube intent: tìm/mở/nghe/bật ... trên ytb/youtube/yt
    if (has_search_word or has_media_verb or has_media) and any(h in t for h in YOUTUBE_HINTS):
        browser = _extract_browser(raw)
        query = _clean_youtube_query(raw)
        return RouteDecision(
            type=RouteType.YOUTUBE_SEARCH,
            args={"query": query, "browser": browser},
            reason="YouTube intent (search/open/play) + YouTube hints.",
            confidence=0.97,
        )

    # (B) MỞ FILE theo tên (không cần chữ 'tìm')
    has_open_verb = any(re.search(rf"\b{re.escape(v)}\b", t) for v in OPEN_FILE_VERBS)
    if has_open_verb and _looks_like_filename(raw) and not _has_path(raw):
        q = _strip_leading_action(raw)
        # bỏ chữ file/tệp ở đầu nếu có
        q = re.sub(r"^(file|tệp|tập tin)\s+", "", q).strip()
        exts2 = _extract_extensions(q)
        args: Dict[str, Any] = {"query": q}
        if exts2:
            args["extensions"] = exts2
        return RouteDecision(
            type=RouteType.FIND_FILE,
            args=args,
            reason="Open file by name -> find_file then main auto-opens if 1 result",
            confidence=0.95,
        )

    # (C) WEB_SEARCH: "tìm ..." + media/web hints và không có file hints
    if has_search_word and (has_media or has_web_hint) and not has_file_hint and not has_ext_hint:
        query = _strip_leading_action(raw)
        return RouteDecision(
            type=RouteType.WEB_SEARCH,
            args={"query": query},
            reason="Search intent + web/media hints.",
            confidence=0.9,
        )

    # (D) FIND_FILE: có "tìm" + hint file hoặc extension
    if has_search_word and (has_file_hint or has_ext_hint):
        query = _strip_leading_action(raw)
        args2: Dict[str, Any] = {"query": query}
        if exts:
            args2["extensions"] = exts
        return RouteDecision(
            type=RouteType.FIND_FILE,
            args=args2,
            reason="Search intent + file/extension hints.",
            confidence=0.9,
        )

    # (E) "tìm ..." mơ hồ -> ưu tiên web nếu query đủ dài
    if has_search_word and not has_file_hint and not has_ext_hint:
        query = _strip_leading_action(raw)
        if len(query.split()) >= 3:
            return RouteDecision(
                type=RouteType.WEB_SEARCH,
                args={"query": query},
                reason="Ambiguous 'tìm ...' but looks like natural web query.",
                confidence=0.75,
            )
        
        has_delete_verb = any(re.search(rf"\b{re.escape(v)}\b", t) for v in DELETE_VERBS)

        if has_delete_verb and _looks_like_filename(raw) and not _has_path(raw):
            q = _strip_leading_action(raw)
            q = re.sub(r"^(file|tệp|tập tin)\s+", "", q).strip()
            exts2 = _extract_extensions(q)
            args: Dict[str, Any] = {"query": q}
            if exts2:
                args["extensions"] = exts2

            return RouteDecision(
                type=RouteType.DELETE_FILE_NAME,
                args=args,
                reason="Delete file by name -> find_file then confirm delete",
                confidence=0.95,
            )
        
    return RouteDecision(
        type=RouteType.FALLBACK_TO_LLM,
        args={},
        reason="No strong rule matched; fallback to LLM.",
        confidence=0.6,
    )
