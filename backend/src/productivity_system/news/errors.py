"""Domain exceptions for the news module."""

from __future__ import annotations


class NewsError(Exception):
    """Base class for news-module errors."""


class FetchError(NewsError):
    """Raised when an outbound HTTP fetch fails or is rejected."""


class UnsafeURLError(FetchError):
    """Raised when a URL fails the SSRF guard (private host, bad scheme, etc.)."""


class ResponseTooLargeError(FetchError):
    """Raised when a response exceeds the configured size cap."""


class SummarizerNotConfiguredError(NewsError):
    """Raised when summarization is requested but no provider is configured."""
