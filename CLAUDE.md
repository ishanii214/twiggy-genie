# Twiggy Genie

Food ordering over MCP. FastAPI + async SQLAlchemy + Neon Postgres + React/Vite.
Solo contest build. The author must be able to explain every line, so prefer simple code.

## Commands (PowerShell)

These describe the planned layout. Each one works once the commit that adds it lands.

- Setup: `python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements-dev.txt`
- Migrate and seed: `alembic upgrade head; python -m scripts.seed`
- Run: `uvicorn app.main:app --reload`
- Frontend: `npm --prefix frontend run dev`
- Test: `pytest` (needs `TEST_DATABASE_URL`, never the production database)
- Evals: `python -m evals.run --resume`

## Fixed contract: do not rename

- `POST /api/eval/token` returns `{"token": "..."}`. Eval tokens last 24 hours.
- `/mcp` is Streamable HTTP with a per-user bearer token.
- Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`,
  `place_order`, `track_order`, `cancel_order`.

## Invariants

1. Safety rules live in `app/guardrails.py` and the services, never only in a prompt.
2. REST and MCP handlers are thin. Both call the same services.
3. The user comes from the token, never from an argument.
4. Raw restaurant descriptions never reach MCP output or the LLM.
5. No MCP tool accepts a delivery address.
6. No order without a valid, unexpired confirmation. Above ₹2,000, the first `place_order`
   creates no order and returns a `reconfirmation_id`; the second call needs both IDs.
7. Genie stops after each preview and each `needs_reconfirmation`. It continues only on an
   explicit yes in a later turn.
8. Chat may tighten diet and allergens, never relax the profile.
9. `/healthz` never touches the database, and nothing polls it in the background (Neon quota).
10. Genie calls `/mcp` over HTTP. It does not call services directly.
11. Eval checks never import `app/guardrails.py`.

## Data traps

- `spice_level` is 0-5, although `data/README.md` says 1-5.
- Dish names repeat inside a restaurant. Always use `dish_id`.
- `is_open` decides availability. `open_hours` is display only.
- `fish` is derived from dish names; it is not a tag in the dataset.
- Search covers the user's city only. Ordering from another city returns a warning unless
  `ENFORCE_CITY_BOUNDARY=true`.
- The address is a display label. ETA uses the city centroid.
- Never edit the files in `data/`.

## Working rules

- One vertical slice per commit, with tests. Conventional Commits. No backdating.
- Create files and folders only when the current commit needs them.
- Before each commit: run the tests, show `git status`, summarise the change, give three
  walkthrough points, then wait for the author's approval.
- Never commit secrets. Add new settings to `.env.example`.
- Report eval results as measured. Never edit `expect` to make a case pass.
