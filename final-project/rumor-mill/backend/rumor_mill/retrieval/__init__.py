"""Retrieval adapters. Agents reach documents only through a RetrievalAdapter."""

from .base import Document, RetrievalAdapter, RetrievalError, SearchResult
from .fake import FakeDoc, FakeRetrieval

__all__ = ["Document", "FakeDoc", "FakeRetrieval", "RetrievalAdapter", "RetrievalError", "SearchResult"]
