from __future__ import annotations

from contextvars import ContextVar, Token

_lang: ContextVar[str] = ContextVar("lang", default="ko")


def set_lang(value: str) -> Token[str]:
    norm = "en" if str(value).lower().startswith("en") else "ko"
    return _lang.set(norm)


def reset_lang(token: Token[str]) -> None:
    _lang.reset(token)


def get_lang() -> str:
    return _lang.get()


def parse_lang(header_x_lang: str | None, accept_language: str | None) -> str:
    if header_x_lang:
        xl = header_x_lang.strip().lower()
        if xl.startswith("en"):
            return "en"
        if xl.startswith("ko"):
            return "ko"
    if accept_language:
        al = accept_language.strip().lower()
        if al.startswith("en"):
            return "en"
    return "ko"


def tr(ko: str, en: str) -> str:
    return en if get_lang() == "en" else ko
