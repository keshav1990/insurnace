# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. Customers' uploaded files are saved in `uploads/`.
- `agent/`: LangChain's `create_agent` on OpenRouter. It uses `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in `MODEL_NAME` if set. The entry point `uv run -m agent` works every waiting claim; `uv run -m agent --cap N` creates a run capped at N claims; `uv run -m agent CLM-XXXX` works one named claim. Each claim gets a fresh subagent context. The agent reads the claims manual section by section with `get_manual_section`. Failed claims are reset to waiting and retried once; two failures leave the claim for a handler.
- `dashboard/`: React, Vite and TypeScript, for our team and for customers.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
