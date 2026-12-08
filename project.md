Milestone 1: GitHub Repository Intelligence

## Current project status

The current project is a local Python CLI and library for repository ingestion, indexing, search, and code explanations. The frontend and project HTTP API have been reverted and are not part of the current implementation. The connected application interface below is a product concept for possible future work; it is not available in this version. GitHub URLs can still be ingested through the Git CLI workflow described below.

Our first milestone is to build an AI-powered Codebase Intelligence Engine that can ingest a real software repository, understand its structure, find relevant code, and explain implementations with verifiable references.

It will understand code boundaries, combine semantic search with exact symbol matching, track repository revisions, and identify relationships between components.

1. What exactly are we building?
Imagine a new backend engineer joins a company with 20 microservices and thousands of source files.

They need answers to questions such as:
- Where is user authentication implemented?
- Which functions are called when a payment request arrives?
- How are database transactions handled?
- Where are retries configured?
- What code would potentially be affected if I modify validate_token()?
- Which module handles a particular error message?


Altas aims to shorten that discovery process, while giving engineers the original code evidence needed to verify its explanations.

Illustrative future application experience


Repository connected Illustrative application interface
acme / commerce-backend

Files 248 | Symbols 1,420 | Commit a83c12f

Where is payment retry logic implemented?
The retry mechanism appears in PaymentService.process_payment(). It delegates retry behavior to retry_with_backoff(), which handles transient failures.
Illustrative answer, not derived from a real repository
services/payment.py · Lines 42–87
utils/retry.py · Lines 12–39


2. How the complete system should work
There are two major workflows: repository indexing and code intelligence querying.

Workflow A — Repository ingestion

                                GitHub URL or local repository
                                Repository URL, branch, or commit

                                Repository acquisition
                                Clone / fetch → Resolve exact commit SHA

                                File discovery and filtering
                                Identify supported files; exclude binaries, generated content, secrets

                                Syntax-aware code parsing
                                Extract functions, classes, imports, signatures, line numbers

                                Code-aware chunking
                                Functions and classes become meaningful retrieval units

                Vector index                                        Lexical index
                Semantic embeddings                                 BM25 and symbols

                                Repository catalog
                                Repo ID, commit SHA, files, indexed status, metadata



Stage 1 — Repository acquisition
A user supplies:
https://github.com/organization/backend-service
Atlas obtains a local snapshot of that repository.
For the MVP, we'll use Git CLI through a controlled Python subprocess rather than relying entirely on GitHub API requests.
Git gives us repository contents and a specific commit SHA. GitHub APIs remain useful for repository metadata and later integrations, but API-based file traversal introduces request limits and additional complexity. 

Stage 2 — Parse code structurally
Traditional text-based RAG splits content by length or punctuation.
For code, that can produce useless chunks.
A simple word-based chunker could split the function halfway through, separating its signature from the logic.
Instead, Altas should extract meaningful code units.
Tree-sitter will allow us to introduce additional programming languages with a common syntax-tree-based approach. Its Python bindings expose parsing and syntax tree traversal functionality.

Stage 3 — Create code-aware chunks
A retrieval chunk should preserve enough information for the LLM to understand the code.
We'll store both the original code text and its associated metadata.
For especially large functions, we'll apply secondary splitting while preserving their parent symbol and original line ranges.
We should also index README files and selected configuration/documentation files, because important architectural information isn't always represented in code.

Stage 4 — Build two search indexes
This is one of the most important features of our project.

Semantic search                                         Lexical search
Understands the meaning of a query.                     Finds exact terminology and symbols.
"Where do we retry failed payments?"                    "Find retry_with_backoff."
Implemented using SentenceTransformers + ChromaDB.      Implemented using BM25 and exact symbol lookups.

Semantic search is good at concepts. Lexical search is important for function names, error messages, class names, and configuration keys.

Workflow B — User query
                            User question
                            "Where is authentication middleware implemented?"

                            Query analysis
                            Detect symbols, intent and selected repository

Vector search                                                   BM25 + symbol
Meaning-based matches                                           Exact matches

                            Result fusion and contextual expansion
                            Combine rankings, fetch related definitions and parent code

                            Groq LLM
                            Explain only what the retrieved code supports

                            Evidence-backed answer
                            Explanation + code references + uncertainty


We can combine rankings using Reciprocal Rank Fusion (RRF), which combines result positions instead of directly adding incomparable BM25 and vector scores.

Then the LLM receives the selected source snippets, file paths, symbol names, and line ranges.

For a code question, I want Atlas to return a structured answer containing the explanation, evidence references, and any unresolved uncertainty—not just a paragraph of AI-generated text.



thing i need to learn first
Code parsing	Python ast	Extract Python symbols, imports and line ranges
Multi-language parsing	Tree-sitter (later)	JavaScript, TypeScript, Java, Go and more
Code chunking	Custom AST-based chunker	Preserve complete functions and class context
Keyword retrieval	BM25S	Exact terms and identifier-oriented ranking
Symbol lookup	SQLite	Retrieve functions/classes by name and file
RRF



WHY ?

Python AST before Tree-sitter
Python AST is already available in the standard library and gives us reliable Python syntax structure. We can build and test the chunking logic without immediately dealing with multiple language grammars.
Tree-sitter becomes worthwhile when we genuinely add another language, not just because it's popular.




ChromaDB + BM25S + SQLite
These serve three different needs:
ChromaDB handles semantic similarity. BM25S ranks chunks by lexical relevance. SQLite stores exact symbol locations and repository state.
Their retrieval results must use a common chunk ID so we can merge them accurately.
At this stage, there's no need to migrate to Qdrant, Elasticsearch, or PostgreSQL.




SentenceTransformers
Keep your current all-MiniLM-L6-v2 model as the baseline, not necessarily the final code embedding model.
General-purpose text embeddings may perform poorly on exact identifiers or some code relationships. We'll measure that before selecting a code-oriented alternative.




Plain Python before LangChain or LangGraph
Milestone 1 has a predictable retrieval workflow. We can implement it using ordinary classes and functions.
Agent orchestration frameworks may become useful later for multi-step incident investigation, but they aren't necessary for indexing and searching a repository.
