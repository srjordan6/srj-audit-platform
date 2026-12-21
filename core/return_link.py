"""Back to The World of AI" link for visitors sent from theworldofai.org.

A page on theworldofai.org links here with ?return=<its own URL>. The
browser's Referer only carries that site's origin (its referrer policy is
strict-origin-when-cross-origin), so ?return= is what gives the exact page;
the Referer is the fallback, which returns to the site's home page.

Only https URLs on theworldofai.org are accepted, so the link cannot be
turned into an open redirect. The URL is kept in the session, so the link
survives the form POST and the result page.
"""

from __future__ import annotations

from urllib.parse import urlsplit

RETURN_HOSTS = ("theworldofai.org", "www.theworldofai.org")
SESSION_KEY = "return_url"


def _allowed(url: str) -> str:
    url = (url or "").strip()[:500]
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme == "https" and (parts.hostname or "").lower() in RETURN_HOSTS:
        return url
    return ""


def return_link(request):
    url = _allowed(request.GET.get("return", "")) or _allowed(request.META.get("HTTP_REFERER", ""))
    session = getattr(request, "session", None)
    if session is not None:
        if url:
            if session.get(SESSION_KEY) != url:
                session[SESSION_KEY] = url
        else:
            url = _allowed(session.get(SESSION_KEY, ""))
    return {"return_url": url}
