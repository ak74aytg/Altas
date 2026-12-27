# Atlas

Ask questions about a public GitHub repository and get answers that link to the exact lines of code behind them.

**[Live demo](https://atlas.ak74ay.co.in/)** · Python · aiohttp · React · ChromaDB · BM25 · Tree-sitter · Groq

Atlas indexes a repository at one commit, finds the relevant code with hybrid search, and asks an LLM to explain it using only that code. Every citation is checked before the answer is shown.

> **Note:** The full version, including the HTTP API and React app described here, is on the [`frontend-phase-2`](https://github.com/ak74aytg/Altas/tree/frontend-phase-2) branch.

## What it does

- **Ask:** explains where and how something is implemented, with links to the exact lines on GitHub.
- **Search:** finds code by name (`make_response`) or by behavior ("sign the session cookie").
- **Works across languages:** splits code with Tree-sitter, so it isn't limited to Python.
- **Says when it doesn't know:** if the code doesn't support an answer, it returns no findings and explains what is missing.

## How it works

```mermaid
flowchart LR
    A[GitHub URL] --> B[Clone and pin commit]
    B --> C[Tree-sitter chunks]
    C --> D[(BM25 index)]
    C --> E[(ChromaDB vectors)]
    C --> F[(SQLite catalog)]
    Q[Question] --> D & E
    D & E --> G[Reciprocal rank fusion]
    G --> H[LLM with top 6 excerpts]
    H --> I[Citation check]
    I --> J[Answer with line links]
```

| Decision | Reason |
| --- | --- |
| Index each commit separately | Line links stay correct after the repository changes. |
| Combine BM25 and vector search | BM25 matches exact names. Vectors match meaning. |
| Split identifiers into parts | `make_response` and `makeResponse` both match "make response". |
| Fuse by rank, not score | BM25 and cosine scores are not on the same scale. |
| Request strict JSON and check citations | A finding is dropped if it cites lines the model was not shown. |
| Build in a staging folder, then rename | A failed build never leaves a half-finished index. |

The citation check confirms that cited lines exist in the evidence. It does not prove that the explanation is correct.

## Results

Measured on an Apple M1 with 8 GB of memory, using Flask 3.1.0, Requests 2.32.3 and Click 8.1.8.

### Search accuracy

Each test uses a documented function as the expected result. Docstrings are removed before indexing, so queries can't match their own text. **Hit@5** is the share of queries where the right function appears in the top 5 results.

| Query type | Cases | BM25 only | Vectors only | Hybrid (used by Atlas) |
| --- | ---: | ---: | ---: | ---: |
| Function name | 392 | 80.6% | 82.7% | **88.5%** |
| Plain-English description | 421 | 29.2% | **60.1%** | 47.5% |

Hybrid search is best for names, but BM25 currently hurts plain-English queries. Fixing that is the first item under [Next steps](#next-steps).

### Speed

| Repository | Chunks | Indexing | Median search | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| Flask | 2,295 | 14.8 s | 57 ms | 81 ms |
| Click | 1,831 | 10.5 s | 95 ms | 99 ms |
| Requests | 1,131 | 9.1 s | 38 ms | 43 ms |

Indexing includes cloning from a local copy and excludes loading the embedding model.

### Answers

A small check with 15 hand-written questions about Flask, using `openai/gpt-oss-20b`:

- 8 of 12 answerable questions cited the expected source file. Three failed with a model error and one returned no findings.
- All 3 questions about features Flask doesn't have were correctly declined.
- Median time was 1.7 s. The slowest took 24 s.

## Run it locally

You need Python 3.11+, Git, Node.js and a [Groq API key](https://console.groq.com/keys).

```bash
git clone --branch frontend-phase-2 https://github.com/ak74aytg/Altas.git
cd Altas
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export GROQ_API_KEY=your-key
python3 -m app.api
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The first run downloads the MiniLM embedding model. Search works without a Groq key, but asking questions needs one.

### Command line

```bash
python3 -m app.retrieval index https://github.com/pallets/click
python3 -m app.retrieval search https://github.com/pallets/click "parse options" --commit <sha>
python3 -m app.retrieval explain https://github.com/pallets/click "How are options parsed?" --commit <sha>
```

Use the full commit SHA printed by `index`.

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /repositories` | Start indexing `{"repository_url": "..."}` |
| `GET /repositories/{id}` | Check indexing status |
| `POST /repositories/{id}/search` | Search with `{"query": "..."}` |
| `POST /repositories/{id}/questions` | Ask with `{"question": "..."}` |
| `GET /health` | Health check |

## Project layout

```text
app/ingestion/      clone, pin the commit, split code into chunks
app/storage/        BM25, ChromaDB and SQLite indexes
app/retrieval/      hybrid search and the command line
app/intelligence/   LLM prompt, structured output, citation check
app/api/            HTTP API and background indexing jobs
frontend/           React interface
```

## Limitations

- Chunks don't know about calls in other files, so answers can miss behavior spread across a codebase.
- Markdown is excluded, but other documentation formats can still appear in results.
- Each question is independent. There is no conversation memory.
- The API indexes only the default branch of public GitHub repositories.

## Next steps

1. Ignore common words in BM25 and lower its weight for plain-English questions.
2. Retry when the model returns malformed output.
3. Add automated tests and a call graph for cross-file questions.
