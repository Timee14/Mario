"""Main entry point for the FastAPI application."""

from typing import Dict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.errors import register_exception_handlers
from app.routers import analytics, auth, game, ml, telemetry


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title="Mario Analytics API",
        version="0.1.0",
        description="Backend API for the Mario Analytics platformer game.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    register_exception_handlers(app)

    # Register API routers
    app.include_router(auth.router, prefix="/auth", tags=["Auth"])
    app.include_router(game.router, tags=["Game"])
    app.include_router(telemetry.router, prefix="/telemetry", tags=["Telemetry"])
    app.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
    app.include_router(ml.router, prefix="/ml", tags=["ML"])

    @app.get("/health", tags=["Health"])
    def get_health() -> Dict[str, str]:
        """Health check endpoint to verify backend service availability."""
        return {"status": "ok"}

    return app


app = create_app()
