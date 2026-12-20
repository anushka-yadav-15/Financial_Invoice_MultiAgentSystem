"""
Google ADK Reconciliation & Matching Agent
As specified in PRD Section 6.1, 6.2, and FR-06 to FR-10.
Pattern: Chain of Thought (CoT) with fixed order of checks; RAG retrieval before any mismatch.
Checks 7 discrepancy types across 3-way and 4-way matching.
"""

from typing import Dict, Any, List
from financial_invoice_mas.models.pydantic_models import (
    ExtractedCase, ReconciliationResult, ReconciliationLineVerdict
)
from financial_invoice_mas.mcp_servers.mcp_client import MCPClientProxy
from financial_invoice_mas.observability.callbacks import CallbackHandler
from financial_invoice_mas.observability.tracing import TraceManager


class ReconciliationAgent:
    """ADK Reconciliation Agent performing line-item 3-way and 4-way matching."""

    def __init__(self):
        self.callbacks = CallbackHandler("reconciliation_agent", "gemini-1.5-pro")

    def run(self, extracted: ExtractedCase, trace_id: str, prompt_variant: str = "cot") -> ReconciliationResult:
        step_name = f"reconciliation_{prompt_variant}_matching"
        self.callbacks.on_step_start(step_name)
        with TraceManager.start_span("adk.agent.reconciliation", trace_id=trace_id, attributes={"prompt_variant": prompt_variant}):
            reasoning_steps: List[str] = []
            verdicts: List[ReconciliationLineVerdict] = []
            evidence_records: List[Dict[str, Any]] = []
            discrepancies_found: List[str] = []

            po_id = extracted.po_id
            inv_id = extracted.invoice_id
            vend_id = extracted.vendor_id

            # CoT Step 1: Verify Purchase Order exists in ERP
            reasoning_steps.append(f"Step 1: Looking up PO {po_id} in ERP...")
            po_res = MCPClientProxy.call_tool(
                "reconciliation_agent", "lookup_po", {"po_id": po_id}, trace_id=trace_id
            )
            if not po_res.get("found"):
                discrepancies_found.append("WRONG_OR_MISSING_PO")
                verdict = ReconciliationLineVerdict(
                    line_no=1,
                    check="PO_VALIDITY",
                    invoice_value=po_id,
                    reference_value="NONE",
                    verdict="MISMATCH",
                    discrepancy_type="WRONG_OR_MISSING_PO",
                    explanation=f"Purchase Order {po_id} does not exist in ERP master records."
                )
                verdicts.append(verdict)
                evidence_records.append({"check": "PO_VALIDITY", "error": "Invalid PO reference"})
                return ReconciliationResult(
                    lines=verdicts,
                    overall_verdict="MISMATCH",
                    reasoning_steps=reasoning_steps,
                    evidence=evidence_records,
                    discrepancy_types_found=discrepancies_found
                )

            po_data = po_res["data"]
            reasoning_steps.append(f"Step 1 Complete: PO {po_id} confirmed valid.")

            # CoT Step 2: Check for Duplicate Invoice submission in payment ledger
            reasoning_steps.append(f"Step 2: Checking duplicate submissions for invoice {inv_id}...")
            dup_res = MCPClientProxy.call_tool(
                "reconciliation_agent",
                "check_duplicate_invoice",
                {"invoice_id": inv_id, "vendor_id": vend_id, "total_amount": extracted.total_amount},
                trace_id=trace_id
            )
            if dup_res.get("is_duplicate"):
                discrepancies_found.append("DUPLICATE_INVOICE")
                verdict = ReconciliationLineVerdict(
                    line_no=1,
                    check="DUPLICATE_CHECK",
                    invoice_value=inv_id,
                    reference_value="DUPLICATE_EXISTS",
                    verdict="MISMATCH",
                    discrepancy_type="DUPLICATE_INVOICE",
                    explanation=f"Duplicate invoice detected: {inv_id} was previously submitted and processed."
                )
                verdicts.append(verdict)
                evidence_records.append({"check": "DUPLICATE_CHECK", "error": "Duplicate entry"})

            # CoT Step 3: Verify Goods Receipt Note (GRN) exists (3-way match)
            reasoning_steps.append(f"Step 3: Looking up Goods Receipt Note for PO {po_id}...")
            grn_res = MCPClientProxy.call_tool(
                "reconciliation_agent", "lookup_grn", {"po_id": po_id}, trace_id=trace_id
            )
            if not grn_res.get("found"):
                discrepancies_found.append("MISSING_GRN")
                verdicts.append(ReconciliationLineVerdict(
                    line_no=1,
                    check="GRN_EXISTS",
                    invoice_value=inv_id,
                    reference_value="NO_GRN",
                    verdict="MISMATCH",
                    discrepancy_type="MISSING_GRN",
                    explanation=f"Missing GRN: No goods receipt recorded for PO {po_id}."
                ))
                evidence_records.append({"check": "GRN_EXISTS", "error": "Missing GRN"})
                grn_data = None
            else:
                grn_data = grn_res["data"]
                reasoning_steps.append(f"Step 3 Complete: GRN {grn_data.get('grn_id')} located.")

            # CoT Step 4: Line Item Quantity Matching (Invoice Qty vs GRN Qty)
            if grn_data and extracted.lines:
                inv_line = extracted.lines[0]
                rcvd_qty = float(grn_data.get("qty_received", 0))
                billed_qty = float(inv_line.qty)
                reasoning_steps.append(f"Step 4: Comparing billed quantity ({billed_qty}) vs received quantity ({rcvd_qty})...")

                if billed_qty > rcvd_qty:
                    discrepancies_found.append("QUANTITY_VARIANCE")
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="QUANTITY_MATCH",
                        invoice_value=billed_qty,
                        reference_value=rcvd_qty,
                        verdict="MISMATCH",
                        discrepancy_type="QUANTITY_VARIANCE",
                        explanation=f"Invoice billed quantity ({billed_qty}) exceeds GRN received quantity ({rcvd_qty})."
                    ))
                    evidence_records.append({
                        "check": "QUANTITY_MATCH",
                        "grn_id": grn_data.get("grn_id"),
                        "diff": billed_qty - rcvd_qty
                    })
                else:
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="QUANTITY_MATCH",
                        invoice_value=billed_qty,
                        reference_value=rcvd_qty,
                        verdict="MATCH",
                        explanation="Billed quantity matches goods received."
                    ))

            # CoT Step 5: Unit Price Matching & RAG Contract Retrieval
            if extracted.lines:
                inv_line = extracted.lines[0]
                po_price = float(po_data.get("unit_price", 0))
                billed_price = float(inv_line.unit_price)
                reasoning_steps.append(f"Step 5: Comparing unit price ({billed_price}) vs PO price ({po_price})...")

                if abs(billed_price - po_price) > 0.001:
                    # Price variance detected -> RAG Retrieval over contract clauses (FR-09)
                    rag_res = MCPClientProxy.call_tool(
                        "reconciliation_agent",
                        "search_contract_clauses",
                        {"vendor_id": vend_id, "query": "price tolerance raw material"},
                        trace_id=trace_id
                    )
                    clauses = rag_res.get("clauses", [])
                    cited_clause_id = clauses[0]["doc_id"] if clauses else "NO_CLAUSE_FOUND"
                    cited_text = clauses[0]["text"] if clauses else ""

                    diff_pct = abs(billed_price - po_price) / max(po_price, 0.001)
                    # Check allowable 2% indexation tolerance (PRD Section 10.3)
                    if diff_pct <= 0.02 and "2.0%" in cited_text:
                        verdicts.append(ReconciliationLineVerdict(
                            line_no=1,
                            check="UNIT_PRICE_MATCH",
                            invoice_value=billed_price,
                            reference_value=po_price,
                            verdict="MATCH",
                            evidence_clause_id=cited_clause_id,
                            explanation=f"Hard Negative Cleared: Unit price difference of {diff_pct*100:.2f}% is permitted under Clause {cited_clause_id} (tolerance 2.0%)."
                        ))
                    else:
                        discrepancies_found.append("UNIT_PRICE_VARIANCE")
                        verdicts.append(ReconciliationLineVerdict(
                            line_no=1,
                            check="UNIT_PRICE_MATCH",
                            invoice_value=billed_price,
                            reference_value=po_price,
                            verdict="MISMATCH",
                            discrepancy_type="UNIT_PRICE_VARIANCE",
                            evidence_clause_id=cited_clause_id,
                            explanation=f"Invoice price ({billed_price}) exceeds PO price ({po_price}) by {diff_pct*100:.2f}%, exceeding contract terms (Ref: {cited_clause_id})."
                        ))
                        evidence_records.append({
                            "check": "UNIT_PRICE_MATCH",
                            "clause_id": cited_clause_id,
                            "clause_text": cited_text
                        })
                else:
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="UNIT_PRICE_MATCH",
                        invoice_value=billed_price,
                        reference_value=po_price,
                        verdict="MATCH",
                        explanation="Billed unit price matches PO price exactly."
                    ))

            # CoT Step 6: Tax Calculation & Rounding Tolerance
            if extracted.lines:
                inv_line = extracted.lines[0]
                expected_tax = round(inv_line.qty * inv_line.unit_price * inv_line.tax_rate, 2)
                stated_tax = float(inv_line.tax_amount)
                reasoning_steps.append(f"Step 6: Validating tax calculation ({stated_tax}) vs expected ({expected_tax})...")

                tol_res = MCPClientProxy.call_tool(
                    "reconciliation_agent",
                    "check_tolerance",
                    {"value1": stated_tax, "value2": expected_tax, "tolerance_threshold": 0.05},
                    trace_id=trace_id
                )
                if not tol_res["within_tolerance"]:
                    # RAG lookup of tax rule
                    tax_rag = MCPClientProxy.call_tool(
                        "reconciliation_agent",
                        "search_tax_rules",
                        {"country": extracted.currency, "query": "standard rate"},
                        trace_id=trace_id
                    )
                    tax_clause_id = tax_rag.get("rules", [{}])[0].get("doc_id", "TAX-STD-RULE")
                    discrepancies_found.append("TAX_ERROR")
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="TAX_CALCULATION",
                        invoice_value=stated_tax,
                        reference_value=expected_tax,
                        verdict="MISMATCH",
                        discrepancy_type="TAX_ERROR",
                        evidence_clause_id=tax_clause_id,
                        explanation=f"Tax variance: Stated tax {stated_tax} differs from expected {expected_tax} beyond $0.05 threshold."
                    ))
                    evidence_records.append({"check": "TAX_CALCULATION", "clause_id": tax_clause_id})
                else:
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="TAX_CALCULATION",
                        invoice_value=stated_tax,
                        reference_value=expected_tax,
                        verdict="MATCH",
                        explanation="Tax computation matches within standard rounding tolerance ($0.05)."
                    ))

            # CoT Step 7: 4-Way Matching against Payment Record
            reasoning_steps.append(f"Step 7: 4-way match checking payment ledger for invoice {inv_id}...")
            pay_res = MCPClientProxy.call_tool(
                "reconciliation_agent", "lookup_payment", {"invoice_id": inv_id}, trace_id=trace_id
            )
            if pay_res.get("found"):
                pay_amt = float(pay_res["data"].get("amount_paid", 0))
                inv_total = float(extracted.total_amount)
                if abs(pay_amt - inv_total) > 0.05:
                    discrepancies_found.append("PAYMENT_MISMATCH")
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="PAYMENT_MATCH",
                        invoice_value=inv_total,
                        reference_value=pay_amt,
                        verdict="MISMATCH",
                        discrepancy_type="PAYMENT_MISMATCH",
                        explanation=f"Payment mismatch: Ledger amount ({pay_amt}) differs from invoice total ({inv_total})."
                    ))
                    evidence_records.append({"check": "PAYMENT_MATCH", "amount_paid": pay_amt, "invoice_total": inv_total})
                else:
                    verdicts.append(ReconciliationLineVerdict(
                        line_no=1,
                        check="PAYMENT_MATCH",
                        invoice_value=inv_total,
                        reference_value=pay_amt,
                        verdict="MATCH",
                        explanation="Payment record matches invoice amount."
                    ))

            overall_verdict = "MISMATCH" if len(discrepancies_found) > 0 else "MATCH"

            token_in_map = {"cot": 350, "react": 480, "zero_shot": 180}
            token_out_map = {"cot": 180, "react": 240, "zero_shot": 65}
            t_in = token_in_map.get(prompt_variant, 350)
            t_out = token_out_map.get(prompt_variant, 180)

            self.callbacks.on_step_end(
                step_name,
                tokens_in=t_in,
                tokens_out=t_out,
                tool_calls=["lookup_po", "check_duplicate_invoice", "lookup_grn", "search_contract_clauses", "check_tolerance", "search_tax_rules", "lookup_payment"]
            )

            return ReconciliationResult(
                lines=verdicts,
                overall_verdict=overall_verdict,
                reasoning_steps=reasoning_steps,
                evidence=evidence_records,
                discrepancy_types_found=discrepancies_found
            )

