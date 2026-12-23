"""The server. Puts the pieces together.

Run with:  python -m uvicorn backend.main:app --reload
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.agent import routes as agent_routes
from backend.mcp_server.server import mcp
from backend.rest import auth_routes, commerce_routes
from backend.rest.limits import per_minute
from backend.services import status
from backend.services.errors import AppError

for noisy in ("httpx", "mcp"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():  # /mcp fails without this
        yield


app = FastAPI(title="Twiggy Genie", description="Food ordering for any AI assistant",
              lifespan=lifespan)

# Only our own web app may call this server from a browser. Several addresses: use commas.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[site.strip().rstrip("/") for site in
                   os.getenv("WEB_ORIGIN",
                             "http://localhost:5173,http://127.0.0.1:5173").split(",")],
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
app.include_router(commerce_routes.router)
app.include_router(agent_routes.router,
                   dependencies=[Depends(per_minute("chat", 20, by_token=True))])

# Must stay last: it catches every address that is not listed above. It serves /mcp.
app.mount("/", mcp_app)
