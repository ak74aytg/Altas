# Altas engineering handoff

This file captures Sprints 1.1–1.3 and the HTTP API and React frontend added for the demo. [project.md](project.md) describes the broader roadmap. Use this handoff and the current source when resuming work in a new chat.

## Project goal

Altas is a Python repository intelligence engine with a web workspace, HTTP API, and CLI. Given a Git repository and a revision, it indexes Python functions and lets a developer find implementation details by name or behavior. Explanations pair each finding with source references and surface questions the retrieved evidence leaves unresolved.

## Completed work

### Sprint 1.1 · Repository ingestion

- Git CLI creates a temporary bare clone and resolves `HEAD`, a branch, a tag, or a commit to an exact commit SHA. Discovery reads tracked regular `.py` and `.pyi` blobs from that commit.
- Python AST extracts functions, async functions, classes, and imports. The result includes qualified names, import aliases and scope, and one-based inclusive line ranges. Declaration ranges include decorators and also expose the line where the definition itself begins.
- Parse diagnostics are recorded per file. Other files continue through ingestion.
- The CLI lives in [app/ingestion/__main__.py](app/ingestion/__main__.py). `app.ingestion` re-exports `ingest_repository`, `RepositorySnapshot`, and `IngestionError`. The Git and AST implementations live in [repository.py](app/ingestion/repository.py) and [python_ast.py](app/ingestion/python_ast.py).

### Sprint 1.2 · Indexing and retrieval

- [chunks.py](app/ingestion/chunks.py) uses AST line spans to make one source chunk per function or method, including async and nested functions.
- [search_indexes.py](app/storage/search_indexes.py) stores MiniLM embeddings and source documents in ChromaDB and builds the BM25S keyword index. Keyword tokenization supports full identifiers and the components of snake_case and camelCase names.
- [symbols.py](app/storage/symbols.py) stores the commit, index schema version, chunk IDs, and file and line metadata in SQLite. Exact lookup supports bare names and AST-qualified names such as `Client.retry_with_backoff`.
- [search.py](app/retrieval/search.py) combines lexical and semantic rankings with reciprocal rank fusion. Exact symbol hits come first. `search_functions()` returns ranked references and `search_evidence()` also reads the matching source documents from ChromaDB.
- Each snapshot lives in `.altas/<repository-key>/<commit-sha>/` by default. The builder stages the snapshot and publishes it once all indexes and the catalog are complete. Search requires the full indexed commit SHA. Local paths and equivalent local file URLs share an index identity.

### Sprint 1.3 · Code explanation

- [explain.py](app/intelligence/explain.py) uses the OpenAI Python SDK against Groq’s OpenAI-compatible endpoint. It sends the question and numbered Python excerpts from the indexed commit. The default model is `openai/gpt-oss-20b`. `GROQ_MODEL` can select a model that accepts strict JSON-schema output and low reasoning effort.
- The prompt asks the model to answer from evidence, cite evidence IDs and line ranges, and state what remains unresolved. The default is six retrieved excerpts, with budgets of 4,000 characters per excerpt and 24,000 characters across excerpts. The prompt includes complete source lines within those budgets.
- The engine resolves citations to repository-relative paths and validates that each line range is inside the excerpt actually sent. Findings with missing or invalid citations are omitted. Citation validation checks the source location. Assessing whether the prose follows from those lines still requires reading the evidence.
- `explain_feature()` returns an `Explanation` object. The `explain` subcommand serializes it to JSON with `commit_sha`, `question`, `findings`, and `uncertainty`. Each finding carries `explanation` and `references`. Empty evidence returns uncertainty without a Groq request. Truncated evidence and discarded citations add uncertainty messages.

## Run from the repository root

Use Python 3.11 or later and Git. Install the dependencies into the Python environment used to run the CLI.

```bash
python3 -m pip install -r requirements.txt

REPO=.
python3 -m app.ingestion "$REPO"
python3 -m app.retrieval index "$REPO"

# Copy the full commit_sha from the index output.
SHA='<full commit SHA>'
python3 -m app.retrieval search "$REPO" "parse_python" --commit "$SHA" --exact
python3 -m app.retrieval search "$REPO" "extract Python definitions and imports" --commit "$SHA"
python3 -m app.retrieval explain "$REPO" "Where and how are Python functions and imports extracted?" --commit "$SHA"
```

Set `GROQ_API_KEY` in the process environment before running `explain` on a commit with evidence. The MiniLM model loads from the local cache when available. A fresh setup may require a model download. Use `--ref` on `index` to select a revision and use the same `--index-dir` on subsequent commands if you override `.altas`.

The baseline commit tracks a file named `.env` despite its ignore entry. Keep credential values out of handoffs, prompts, and command examples.

## HTTP API for the demo

[app/api/__main__.py](app/api/__main__.py) starts the aiohttp service on `http://127.0.0.1:8000` by default. [service.py](app/api/service.py) defines the API routes. [jobs.py](app/api/jobs.py) stores job status in `api-jobs.sqlite3` under the index directory. Run one API process per index directory.

Set `GROQ_API_KEY` in the server environment for questions on indexed code. On the VPS, Nginx will terminate HTTPS and forward requests to the API over HTTP.

```bash
python3 -m app.api
```

Call the API from a second shell.

```bash
API=http://127.0.0.1:8000
curl "$API/health"
curl "$API/repositories" \
  -H 'Content-Type: application/json' \
  -d '{"repository_url":"https://github.com/pallets/click"}'

# Copy id from the response, then poll until status is ready.
ID='<repository job id>'
curl "$API/repositories/$ID"
curl "$API/repositories/$ID/questions" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Where and how are command-line options parsed?"}'
```

| Endpoint | Response |
| --- | --- |
| `GET /health` | `200` with `status: ok`. |
| `POST /repositories` | `202` with the job ID and a `Location` header. Accepts the HTTPS root URL of a public GitHub repository. |
| `GET /repositories/{id}` | Job status is `queued`, `indexing`, `ready`, or `failed`. A ready job includes its commit SHA and function count. |
| `POST /repositories/{id}/questions` | The Sprint 1.3 explanation JSON for the ready job’s commit, or `409` while the job is unavailable for questions. |

Invalid request fields return `422`, unknown job IDs return `404`, and capacity limits return `429`. Explanation provider errors return `502`. The API checks anonymous access and shallow-clones the default branch. Completed job IDs retain their original commit across server restarts and later indexing requests. Questions are independent. For a separate browser frontend, pass `--allow-origin` for each exact origin.

## React frontend

Start the Python API from the repository root with `python3 -m app.api`. Use an environment with the Python dependencies and set `GROQ_API_KEY` for questions. In a second shell, run the frontend.

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite. The dev and preview servers forward `/api/*` to `http://127.0.0.1:8000` and strip the `/api` prefix. Set `ALTAS_API_PROXY_TARGET` before starting Vite if the backend uses a different address.

The UI submits a repository, polls its job status, and enables questions once the index is ready. Findings link to exact GitHub file lines at the indexed commit, and uncertainty appears under **Open questions**. The browser keeps the active job in session storage and the visible transcript in memory. Each question is sent independently.

Run `npm run build` from `frontend` to produce `frontend/dist`. A same-origin deployment can serve those assets through Nginx and strip `/api` when forwarding API requests. For a separate API origin, set `VITE_API_BASE_URL` at build time and pass the frontend origin to the Python server with `--allow-origin`.

## What was verified

- Temporary Git fixtures covered file URLs, branch/tag/SHA selection, tracked-file filtering, Python encodings, decorated and nested functions, multiline imports, malformed source, and exact source spans.
- Real ChromaDB and MiniLM verified semantic retrieval, source persistence, and commit isolation across revisions. SQLite exact lookup, rank fusion, empty snapshots, failed-build cleanup, and concurrent publication were also exercised. The original retrieval fixture substituted BM25S. The later API fixture exercised real BM25S from the workspace virtual environment.
- The real OpenAI Python SDK was exercised over a mocked Groq HTTP transport. The fixture checked the endpoint and request body, evidence from two commits, valid and fabricated citations, clipped snippets, empty evidence, and provider errors. Live Groq verification remains open because the workspace could not resolve the API hostname.
- The API fixture exercised submit, poll, and question routes with a local Git fixture and the real indexing and retrieval engine. It checked canonical URLs, CORS, failure statuses, commit isolation, and persisted job status. The GitHub transport and Groq response were simulated.
- The frontend production build passed. A DOM fixture with mocked API responses exercised URL validation, status polling and retry, the question form and retry, commit-linked citations, and active-job restoration. Browser preview verification remains open.
- These were temporary verification scripts. There is currently no committed automated test suite.

## Remaining work and scope

- Run an HTTP smoke test on a listening port with a public GitHub repository and the live Groq API in a network-enabled environment.
- Current retrieval covers Python function bodies and methods. Classes and imports are available as ingestion metadata. The broader roadmap includes class, documentation, and configuration chunks, long-function splitting, cross-reference expansion, and additional languages.
- The frontend displays the current transcript. Multi-turn reasoning and durable conversation history are future work.
