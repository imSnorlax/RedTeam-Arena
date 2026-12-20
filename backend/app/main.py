from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy import text

from app.api import ai, assessments, audit, auth, phase6, targets, training
from app.core.config import signing_key
from app.database.session import engine


@asynccontextmanager
async def lifespan(app):
    signing_key()
    engine()
    yield
    engine().dispose()


app = FastAPI(title="AI Red Team Arena", version="0.1.0", lifespan=lifespan,
              description="Workspace authorization, target inventory and scoped assessment records.")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(targets.router, prefix="/api/v1")
app.include_router(assessments.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(phase6.router, prefix="/api/v1")
app.include_router(training.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")


@app.get("/healthz", include_in_schema=False)
def healthz():
    """Readiness check: the API process and its PostgreSQL connection are usable."""
    with engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.middleware("http")
async def request_id(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Request-ID"] = uuid4().hex
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Avoid echoing password fields or entire rejected JSON payloads.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()]})


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(status_code=409, content={"detail": "Record conflicts with an existing entry or constraint"})


@app.exception_handler(OperationalError)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable"})
