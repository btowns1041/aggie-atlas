"""Checks shared by routes that take input."""

from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from pydantic import AfterValidator


def only_from_this_app(request: Request) -> None:
    """Refuse a change that another website tries to send through the browser.

    A browser adds Origin, the site a request came from, to every POST, and a
    page cannot fake it. It must be this same app, on this computer.

        @router.post("", dependencies=[Depends(only_from_this_app)])
    """
    host = request.headers.get("host", "")
    try:
        name = urlsplit(f"//{host}").hostname
    except ValueError:
        name = None
    if name not in ("localhost", "127.0.0.1") or request.headers.get("origin") != f"http://{host}":
        raise HTTPException(403, "Changes are only accepted from this app's own pages.")
    # Plain HTML forms on other sites cannot send JSON.
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send JSON.")


def _refuse_zero_byte(text: str) -> str:
    if "\x00" in text:
        raise ValueError("contains a character that is not allowed")
    return text


# Postgres cannot store a zero byte. Add this to a text type and FastAPI answers
# 422, "this input is wrong", instead of crashing.
NoZeroByte = AfterValidator(_refuse_zero_byte)
