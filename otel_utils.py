"""
OpenTelemetry utilities for MCP trace context propagation.
Based on Langfuse MCP tracing example.
"""

from opentelemetry import trace
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.trace import set_span_in_context
from contextvars import copy_context
import functools

# Utils following this example in simplified
# https://github.com/langfuse/langfuse-examples/tree/main/applications/mcp-tracing


def extract_otel_context() -> dict:
    """Extract current OpenTelemetry context as W3C Trace Context format."""
    propagator = TraceContextTextMapPropagator()
    carrier = {}
    propagator.inject(carrier)
    return carrier


def inject_otel_context_to_meta(meta: dict = None) -> dict:
    """Inject OpenTelemetry context into MCP _meta field."""
    if meta is None:
        meta = {}

    otel_context = extract_otel_context()
    meta.update(otel_context)
    return meta


def restore_otel_context_from_meta(meta: dict):
    """Restore OpenTelemetry context from MCP _meta field."""
    if not meta:
        return

    propagator = TraceContextTextMapPropagator()
    context = propagator.extract(meta)

    # Set the context in the current execution context
    token = trace.context_api.attach(context)
    return token


def with_otel_context_from_meta(func):
    """
    Decorator to restore OpenTelemetry context from MCP _meta parameter.
    Use this on MCP tool functions that receive _meta parameter.
    """

    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        _meta = kwargs.get("_meta") or {}
        token = restore_otel_context_from_meta(_meta)
        try:
            return await func(*args, **kwargs)
        finally:
            if token:
                trace.context_api.detach(token)

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        _meta = kwargs.get("_meta") or {}
        token = restore_otel_context_from_meta(_meta)
        try:
            return func(*args, **kwargs)
        finally:
            if token:
                trace.context_api.detach(token)

    # Return appropriate wrapper based on whether function is async
    import asyncio

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    else:
        return sync_wrapper
