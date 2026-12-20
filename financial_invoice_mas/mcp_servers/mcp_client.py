"""
MCP Client Proxy & Tool Dispatcher
As specified in PRD Section 6.4, 7.2 FR-23, and FR-34.
Enforces tool guardrails, dispatches to the 5 MCP servers, and records telemetry.
"""

from typing import Dict, Any, Optional
from financial_invoice_mas.guardrails.tool_guardrails import ToolGuardrail
from financial_invoice_mas.observability.tracing import TraceManager
import financial_invoice_mas.mcp_servers.erp_lookup_server as erp_srv
import financial_invoice_mas.mcp_servers.vector_search_server as vec_srv
import financial_invoice_mas.mcp_servers.document_parser_server as doc_srv
import financial_invoice_mas.mcp_servers.calculator_server as calc_srv
import financial_invoice_mas.mcp_servers.risk_model_server as risk_srv


class MCPClientProxy:
    """
    Standard MCP Client wrapper used by both ADK and CrewAI agents.
    Dispatches tool calls directly through the verified MCP server implementations,
    validates agent security permissions, and propagates trace spans.
    """

    TOOL_ROUTING = {
        # ERP Tools
        "lookup_po": (erp_srv.lookup_po, "erp_lookup"),
        "lookup_grn": (erp_srv.lookup_grn, "erp_lookup"),
        "lookup_payment": (erp_srv.lookup_payment, "erp_lookup"),
        "lookup_vendor": (erp_srv.lookup_vendor, "erp_lookup"),
        "check_duplicate_invoice": (erp_srv.check_duplicate_invoice, "erp_lookup"),
        "update_invoice_status": (erp_srv.update_invoice_status, "erp_lookup"),

        # Vector RAG Tools
        "search_contract_clauses": (vec_srv.search_contract_clauses, "vector_search"),
        "search_tax_rules": (vec_srv.search_tax_rules, "vector_search"),
        "search_precedents": (vec_srv.search_precedents, "vector_search"),

        # Document Parser Tools
        "parse_document_text": (doc_srv.parse_document_text, "document_parser"),
        "extract_invoice_fields": (doc_srv.extract_invoice_fields, "document_parser"),

        # Calculator Tools
        "compute_line_total": (calc_srv.compute_line_total, "calculator"),
        "compute_tax": (calc_srv.compute_tax, "calculator"),
        "check_tolerance": (calc_srv.check_tolerance, "calculator"),

        # Risk Model Tools
        "evaluate_invoice_risk": (risk_srv.evaluate_invoice_risk, "risk_model")
    }

    @classmethod
    def call_tool(
        cls,
        agent_name: str,
        tool_function_name: str,
        arguments: Dict[str, Any],
        trace_id: Optional[str] = None
    ) -> Dict[str, Any]:
        if tool_function_name not in cls.TOOL_ROUTING:
            raise ValueError(f"Unknown MCP Tool: {tool_function_name}")

        func, server_category = cls.TOOL_ROUTING[tool_function_name]

        # Enforce FR-34 Tool Guardrail: allow-list per agent
        ToolGuardrail.validate_tool_access(agent_name, server_category)

        # OpenTelemetry span for MCP tool call (PRD Section 12.6)
        with TraceManager.start_span(f"mcp.tool.{tool_function_name}", trace_id=trace_id):
            result = func(**arguments)

        return result

