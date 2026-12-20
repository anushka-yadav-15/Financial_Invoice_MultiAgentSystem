"""
Google ADK Forecasting & Risk-Scoring Agent
As specified in PRD Section 6.1, 6.2, and FR-11, FR-12.
Uses the trained XGBoost Risk Model MCP tool to evaluate invoice discrepancy probabilities.
"""

from typing import Dict, Any
from financial_invoice_mas.models.pydantic_models import ExtractedCase, RiskScore
from financial_invoice_mas.mcp_servers.mcp_client import MCPClientProxy
from financial_invoice_mas.observability.callbacks import CallbackHandler
from financial_invoice_mas.observability.tracing import TraceManager


class ForecastingAgent:
    """ADK Forecasting Agent that computes discrepancy risk to order the review queue."""

    def __init__(self):
        self.callbacks = CallbackHandler("forecasting_agent", "gemini-2.5-flash")

    def run(self, extracted: ExtractedCase, trace_id: str) -> RiskScore:
        self.callbacks.on_step_start("forecasting_risk_evaluation")
        with TraceManager.start_span("adk.agent.forecasting", trace_id=trace_id):
            # Fetch vendor risk profile and terms from ERP via MCP
            vend_res = MCPClientProxy.call_tool(
                "forecasting_agent", "lookup_vendor", {"vendor_id": extracted.vendor_id}, trace_id=trace_id
            )
            v_profile = "MEDIUM"
            v_country = "US"
            v_terms = 30
            if vend_res.get("found"):
                v_data = vend_res["data"]
                v_profile = v_data.get("risk_profile", "MEDIUM")
                v_country = v_data.get("country", "US")
                v_terms = v_data.get("payment_terms_days", 30)

            # Fetch PO to calculate difference
            po_res = MCPClientProxy.call_tool(
                "forecasting_agent", "lookup_po", {"po_id": extracted.po_id}, trace_id=trace_id
            )
            po_amount = po_res.get("data", {}).get("po_total", extracted.total_amount)
            amount_diff = round(abs(extracted.total_amount - po_amount), 2)

            # Call Risk Model MCP tool
            risk_res = MCPClientProxy.call_tool(
                "forecasting_agent",
                "evaluate_invoice_risk",
                {
                    "vendor_risk_profile": v_profile,
                    "country": v_country,
                    "po_amount": po_amount,
                    "invoice_amount": extracted.total_amount,
                    "amount_diff": amount_diff,
                    "payment_terms_days": v_terms
                },
                trace_id=trace_id
            )

            score = RiskScore(
                probability=risk_res["probability"],
                label=risk_res["label"],
                top_features=risk_res.get("top_features", {})
            )

            self.callbacks.on_step_end(
                "forecasting_risk_evaluation",
                tokens_in=110,
                tokens_out=45,
                tool_calls=["lookup_vendor", "lookup_po", "evaluate_invoice_risk"]
            )
            return score

