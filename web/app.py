"""The web app. Start it with:  python -m web"""

import importlib
import importlib.util

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from web import layout

# Written in other phases. The app starts fine without them. Each file must
# define `router`, an APIRouter whose paths start with /<name> or /api/<name>.
OPTIONAL_PARTS = ["grants", "internships"]

SECURITY_HEADERS = {
    # Scripts, styles and data may only come from this app. Even if outside text
    # were put on a page as HTML by mistake, a script inside it would not run.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

# The automatic docs pages load scripts from another site, which we do not allow.
app = FastAPI(title="Aggie Atlas", docs_url=None, redoc_url=None)
# Refuse requests addressed to any other name, so another website cannot reach
# this app by pointing its own domain at 127.0.0.1.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


def include_optional_parts() -> None:
    for name in OPTIONAL_PARTS:
        module = f"web.routes.{name}"
        # Only a missing file is fine. A file with a mistake in it still stops
        # the app, so the mistake is seen.
        if importlib.util.find_spec(module) is None:
            continue
        app.include_router(importlib.import_module(module).router)
        layout.available_parts.append(name)


include_optional_parts()
app.mount("/static", StaticFiles(directory=layout.STATIC), name="static")
