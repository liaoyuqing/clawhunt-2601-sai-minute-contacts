"""FastAPI application for the minute contact review slice."""
from __future__ import annotations

from fastapi import FastAPI

from sai.minutes import bindings, contacts, match


def create_app() -> FastAPI:
    app = FastAPI(
        title="SAI minute contact matching",
        version="0.1.0",
        description="Deterministic decision-person to CRM contact matching for meeting minutes.",
    )
    app.include_router(match.router)
    app.include_router(bindings.router)
    app.include_router(contacts.router)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
