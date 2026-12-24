"""FastAPI application factory for the localhost-only standup web UI."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from standup_ai.draft.models import TemplateValidationError
from standup_ai.providers.models import ProviderError
from standup_ai.web.schemas import (
    BootstrapResponseDTO,
    FormatRequest,
    FormatResponseDTO,
    GenerateRequest,
    PreviewRequest,
    ProviderDetectionDTO,
    SettingsResponseDTO,
    StandupDraftDTO,
    StandupPreviewDTO,
    UpdateSettingsRequest,
    WorkspaceDiscoveryDTO,
)
from standup_ai.web.security import LocalSecurityMiddleware
from standup_ai.web.service import StandupWebService

STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_DIR = STATIC_DIR


def create_app(
    *,
    port: int,
    launch_token: str,
    service: StandupWebService | None = None,
) -> FastAPI:
    """Create the local-only FastAPI application with strict same-browser security."""
    web_service = service or StandupWebService()

    app = FastAPI(
        title="standup-from-ai-sessions",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        LocalSecurityMiddleware,
        port=port,
        launch_token=launch_token,
    )

    if _STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html", media_type="text/html")

    @app.get("/api/bootstrap", response_model=BootstrapResponseDTO)
    def api_bootstrap() -> BootstrapResponseDTO:
        return web_service.get_bootstrap()

    @app.get("/api/workspaces/discover", response_model=WorkspaceDiscoveryDTO)
    def api_discover_workspaces() -> WorkspaceDiscoveryDTO:
        return web_service.discover_workspaces()

    @app.get("/api/settings", response_model=SettingsResponseDTO)
    def api_get_settings() -> SettingsResponseDTO:
        return web_service.get_settings()

    @app.put("/api/settings", response_model=SettingsResponseDTO)
    def api_update_settings(request: UpdateSettingsRequest) -> SettingsResponseDTO:
        try:
            return web_service.update_settings(request)
        except (ValueError, TypeError, TemplateValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/providers", response_model=ProviderDetectionDTO)
    def api_providers() -> ProviderDetectionDTO:
        return web_service.detect_providers()

    @app.post("/api/preview", response_model=StandupPreviewDTO)
    def api_preview(request: PreviewRequest) -> StandupPreviewDTO:
        try:
            return web_service.build_preview(request)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/generate", response_model=StandupDraftDTO)
    def api_generate(request: GenerateRequest):
        try:
            return web_service.generate_draft(request)
        except (ValueError, TypeError, TemplateValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ProviderError as exc:
            return JSONResponse(
                status_code=502,
                content={
                    "detail": exc.message,
                    "code": exc.code.value,
                    "provider_id": exc.provider_id,
                    "remediation": exc.remediation,
                },
            )

    @app.post("/api/format", response_model=FormatResponseDTO)
    def api_format(request: FormatRequest) -> FormatResponseDTO:
        try:
            return web_service.format_draft(request)
        except (ValueError, TypeError, TemplateValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/demo/reset", response_model=BootstrapResponseDTO)
    def api_demo_reset() -> BootstrapResponseDTO:
        try:
            return web_service.reset_demo()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app
