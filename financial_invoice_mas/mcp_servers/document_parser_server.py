"""
Document Parser & OCR MCP Server
As specified in PRD Section 6.4 and FR-03, FR-23.
Extracts structured invoice lines and header text from digital documents and simulated OCR.
"""

import re
from typing import Dict, Any, List
from mcp.server.mcpserver import MCPServer

server = MCPServer("document-parser-mcp-server")


@server.tool()
def parse_document_text(document_source: str) -> Dict[str, Any]:
    """Parse text layer or simulated OCR output from document string or file path."""
    lines = [line.strip() for line in document_source.split("\n") if line.strip()]
    return {
        "line_count": len(lines),
        "raw_text": document_source,
        "is_ocr": "[OCR" in document_source
    }


@server.tool()
def extract_invoice_fields(raw_text: str) -> Dict[str, Any]:
    """
    Extracts vendor_id, invoice_id, po_id, line items, and financial values from invoice text.
    """
    inv_id_match = re.search(r"INV-\d+", raw_text)
    po_id_match = re.search(r"PO-[\w-]+", raw_text)
    vend_id_match = re.search(r"VEND-\d+", raw_text)

    # Extract numeric quantities and totals
    qty_match = re.search(r"(?:Qty|Quantity):\s*([\d.]+)", raw_text, re.IGNORECASE)
    price_match = re.search(r"(?:Unit Price|Price):\s*([\d.]+)", raw_text, re.IGNORECASE)
    total_match = re.search(r"(?:Total|Amount):\s*([\d.]+)", raw_text, re.IGNORECASE)
    tax_match = re.search(r"(?:Tax|VAT):\s*([\d.]+)", raw_text, re.IGNORECASE)

    extracted = {
        "invoice_id": inv_id_match.group(0) if inv_id_match else "INV-UNKNOWN",
        "po_id": po_id_match.group(0) if po_id_match else "PO-UNKNOWN",
        "vendor_id": vend_id_match.group(0) if vend_id_match else "VEND-UNKNOWN",
        "qty": float(qty_match.group(1)) if qty_match else 1.0,
        "unit_price": float(price_match.group(1)) if price_match else 0.0,
        "tax_amount": float(tax_match.group(1)) if tax_match else 0.0,
        "total": float(total_match.group(1)) if total_match else 0.0,
        "confidence": 0.95 if "[OCR" not in raw_text else 0.78
    }
    return extracted

