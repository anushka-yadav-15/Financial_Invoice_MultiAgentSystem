"""
Risk Model MCP Server for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 6.4 and FR-11, FR-23.
Wraps the trained XGBoost model to evaluate invoice discrepancy probabilities and feature importances.
"""

from typing import Dict, Any
from mcp.server.mcpserver import MCPServer
from financial_invoice_mas.models.risk_model import InvoiceRiskModel

risk_model_instance = InvoiceRiskModel()
server = MCPServer("risk-model-mcp-server")


@server.tool()
def evaluate_invoice_risk(
    vendor_risk_profile: str,
    country: str,
    po_amount: float,
    invoice_amount: float,
    amount_diff: float,
    payment_terms_days: int = 30
) -> Dict[str, Any]:
    """
    Evaluates probability of discrepancy for an incoming invoice using trained ML model.
    Returns probability, risk tier (LOW, MEDIUM, HIGH), and top feature contributions.
    """
    result = risk_model_instance.predict(
        vendor_risk_profile=vendor_risk_profile,
        country=country,
        po_amount=po_amount,
        invoice_amount=invoice_amount,
        amount_diff=amount_diff,
        payment_terms_days=payment_terms_days
    )
    return result

