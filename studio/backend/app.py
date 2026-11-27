"""Local-only FastAPI app; serves the compiled frontend on the same origin."""

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from runtime.definitions import ROOT

from .models import Health, Readiness, Workspace
from .service import UnknownAgent, readiness, workspace


def create_app(root: Path = ROOT, *, serve_frontend: bool = True) -> FastAPI:
    root = root.resolve()
    app = FastAPI(
        title="Agent Studio", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        # No CORS. Browser requests may originate only from a loopback UI.
        origin = request.headers.get("origin")
        if (
            origin
            and not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", origin)
        ) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Local requests only"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.get("/api/v1/health", response_model=Health, operation_id="getHealth")
    def health() -> Health:
        return Health()

    @app.get("/api/v1/workspace", response_model=Workspace, operation_id="getWorkspace")
    def get_workspace() -> Workspace:
        try:
            return workspace(root)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=503, detail="Workspace inventory unavailable") from None

    @app.get(
        "/api/v1/agents/{name}/readiness", response_model=Readiness, operation_id="getReadiness"
    )
    def get_readiness(name: str, include_dev: bool = False) -> Readiness:
        try:
            return readiness(root, name, include_dev=include_dev)
        except UnknownAgent:
            raise HTTPException(status_code=404, detail="Agent not found") from None
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=503, detail="Readiness check unavailable") from None

    # Do not let unknown API routes fall through to the SPA or static tree.
    @app.get("/api/{path:path}", include_in_schema=False)
    def missing_api(path: str):
        raise HTTPException(status_code=404, detail="API route not found")

    dist = Path(__file__).resolve().parents[1] / "frontend/dist"
    if serve_frontend and (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="studio")
    else:

        @app.get("/", include_in_schema=False)
        def missing_frontend():
            return JSONResponse(
                {"detail": "Build Studio frontend or start its Vite development server."},
                status_code=503,
            )

    return app
