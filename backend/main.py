"""The server. Puts the pieces together.

Run with:  python -m uvicorn backend.main:app --reload
"""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.rest import auth_routes
from backend.services import status
from backend.services.errors import AppError

app = FastAPI(title="Twiggy Genie", description="Food ordering for any AI assistant")

# Only our own web app may call this server from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("WEB_ORIGIN", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
def refused(request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(error.body(), error.status)


@app.exception_handler(RequestValidationError)
def bad_input(request: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:]) or "body"
    body = AppError("INVALID_INPUT", f"{field}: {first['msg']}").body()
    return JSONResponse(body, 422)


@app.get("/health")
def health() -> dict:
    return status.health()


app.include_router(auth_routes.router)
