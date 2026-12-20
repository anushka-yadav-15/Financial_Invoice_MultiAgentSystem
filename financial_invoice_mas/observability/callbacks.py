"""
Callbacks and Cost Tracking for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 5.4, 7.2 FR-29, 12.4, 12.6.
Tracks agent steps, tool calls, latencies, tokens, and calculates USD cost via dated price table.
"""

import time
import datetime
from typing import Dict, Any, List, Optional
from financial_invoice_mas.models.pydantic_models import UsageRecord

# Dated Price Table (November 2026 PRD specification)
# Price per million tokens (USD)
PRICE_TABLE = {
    "gemini-2.5-flash": {
        "input_per_million": 0.15,
        "output_per_million": 0.60
    },
    "gemini-1.5-pro": {
        "input_per_million": 1.25,
        "output_per_million": 5.00
    },
    "fast-agent": {
        "input_per_million": 0.15,
        "output_per_million": 0.60
    },
    "strong-agent": {
        "input_per_million": 1.25,
        "output_per_million": 5.00
    }
}


class CallbackHandler:
    """Monitors step execution, tool calls, latencies, and computes cost."""

    def __init__(self, agent_name: str, model_name: str = "gemini-2.5-flash"):
        self.agent_name = agent_name
        self.model_name = model_name
        self.records: List[UsageRecord] = []
        self._step_start_times: Dict[str, float] = {}

    def on_step_start(self, step_name: str):
        self._step_start_times[step_name] = time.time()

    def on_step_end(
        self,
        step_name: str,
        tokens_in: int = 150,
        tokens_out: int = 80,
        tool_calls: Optional[List[str]] = None
    ) -> UsageRecord:
        start_time = self._step_start_times.get(step_name, time.time())
        latency_ms = round((time.time() - start_time) * 1000, 2)

        pricing = PRICE_TABLE.get(self.model_name, PRICE_TABLE["gemini-2.5-flash"])
        cost = (
            (tokens_in / 1_000_000.0) * pricing["input_per_million"] +
            (tokens_out / 1_000_000.0) * pricing["output_per_million"]
        )

        record = UsageRecord(
            agent=self.agent_name,
            step=step_name,
            latency_ms=latency_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=round(cost, 7),
            tool_calls=tool_calls or []
        )
        self.records.append(record)
        return record

