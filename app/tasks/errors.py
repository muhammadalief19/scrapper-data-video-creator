from __future__ import annotations

from dataclasses import dataclass


class ScrapeError(Exception):
    category: str = "ScrapeError"


class NotFound(ScrapeError):
    category = "NotFound"


class AuthRequired(ScrapeError):
    category = "AuthRequired"


class RateLimited(ScrapeError):
    category = "RateLimited"


class SelectorChanged(ScrapeError):
    category = "SelectorChanged"


class TransientNetwork(ScrapeError):
    category = "TransientNetwork"


@dataclass(frozen=True)
class ErrorSummary:
    category: str
    message: str
    retryable: bool


def categorize_exception(exc: BaseException) -> ErrorSummary:
    # First: our explicit error taxonomy.
    if isinstance(exc, ScrapeError):
        return ErrorSummary(category=exc.category, message=str(exc) or exc.category, retryable=exc.category in {
            "RateLimited",
            "TransientNetwork",
        })

    # Playwright & networking heuristics (best-effort).
    name = exc.__class__.__name__
    msg = str(exc) or name
    msg_l = msg.lower()

    if "timeout" in msg_l:
        return ErrorSummary(category="TransientNetwork", message=msg, retryable=True)
    if "net::err_" in msg_l or "connection" in msg_l or "dns" in msg_l:
        return ErrorSummary(category="TransientNetwork", message=msg, retryable=True)
    if "429" in msg_l or "too many requests" in msg_l:
        return ErrorSummary(category="RateLimited", message=msg, retryable=True)
    if "403" in msg_l or "forbidden" in msg_l:
        return ErrorSummary(category="AuthRequired", message=msg, retryable=False)
    if "404" in msg_l or "not found" in msg_l:
        return ErrorSummary(category="NotFound", message=msg, retryable=False)

    return ErrorSummary(category=name, message=msg, retryable=False)

