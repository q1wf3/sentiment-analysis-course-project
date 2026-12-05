"""HTTP routes and application startup."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.classifier import Predictor, SentimentClassifier
from app.files import export_csv, read_csv
from app.repository import RunRepository
from app.schemas import MAX_BODY, MAX_TEXT, RunInfo, RunResult, Source, TextInput

STATIC = Path(__file__).with_name("static")
ROOT = STATIC.parent.parent


async def read_body(request: Request, media_type: str) -> bytes:
    actual = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if actual != media_type:
        raise HTTPException(415, f"Ожидается Content-Type {media_type}.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "Максимальный размер запроса — 2 МиБ.")
        data.extend(chunk)
    return bytes(data)


def create_app(db_path: Path | None = None, predictor: Predictor | None = None) -> FastAPI:
    database = db_path or Path(os.environ.get("SENTIMENT_DB", ROOT / "data/runtime/history.sqlite3"))
    model = Path(os.environ.get("SENTIMENT_MODEL", ROOT / "models/sentiment.joblib"))

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.predictor = predictor if predictor is not None else SentimentClassifier(model)
        application.state.repository = RunRepository(database)
        yield

    application = FastAPI(title="Тональность", version="1.0.0", lifespan=lifespan)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    application.mount("/static", StaticFiles(directory=STATIC), name="static")

    @application.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    @application.get("/api/health")
    def health():
        return {"status": "ok", "model_version": application.state.predictor.version}

    def classify(texts: list[str], source: Source):
        classifier = application.state.predictor
        return application.state.repository.save(source, classifier.version, classifier.predict(texts))

    @application.post(
        "/api/analyze",
        response_model=RunResult,
        status_code=201,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": TextInput.model_json_schema()}},
            }
        },
    )
    async def analyze(request: Request):
        data = await read_body(request, "application/json")
        try:
            item = TextInput.model_validate_json(data)
            if "\0" in item.text:
                raise HTTPException(422, "Текст содержит недопустимый нулевой символ.")
        except ValidationError as error:
            raise HTTPException(422, f"Передайте текст длиной от 1 до {MAX_TEXT} символов.") from error
        return await run_in_threadpool(classify, [item.text], "text")

    @application.post(
        "/api/analyze/csv",
        response_model=RunResult,
        status_code=201,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    async def analyze_csv(request: Request):
        data = await read_body(request, "text/csv")
        try:
            items = await run_in_threadpool(read_csv, data)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return await run_in_threadpool(classify, items, "csv")

    @application.get("/api/runs", response_model=list[RunInfo])
    def history(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        return application.state.repository.list(limit, offset)

    @application.get("/api/runs/{run_id}", response_model=RunResult)
    def get_run(run_id: int):
        run = application.state.repository.get(run_id)
        if run is None:
            raise HTTPException(404, "Запуск не найден.")
        return run

    @application.get("/api/runs/{run_id}/export")
    def export(run_id: int):
        run = get_run(run_id)
        return Response(
            export_csv(run),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="sentiment-{run_id}.csv"'},
        )

    @application.delete("/api/runs/{run_id}", status_code=204)
    def delete(run_id: int):
        if not application.state.repository.delete(run_id):
            raise HTTPException(404, "Запуск не найден.")
        return Response(status_code=204)

    return application


app = create_app()
