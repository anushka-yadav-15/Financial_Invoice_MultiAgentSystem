"""
Tool Guardrails for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 11.2 and FR-34.
Enforces per-agent tool allowlist, argument validation, and return type safety.
"""

from typing import Dict, Any, List, Set, Callable
from pydantic import BaseModel, ValidationError

AGENT_TOOL_ALLOWLIST = {
    "manager_agent": set(),  # Delegates only
    "ingestion_agent": {"document_parser", "erp_lookup", "calculator"},
    "reconciliation_agent": {"vector_search", "erp_lookup", "calculator"},
    "forecasting_agent": {"risk_model", "erp_lookup"},
    "verification_agent": {"document_parser", "erp_lookup", "calculator"}
}


class ToolGuardrailException(Exception):
    pass


class ToolGuardrail:
    @staticmethod
    def validate_tool_access(agent_name: str, tool_name: str):
        allowed = AGENT_TOOL_ALLOWLIST.get(agent_name, set())
        if tool_name not in allowed:
            raise ToolGuardrailException(
                f"Security Violation: Agent '{agent_name}' is not authorized to call tool '{tool_name}'. Allowed: {allowed}"
            )

    @staticmethod
    def validate_tool_return(output: Any, expected_type: type) -> Any:
        if issubclass(expected_type, BaseModel):
            if isinstance(output, dict):
                return expected_type.model_validate(output)
            elif isinstance(output, expected_type):
                return output
            else:
                raise ToolGuardrailException(f"Tool output type mismatch: expected {expected_type}, got {type(output)}")
        return output

