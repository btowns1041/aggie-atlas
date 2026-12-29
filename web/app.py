"""The web server: one file of routes per phase, plus the pages.

Run from the project root:  .venv/bin/uvicorn backend.app:app --reload
Then open http://127.0.0.1:8000

There is no sign-in, so run it only on this computer.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.routes import companies, grants, ratings, research

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

SECURITY_HEADERS = {
    # Scripts, styles and data may only come from this app. Even if outside text
    # were put on a page as HTML by mistake, a script inside it would not run.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

# The automatic docs pages load scripts from another site, which we do not allow.
app = FastAPI(title="Aggie Atlas", docs_url=None, redoc_url=None)
# Refuse requests addressed to any other name, so another website cannot reach
# this app by pointing its own domain at 127.0.0.1. "testserver" is the name
# FastAPI's test client uses.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


app.include_router(research.router, prefix="/api/research")
app.include_router(grants.router, prefix="/api/grants")
app.include_router(companies.router, prefix="/api/companies")
app.include_router(ratings.router, prefix="/api/ratings")
# Last, because it answers every address the routes above did not.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True))
