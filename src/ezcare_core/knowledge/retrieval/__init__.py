"""Offline database-backed retrieval for the authorized knowledge pilot."""

from .contracts import Config, Request, Result
from .service import RetrievalService

__all__ = ["Config", "Request", "Result", "RetrievalService"]
