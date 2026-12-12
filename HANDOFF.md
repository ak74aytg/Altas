# Altas engineering handoff

This file captures implementation and verification through Sprint 1.3. The code baseline is Git commit `abff512`. [project.md](project.md) describes the broader roadmap. Use this handoff and the current source when resuming work in a new chat.

## Project goal

Altas is a local Python CLI for repository intelligence. Given a Git repository and a revision, it indexes source-code chunks across languages supported by Chonkie and lets a developer find implementation details by name or behavior. Explanations pair each finding with source references and surface questions the retrieved evidence leaves unresolved.

## Completed work

### Sprint 1.1 · Repository ingestion

- Git CLI creates a temporary full clone and checks out the selected `HEAD`, branch, tag, or commit at an exact commit SHA. `GenericLoader` reads tracked regular source files with extensions recognized by Tree-sitter Language Pack.
- Python AST extracts functions, async functions, classes, and imports. The result includes qualified names, import aliases and scope, and one-based inclusive line ranges. Declaration ranges include decorators and also expose the line where the definition itself begins.
- Parse diagnostics are recorded per file. Other files continue through ingestion.
- The CLI lives in [app/ingestion/__main__.py](app/ingestion/__main__.py). `app.ingestion` re-exports `ingest_repository`, `RepositorySnapshot`, and `IngestionError`. The Git and AST implementations live in [repository.py](app/ingestion/repository.py) and [python_ast.py](app/ingestion/python_ast.py).

### Sprint 1.2 · Indexing and retrieval

- [chunks.py](app/ingestion/chunks.py) uses Chonkie's Tree-sitter `CodeChunker` to create bounded code chunks across supported languages.
- [search_indexes.py](app/storage/search_indexes.py) stores MiniLM embeddings and source documents in ChromaDB and builds the BM25S keyword index. Keyword tokenization supports full identifiers and the components of snake_case and camelCase names.
- [symbols.py](app/storage/symbols.py) stores the commit, index schema version, chunk IDs, language, and file and line metadata in SQLite.
- [search.py](app/retrieval/search.py) combines lexical and semantic rankings with reciprocal rank fusion. `search_functions()` returns ranked code references and `search_evidence()` also reads the matching source documents from ChromaDB.
- Each snapshot lives in `.altas/code-chunks-v2/<repository-key>/<commit-sha>/` by default. The builder stages the snapshot and publishes it once all indexes and the catalog are complete. Search requires the full indexed commit SHA. Local paths and equivalent local file URLs share an index identity.

### Sprint 1.3 · Code explanation

- [explain.py](app/intelligence/explain.py) uses the OpenAI Python SDK against Groq’s OpenAI-compatible endpoint. It sends the question and numbered source-code excerpts from the indexed commit. The default model is `openai/gpt-oss-20b`. `GROQ_MODEL` can select a model that accepts strict JSON-schema output and low reasoning effort.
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
python3 -m app.retrieval search "$REPO" "parse_python" --commit "$SHA"
python3 -m app.retrieval search "$REPO" "extract Python definitions and imports" --commit "$SHA"
python3 -m app.retrieval explain "$REPO" "Where and how are Python functions and imports extracted?" --commit "$SHA"
```

Set `GROQ_API_KEY` in the process environment before running `explain` on a commit with evidence. The MiniLM model loads from the local cache when available. A fresh setup may require a model download. Use `--ref` on `index` to select a revision and use the same `--index-dir` on subsequent commands if you override `.altas`.

The baseline commit tracks a file named `.env` despite its ignore entry. Keep credential values out of handoffs, prompts, and command examples.

## HTTP API (frontend-phase-2 branch)

[app/api/__main__.py](app/api/__main__.py) starts the aiohttp service on `http://127.0.0.1:8000`. [service.py](app/api/service.py) defines the routes and [jobs.py](app/api/jobs.py) tracks indexing jobs in `api-jobs-v2.sqlite3` under the index directory. Run one API process per index directory and set `GROQ_API_KEY` in its environment for questions.

```bash
python3 -m app.api            # --port, --index-dir, --allow-origin (repeatable)
```

| Endpoint | Response |
| --- | --- |
| `GET /health` | `200` with `status: ok`. |
| `POST /repositories` | `202` with the job and a `Location` header. Body: `{"repository_url": "https://github.com/owner/repo"}`. Shallow-clones the default branch after GitHub confirms anonymous access. |
| `GET /repositories/{id}` | Status `queued`, `indexing`, `ready`, or `failed`. A ready job includes `commit_sha`, `chunk_count`, and `languages` (chunk count per language, largest first). |
| `POST /repositories/{id}/search` | Body `{"query": "..."}`. Returns `search_functions()` output (up to 20 ranked chunk references with `path`, `language`, line range, and fused score). |
| `POST /repositories/{id}/questions` | Body `{"question": "..."}`. Returns the `explain_feature()` JSON for the job's commit. |

Invalid fields return `422`, unknown jobs `404`, jobs that are not ready `409`, capacity limits `429`, Groq errors `502`, and missing snapshots `503`.

## React frontend (frontend-phase-2 branch)

```bash
cd frontend && npm install && npm run dev
```

Vite forwards `/api/*` to `http://127.0.0.1:8000` (override with `ALTAS_API_PROXY_TARGET`) and strips the `/api` prefix. The UI submits a public GitHub repository, polls status, and shows the chunk count, commit, and language breakdown. The chat panel has two modes: **Ask** sends questions to the explanation endpoint, and **Search** shows ranked code chunks. Every reference links to exact GitHub lines at the indexed commit. `npm run build` produces `frontend/dist`. For a separate API origin, set `VITE_API_BASE_URL` at build time and pass the frontend origin to the API with `--allow-origin`.

## What was verified

- Temporary Git fixtures covered file URLs, branch/tag/SHA selection, tracked-file filtering, Python encodings, decorated and nested functions, multiline imports, malformed source, and exact source spans.
- Real ChromaDB and MiniLM verified semantic retrieval, source persistence, and commit isolation across revisions. SQLite exact lookup, rank fusion, empty snapshots, failed-build cleanup, and concurrent publication were also exercised. BM25S was substituted in these tests because the package was unavailable in the local wheel cache and PyPI DNS resolution failed.
- The real OpenAI Python SDK was exercised over a mocked Groq HTTP transport. The fixture checked the endpoint and request body, evidence from two commits, valid and fabricated citations, clipped snippets, empty evidence, and provider errors. Live Groq verification remains open because the workspace could not resolve the API hostname.
- These were temporary verification scripts. There is currently no committed automated test suite.

## Remaining work and scope

- Run an end-to-end smoke test with the real BM25S package and Groq API in a network-enabled environment. Use a small repository whose source can be sent to Groq.
- Retrieval covers code files with extensions recognized by Tree-sitter Language Pack and uses hybrid lexical and semantic ranking.
- On this branch the HTTP API and React frontend wrap the engine. Multi-turn reasoning and durable conversation history are future work.
