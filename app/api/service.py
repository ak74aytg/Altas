"""HTTP endpoints for repository indexing and commit-scoped questions."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict
from pathlib import Path

from aiohttp import web

from app.ingestion.repository import normalize_github_url
from app.intelligence.explain import ExplanationError, explain_feature
from app.retrieval.search import DEFAULT_INDEX_DIR, SearchError, search_functions

from .jobs import Job, JobStore, QueueFullError

JOBS = web.AppKey("jobs", JobStore)
QUESTION_SLOTS = web.AppKey("question_slots", asyncio.Semaphore)
ORIGINS = web.AppKey("origins", frozenset)
INDEX_DIRECTORY = web.AppKey("index_directory", Path)
logger = logging.getLogger(__name__)
SEARCH_LIMIT = 20


@web.middleware
async def json_api(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    origin = request.headers.get("Origin")
    origins = request.app[ORIGINS]
    allowed = origin in origins
    requested_method = request.headers.get("Access-Control-Request-Method")
    try:
        if request.method == "OPTIONS" and requested_method and allowed:
            if requested_method not in ("GET", "POST"):
                raise web.HTTPForbidden(reason="CORS method is unavailable.")
            response = web.Response(status=204, headers={
                "Access-Control-Allow-Methods": "GET, POST",
                "Access-Control-Allow-Headers": "Content-Type",
                "Vary": "Access-Control-Request-Method, Access-Control-Request-Headers",
            })
        else:
            response = await handler(request)
    except web.HTTPException as error:
        response = web.json_response({"error": error.reason}, status=error.status)
        if "Allow" in error.headers:
            response.headers["Allow"] = error.headers["Allow"]
    except Exception:
        logger.exception("API request failed")
        response = web.json_response({"error": "Internal server error."}, status=500)
    if origins:
        response.headers.add("Vary", "Origin")
    if allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        if "Location" in response.headers:
            response.headers["Access-Control-Expose-Headers"] = "Location"
    return response


async def job_lifecycle(application: web.Application) -> AsyncIterator[None]:
    jobs = JobStore(application[INDEX_DIRECTORY])
    application[JOBS] = jobs
    application[QUESTION_SLOTS] = asyncio.Semaphore(2)
    try:
        yield
    finally:
        await asyncio.to_thread(jobs.close)


async def read_text(request: web.Request, field: str, max_length: int) -> str:
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType(reason="Use Content-Type: application/json.")
    try:
        payload = await request.json()
    except (ValueError, LookupError) as error:
        raise web.HTTPBadRequest(reason="Request body must be valid JSON.") from error
    text = payload.get(field) if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip() or len(text) > max_length:
        raise web.HTTPUnprocessableEntity(reason=f"Provide {field} as text of 1 to {max_length} characters.")
    # UTF-8 JSON text cannot contain unpaired Unicode surrogates.
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise web.HTTPUnprocessableEntity(reason=f"Provide valid Unicode for {field}.") from error
    return text.strip()


def get_job(request: web.Request) -> Job:
    job = request.app[JOBS].get(request.match_info["repository_id"])
    if job is None:
        raise web.HTTPNotFound(reason="Repository job not found.")
    return job


async def health(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def submit_repository(request: web.Request) -> web.Response:
    url = await read_text(request, "repository_url", 512)
    try:
        canonical = normalize_github_url(url)
    except ValueError as error:
        raise web.HTTPUnprocessableEntity(reason=str(error)) from error
    try:
        job = request.app[JOBS].submit(canonical)
    except QueueFullError as error:
        raise web.HTTPTooManyRequests(reason="Indexing queue is full. Try again later.") from error
    return web.json_response(asdict(job), status=202, headers={"Location": f"/repositories/{job.id}"})


async def repository_status(request: web.Request) -> web.Response:
    return web.json_response(asdict(get_job(request)))


async def ask_question(request: web.Request) -> web.Response:
    job = get_job(request)
    if job.status != "ready" or job.commit_sha is None:
        raise web.HTTPConflict(reason=f"Repository indexing is {job.status}.")
    question = await read_text(request, "question", 2000)
    slots = request.app[QUESTION_SLOTS]
    if slots.locked():
        raise web.HTTPTooManyRequests(reason="Question capacity is full. Try again later.")
    try:
        async with slots:
            answer = await asyncio.to_thread(
                explain_feature, job.repository_url, job.commit_sha, question, index_dir=request.app[JOBS].index_dir
            )
    except ExplanationError as error:
        raise web.HTTPBadGateway(reason=str(error)) from error
    except SearchError as error:
        raise web.HTTPServiceUnavailable(reason="The indexed snapshot is unavailable.") from error
    return web.json_response(asdict(answer))


async def search_code(request: web.Request) -> web.Response:
    job = get_job(request)
    if job.status != "ready" or job.commit_sha is None:
        raise web.HTTPConflict(reason=f"Repository indexing is {job.status}.")
    query = await read_text(request, "query", 500)
    try:
        results = await asyncio.to_thread(
            search_functions, job.repository_url, job.commit_sha, query,
            index_dir=request.app[JOBS].index_dir, limit=SEARCH_LIMIT,
        )
    except SearchError as error:
        raise web.HTTPServiceUnavailable(reason="The indexed snapshot is unavailable.") from error
    return web.json_response({"query": query, **asdict(results)})


def create_app(index_dir: Path = DEFAULT_INDEX_DIR, *, origins: tuple[str, ...] = ()) -> web.Application:
    application = web.Application(middlewares=[json_api], client_max_size=16 * 1024)
    application[INDEX_DIRECTORY] = index_dir
    application[ORIGINS] = frozenset(origins)
    application.cleanup_ctx.append(job_lifecycle)
    application.add_routes([
        web.get("/health", health),
        web.post("/repositories", submit_repository),
        web.get("/repositories/{repository_id}", repository_status),
        web.post("/repositories/{repository_id}/questions", ask_question),
        web.post("/repositories/{repository_id}/search", search_code),
    ])
    return application
