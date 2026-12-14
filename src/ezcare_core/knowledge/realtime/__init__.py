"""Private E5 retrieval interface. No patient/API route or answer generation."""

from .contracts import Request, Response
from .service import RetrievalService

__all__ = ["Request", "Response", "RetrievalService"]
