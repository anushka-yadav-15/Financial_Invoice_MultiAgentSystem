"""
OpenTelemetry Tracing & Audit Log for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 9.1, 10.6, 12.6, and FR-37.
Provides unified trace spans across ADK, CrewAI, and MCP tools.
"""

import os
import time
import json
import uuid
from typing import Dict, Any, Optional
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, ConsoleSpanExporter

# Initialize global OpenTelemetry tracer
provider = TracerProvider()
# If needed, console or custom exporter can be attached
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("financial-invoice-mas", "1.0.0")

TRACE_LOG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "run_traces.jsonl")


class TraceManager:
    """Manages trace context propagation and JSONL logging across MAS boundaries."""

    @staticmethod
    def generate_trace_id() -> str:
        return uuid.uuid4().hex

    @staticmethod
    def start_span(name: str, trace_id: Optional[str] = None, attributes: Optional[Dict[str, Any]] = None):
        span = tracer.start_span(name)
        if attributes:
            for k, v in attributes.items():
                span.set_attribute(k, str(v))
        if trace_id:
            span.set_attribute("mas.trace_id", trace_id)
        return span

    @staticmethod
    def log_run_step(
        trace_id: str,
        case_id: str,
        agent: str,
        step: str,
        start_time: float,
        end_time: float,
        verdict: str = "N/A",
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        tool_calls: Optional[list] = None,
        error: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        latency_ms = round((end_time - start_time) * 1000, 2)
        entry = {
            "trace_id": trace_id,
            "case_id": case_id,
            "agent": agent,
            "step": step,
            "start": start_time,
            "end": end_time,
            "latency_ms": latency_ms,
            "verdict": verdict,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": round(cost_usd, 6),
            "tool_calls": tool_calls or [],
            "error": error,
            "metadata": metadata or {}
        }
        with open(TRACE_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return entry

