# Adding a part to the web app

The app starts with `python -m web`, on this computer only.

To add grants or internships:

1. Write `web/routes/<name>.py` with `router = APIRouter()`. Use the paths
   `/<name>` for the page and `/api/<name>/...` for data. `web/app.py` finds the
   file by itself and adds the menu link. Do not edit `web/app.py`.
2. Put the page in `web/static/<name>/page.html`. Write only what goes inside
   `<main>`. Return it with `render_page` from `web/layout.py`:

   ```python
   @router.get("/grants", response_class=HTMLResponse)
   def grants_page():
       return render_page("Grants", "grants/page.html", script="grants/grants.js",
                          active="/grants")
   ```

3. Get a database connection with `conn=Depends(get_conn)` from `web/db.py`.
4. In the script, use the helpers in `web/static/shared.js`:
   `import { el, getJSON, outsideLink, sourceLine } from "/static/shared.js"`.

Two rules, because text from outside is not trusted:

- Never use `innerHTML`. `el()` adds text safely.
- Never link to an outside address with a plain `href`. `outsideLink()` allows
  only http and https.

Inline `<script>`, inline `style="..."` and files from other sites are blocked by
the security headers. For extra CSS, put `<link rel="stylesheet"
href="/static/<name>/<name>.css">` at the top of `page.html`.
