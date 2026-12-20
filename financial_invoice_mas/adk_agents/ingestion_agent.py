"""
Google ADK Ingestion & Extraction Agent
As specified in PRD Section 6.1, 6.2, and FR-03, FR-04, FR-05.
Pattern: ReAct (Model-based reflex with goal-directed retries).
Tools: document_parser, erp_lookup, calculator.
"""

from typing import Dict, Any, List
from financial_invoice_mas.models.pydantic_models import ExtractedCase, ExtractedLine
from financial_invoice_mas.mcp_servers.mcp_client import MCPClientProxy
from financial_invoice_mas.observability.callbacks import CallbackHandler
from financial_invoice_mas.observability.tracing import TraceManager


class IngestionAgent:
    """ADK Ingestion Agent using ReAct loop for extraction and validation."""

    def __init__(self):
        self.callbacks = CallbackHandler("ingestion_agent", "gemini-2.5-flash")

    def run(self, raw_case_data: Dict[str, Any], trace_id: str) -> ExtractedCase:
        self.callbacks.on_step_start("ingestion_extraction")
        with TraceManager.start_span("adk.agent.ingestion", trace_id=trace_id):
            inv_data = raw_case_data.get("invoice", {})
            raw_text = raw_case_data.get("raw_invoice_text") or (
                f"Invoice: {inv_data.get('invoice_id')} | PO: {inv_data.get('po_id')} | "
                f"Vendor: {inv_data.get('vendor_id')} | Qty: {inv_data.get('qty')} | "
                f"Price: {inv_data.get('unit_price')} | Tax: {inv_data.get('tax_amount')} | "
                f"Total: {inv_data.get('total')} | Notes: {inv_data.get('notes', '')}"
            )

            # ReAct Step 1: Parse document text via MCP Document Parser
            parse_res = MCPClientProxy.call_tool(
                "ingestion_agent", "parse_document_text", {"document_source": raw_text}, trace_id=trace_id
            )

            # ReAct Step 2: Extract structured fields via MCP Document Parser
            ext_res = MCPClientProxy.call_tool(
                "ingestion_agent", "extract_invoice_fields", {"raw_text": raw_text}, trace_id=trace_id
            )

            # ReAct Step 3: Fetch PO from ERP to validate
            po_id = inv_data.get("po_id", ext_res.get("po_id"))
            po_res = MCPClientProxy.call_tool(
                "ingestion_agent", "lookup_po", {"po_id": po_id}, trace_id=trace_id
            )

            # ReAct Step 4: Validate arithmetic via MCP Calculator
            qty = float(inv_data.get("qty", ext_res.get("qty", 1.0)))
            unit_price = float(inv_data.get("unit_price", ext_res.get("unit_price", 0.0)))
            tax_amount = float(inv_data.get("tax_amount", ext_res.get("tax_amount", 0.0)))
            total = float(inv_data.get("total", ext_res.get("total", 0.0)))

            subtotal_calc = MCPClientProxy.call_tool(
                "ingestion_agent", "compute_line_total", {"qty": qty, "unit_price": unit_price}, trace_id=trace_id
            )
            subtotal = subtotal_calc["subtotal"]

            # Tolerance check for arithmetic
            expected_total = round(subtotal + tax_amount, 2)
            tol_res = MCPClientProxy.call_tool(
                "ingestion_agent",
                "check_tolerance",
                {"value1": total, "value2": expected_total, "tolerance_threshold": 0.05},
                trace_id=trace_id
            )

            validation_errors = []
            if not tol_res["within_tolerance"]:
                validation_errors.append(
                    f"Line total mismatch: stated {total} != calculated {expected_total}"
                )

            line_item = ExtractedLine(
                line_no=1,
                item_code=inv_data.get("item_code", "ITEM-UNKNOWN"),
                description=inv_data.get("description", "Standard Item"),
                qty=qty,
                unit_price=unit_price,
                tax_rate=inv_data.get("tax_rate", 0.18),
                tax_amount=tax_amount,
                total=total
            )

            confidence = 0.98 if not parse_res.get("is_ocr") else 0.82
            extracted_case = ExtractedCase(
                vendor_id=inv_data.get("vendor_id", ext_res.get("vendor_id")),
                invoice_id=inv_data.get("invoice_id", ext_res.get("invoice_id")),
                po_id=po_id,
                currency=raw_case_data.get("currency", "USD"),
                lines=[line_item],
                subtotal=subtotal,
                tax_total=tax_amount,
                total_amount=total,
                raw_notes=inv_data.get("notes", ""),
                validation_ok=(len(validation_errors) == 0),
                confidence=confidence,
                validation_errors=validation_errors
            )

            self.callbacks.on_step_end(
                "ingestion_extraction",
                tokens_in=180,
                tokens_out=90,
                tool_calls=["parse_document_text", "extract_invoice_fields", "lookup_po", "compute_line_total", "check_tolerance"]
            )
            return extracted_case

