"""The web server: one file of routes per phase, plus the pages.

Run from the project root:  .venv/bin/uvicorn web.app:app --reload
Then open http://127.0.0.1:8000

There is no sign-in, so run it only on this computer.
"""

from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from web.guards import only_from_this_app
from web.routes import grants, internships, ratings, research, review

STATIC_DIR = Path(__file__).resolve().parent / "static"

SECURITY_HEADERS = {
    # Scripts, styles and data may only come from this app. Even if outside text
    # were put on a page as HTML by mistake, a script inside it would not run.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    # Tells other sites nothing. "no-referrer" would also hide where our own forms
    # come from, and web/guards.py checks that.
    "Referrer-Policy": "same-origin",
}

# The automatic docs pages load scripts from another site, which we do not allow.
# The guard here covers every route, so no route can forget it.
app = FastAPI(
    title="Aggie Atlas",
    docs_url=None,
    redoc_url=None,
    dependencies=[Depends(only_from_this_app)],
)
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
app.include_router(internships.router, prefix="/api/internships")
app.include_router(ratings.router, prefix="/api/ratings")
app.include_router(review.router, prefix="/api/review")
# Last, because it answers every address the routes above did not.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True))
