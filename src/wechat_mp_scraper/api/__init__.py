"""FastAPI application package for the frontend-facing HTTP API."""

from .app import app, create_app

__all__ = ["app", "create_app"]
