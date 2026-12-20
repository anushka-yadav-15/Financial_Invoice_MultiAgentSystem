"""
Calculator MCP Server for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 6.4 and FR-10, FR-23.
Calculates subtotals, tax rates, and validates tolerance policies.
"""

from typing import Dict, Any
from mcp.server.mcpserver import MCPServer

server = MCPServer("calculator-mcp-server")


@server.tool()
def compute_line_total(qty: float, unit_price: float) -> Dict[str, Any]:
    """Calculate subtotal from quantity and unit price."""
    subtotal = round(float(qty) * float(unit_price), 2)
    return {"subtotal": subtotal}


@server.tool()
def compute_tax(amount: float, tax_rate: float) -> Dict[str, Any]:
    """Calculate expected tax amount and gross total given tax rate."""
    tax = round(float(amount) * float(tax_rate), 2)
    gross = round(float(amount) + tax, 2)
    return {"tax_amount": tax, "gross_total": gross}


@server.tool()
def check_tolerance(value1: float, value2: float, tolerance_threshold: float = 0.05) -> Dict[str, Any]:
    """
    Check if difference between two financial amounts is within acceptable rounding or contract tolerance.
    PRD policy specifies standard $0.05 rounding tolerance.
    """
    diff = round(abs(float(value1) - float(value2)), 4)
    within = diff <= float(tolerance_threshold)
    return {
        "value1": float(value1),
        "value2": float(value2),
        "difference": diff,
        "within_tolerance": within,
        "threshold": float(tolerance_threshold)
    }

