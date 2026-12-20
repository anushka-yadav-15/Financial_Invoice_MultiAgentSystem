"""
A2A (Agent2Agent) Client for Google ADK Manager
As specified in PRD Section 5.1, 7.2 FR-31, and FR-37.
Allows ADK Manager to dispatch verification tasks across framework boundaries to CrewAI.
"""

from typing import Dict, Any
from financial_invoice_mas.crewai_service.a2a_server import a2a_server
from financial_invoice_mas.models.pydantic_models import VerificationResult
from financial_invoice_mas.observability.tracing import TraceManager


class A2AVerificationClient:
    """Client used by ADK Manager to communicate with CrewAI Verifier via A2A protocol."""

    @staticmethod
    def get_remote_agent_card() -> Dict[str, Any]:
        return a2a_server.handle_agent_card()

    @staticmethod
    def call_verification(blackboard_slice: Dict[str, Any]) -> VerificationResult:
        trace_id = blackboard_slice.get("trace_id", "")
        with TraceManager.start_span("a2a.adk.call_crewai_client", trace_id=trace_id):
            response = a2a_server.handle_verify_request(blackboard_slice)
            raw_result = response.get("result", {})
            return VerificationResult.model_validate(raw_result)

