"""The web server: one file of routes per phase, plus the pages.

Run from the project root:  .venv/bin/uvicorn web.app:app --reload
Then open http://127.0.0.1:8000

There is no sign-in, so run it only on this computer.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from web.routes import grants, internships, ratings, research

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Aggie Atlas")
app.include_router(research.router, prefix="/api/research")
app.include_router(grants.router, prefix="/api/grants")
app.include_router(internships.router, prefix="/api/internships")
app.include_router(ratings.router, prefix="/api/ratings")
# Last, because it answers every address the routes above did not.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True))
