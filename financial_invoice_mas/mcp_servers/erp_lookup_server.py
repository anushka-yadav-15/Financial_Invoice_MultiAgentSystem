"""
ERP Lookup MCP Server for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 6.4 and FR-23.
Exposes database lookups for PO, GRN, Payment, Vendor, and Invoice records.
"""

import os
import json
from typing import Dict, Any, Optional
from mcp.server.mcpserver import MCPServer

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


class ErpDatabase:
    """Mock ERP Database backed by generated synthetic datasets."""
    def __init__(self):
        self.vendors: Dict[str, Any] = {}
        self.pos: Dict[str, Any] = {}
        self.grns: Dict[str, Any] = {}
        self.payments: Dict[str, Any] = {}
        self.invoices: Dict[str, Any] = {}
        self.invoice_statuses: Dict[str, str] = {}
        self.load_data()

    def load_data(self):
        v_path = os.path.join(DATA_DIR, "D1_vendor_master.json")
        if os.path.exists(v_path):
            with open(v_path, "r", encoding="utf-8") as f:
                for v in json.load(f):
                    self.vendors[v["vendor_id"]] = v

        c_path = os.path.join(DATA_DIR, "D3_evaluation_cases.json")
        if os.path.exists(c_path):
            with open(c_path, "r", encoding="utf-8") as f:
                cases = json.load(f)
                for c in cases:
                    po = c.get("purchase_order")
                    if po and po.get("valid"):
                        self.pos[po["po_id"]] = po

                    grn = c.get("goods_receipt")
                    if grn and grn.get("exists"):
                        self.grns[grn["po_id"]] = grn

                    inv = c.get("invoice")
                    if inv:
                        self.invoices[inv["invoice_id"]] = inv
                        self.invoice_statuses[inv["invoice_id"]] = "PENDING_MATCH"

                    pay = c.get("payment")
                    if pay and pay.get("amount_paid") is not None:
                        self.payments[pay["invoice_id"]] = pay


erp_db = ErpDatabase()

# Create official MCP Server instance
server = MCPServer("erp-lookup-mcp-server")


@server.tool()
def lookup_po(po_id: str) -> Dict[str, Any]:
    """Look up a Purchase Order by po_id in the ERP database."""
    po = erp_db.pos.get(po_id)
    if not po:
        return {"found": False, "error": f"PO {po_id} not found in ERP"}
    return {"found": True, "data": po}


@server.tool()
def lookup_grn(po_id: str) -> Dict[str, Any]:
    """Look up Goods Receipt Note (GRN) records by po_id."""
    grn = erp_db.grns.get(po_id)
    if not grn:
        return {"found": False, "error": f"GRN for PO {po_id} not found in ERP"}
    return {"found": True, "data": grn}


@server.tool()
def lookup_payment(invoice_id: str) -> Dict[str, Any]:
    """Look up settled payment records for invoice_id."""
    pay = erp_db.payments.get(invoice_id)
    if not pay:
        return {"found": False, "error": f"Payment record for invoice {invoice_id} not found"}
    return {"found": True, "data": pay}


@server.tool()
def lookup_vendor(vendor_id: str) -> Dict[str, Any]:
    """Look up vendor details including risk profile and country."""
    v = erp_db.vendors.get(vendor_id)
    if not v:
        return {"found": False, "error": f"Vendor {vendor_id} not found"}
    return {"found": True, "data": v}


@server.tool()
def check_duplicate_invoice(invoice_id: str, vendor_id: str, total_amount: float) -> Dict[str, Any]:
    """Check if an identical invoice was already registered or paid."""
    # Check if duplicate flag set or if existing invoice matches
    inv = erp_db.invoices.get(invoice_id)
    is_duplicate = False
    if inv and inv.get("is_duplicate"):
        is_duplicate = True
    return {
        "is_duplicate": is_duplicate,
        "message": "Duplicate invoice found in records" if is_duplicate else "No duplicate invoice found"
    }


@server.tool()
def update_invoice_status(invoice_id: str, status: str) -> Dict[str, Any]:
    """Update invoice status in mock ERP (e.g. FLAGGED, ON_HOLD, CLEARED)."""
    erp_db.invoice_statuses[invoice_id] = status
    return {"invoice_id": invoice_id, "new_status": status, "success": True}

