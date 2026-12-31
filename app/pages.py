"""Which pages in a browser may read our answers. Entry 49 of the log.

A browser shows a page only answers of the page's own address. Our page is at GitHub and the service
at Render. So the service has to say that this page may read its answers. This is called CORS.

It protects no data by itself: a program that is no browser does not ask for it. What protects a
booking is the token. The browser never sends it by itself, because it is no cookie.
"""

import os
import re

from starlette.middleware.cors import CORSMiddleware


def pages_from(setting: str) -> list[str]:
    """The setting has addresses without a path, with commas between them."""
    pages = [page.strip() for page in setting.split(",") if page.strip()]
    for page in pages:
        # A browser sends exactly this form. "*" or a "/" at the end would be a mistake.
        if not re.fullmatch(r"https?://[a-z0-9.-]+(:\d+)?", page):
            raise SystemExit("PAGES needs addresses like https://name.github.io, without a path.")
    return pages


def readable_by_our_page(app) -> CORSMiddleware:
    """It has to stand around the whole app. FastAPI makes the answer 500 further outside than
    everything that is added with add_middleware, and the page could not read that one."""
    return CORSMiddleware(
        app,
        allow_origins=pages_from(os.environ.get("PAGES") or ""),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["Retry-After", "X-Request-ID"],
        allow_credentials=False,  # no cookies
    )
