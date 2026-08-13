"""EarthLens FastAPI application factory."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from earthlens.api.routes_analysis import router as analysis_router
from earthlens.api.routes_chat import router as chat_router
from earthlens.api.routes_feedback import router as feedback_router
from earthlens.api.routes_health import router as health_router
from earthlens.api.routes_monitoring import router as monitoring_router
from earthlens.api.routes_scenes import router as scenes_router
from earthlens.config.settings import Settings, get_settings
from earthlens.observability.logging import configure_logging
from earthlens.observability.middleware import RequestLoggingMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an application instance with explicit runtime configuration."""
    runtime_settings = settings or get_settings()
    configure_logging(level=runtime_settings.log_level, json_logs=runtime_settings.log_json)

    application = FastAPI(
        title=runtime_settings.app_name,
        version=runtime_settings.app_version,
        description="Traceable Earth-observation guidance and geospatial analysis.",
    )
    application.state.settings = runtime_settings
    application.dependency_overrides[get_settings] = lambda: runtime_settings
    application.add_middleware(RequestLoggingMiddleware)
    application.include_router(health_router)
    application.include_router(chat_router)
    application.include_router(scenes_router)
    application.include_router(analysis_router)
    application.include_router(feedback_router)
    application.include_router(monitoring_router)
    runtime_settings.artifact_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/artifacts",
        StaticFiles(directory=runtime_settings.artifact_dir),
        name="artifacts",
    )
    return application


app = create_app()
