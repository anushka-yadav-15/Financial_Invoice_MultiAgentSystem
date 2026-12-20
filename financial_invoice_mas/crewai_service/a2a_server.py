"""
A2A (Agent2Agent) Protocol Server for CrewAI Verification Agent
As specified in PRD Section 5.1, 7.2 FR-31, 9.1, and FR-37.
Exposes Agent Card and verification endpoint for cross-framework communication with Google ADK.
"""

from typing import Dict, Any
from financial_invoice_mas.crewai_service.verification_agent import VerificationService
from financial_invoice_mas.observability.tracing import TraceManager
from financial_invoice_mas.models.pydantic_models import VerificationResult


class A2AAgentCard:
    """Agent Card describing the verification worker according to A2A specification."""
    @staticmethod
    def get_card() -> Dict[str, Any]:
        return {
            "name": "CrewAI Verification Agent",
            "agent_id": "crewai-verifier-01",
            "version": "2.0.0",
            "framework": "CrewAI",
            "protocol": "A2A/1.0",
            "role": "Independent Financial Verification Specialist",
            "description": "Performs independent re-verification of 3-way/4-way reconciliation discrepancy flags against source documents and contractual allowances.",
            "capabilities": [
                "reconciliation_reverification",
                "contract_tolerance_validation",
                "audit_provenance_signing"
            ],
            "input_schema": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "trace_id": {"type": "string"},
                    "extracted_case": {"type": "object"},
                    "reconciliation_result": {"type": "object"}
                },
                "required": ["case_id", "trace_id", "reconciliation_result"]
            },
            "output_schema": VerificationResult.model_json_schema()
        }


class A2AVerificationServer:
    """A2A Server exposing CrewAI verification agent over A2A protocol."""
    def __init__(self):
        self.service = VerificationService()

    def handle_agent_card(self) -> Dict[str, Any]:
        return A2AAgentCard.get_card()

    def handle_verify_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        trace_id = payload.get("trace_id", "trace-unknown")
        case_id = payload.get("case_id", "case-unknown")

        # OpenTelemetry span crossing the A2A boundary (FR-37)
        with TraceManager.start_span("a2a.crewai.verification", trace_id=trace_id, attributes={"a2a.case_id": case_id}):
            result = self.service.verify_case(payload)
            return {
                "jsonrpc": "2.0",
                "result": result.model_dump(),
                "trace_id": trace_id
            }


# Singleton server instance
a2a_server = A2AVerificationServer()

