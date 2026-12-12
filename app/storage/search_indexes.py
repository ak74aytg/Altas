"""Build and query the BM25S and Chroma indexes for a repository snapshot."""

import re
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from app.ingestion.chunks import CodeChunk

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION = "code-chunks-v2"
WORD = re.compile(r"\w+")
IDENTIFIER_BOUNDARY = re.compile(r"_+|(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _tokens(text: str) -> list[str]:
    tokens = []
    for word in WORD.findall(text):
        folded = word.casefold()
        tokens.append(folded)
        tokens.extend(
            part.casefold() for part in IDENTIFIER_BOUNDARY.split(word)
            if part and part.casefold() != folded
        )
    return tokens


@lru_cache(maxsize=1)
def _embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME, trust_remote_code=False)


def _chroma(directory: Path):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=str(directory / "chroma"), settings=Settings(anonymized_telemetry=False))


def write_search_indexes(directory: Path, commit_sha: str, chunks: Sequence[CodeChunk]) -> None:
    import bm25s

    lexical = bm25s.BM25(method="lucene")
    lexical.index(
        [_tokens(f"{chunk.path}\n{chunk.language}\n{chunk.source}") for chunk in chunks],
        show_progress=False,
    )
    lexical.save(directory / "bm25s")

    model = _embedding_model()
    with _chroma(directory) as client:
        collection = client.create_collection(
            name=COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
        )
        batch_size = min(64, client.get_max_batch_size())
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            texts = [f"{chunk.language}\n{chunk.path}\n{chunk.source}" for chunk in batch]
            embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            collection.add(
                ids=[str(index) for index in range(start, start + len(batch))],
                embeddings=embeddings.tolist(),
                documents=[chunk.source for chunk in batch],
                metadatas=[
                    {"commit_sha": commit_sha, "language": chunk.language, "path": chunk.path}
                    for chunk in batch
                ],
            )


def lexical_ids(directory: Path, query: str, limit: int) -> list[int]:
    import bm25s

    tokens = _tokens(query)
    if not tokens:
        return []
    lexical = bm25s.BM25.load(directory / "bm25s", mmap=True)
    ids, scores = lexical.retrieve([tokens], k=limit, sorted=True, show_progress=False)
    return [int(chunk_id) for chunk_id, score in zip(ids[0], scores[0]) if score > 0]


def semantic_ids(directory: Path, commit_sha: str, query: str, limit: int) -> list[int]:
    embeddings = _embedding_model().encode([query], normalize_embeddings=True, show_progress_bar=False)
    with _chroma(directory) as client:
        collection = client.get_collection(name=COLLECTION, embedding_function=None)
        matches = collection.query(
            query_embeddings=embeddings.tolist(), n_results=limit, where={"commit_sha": commit_sha}, include=[]
        )
    return [int(chunk_id) for chunk_id in matches["ids"][0]]


def source_documents(directory: Path, commit_sha: str, ids: list[int]) -> dict[int, str]:
    """Read the source stored with the ranked chunks for this commit."""
    with _chroma(directory) as client:
        collection = client.get_collection(name=COLLECTION, embedding_function=None)
        result = collection.get(
            ids=[str(chunk_id) for chunk_id in ids], where={"commit_sha": commit_sha}, include=["documents"]
        )
    return {
        int(chunk_id): source
        for chunk_id, source in zip(result["ids"], result["documents"] or [])
        if source is not None
    }
