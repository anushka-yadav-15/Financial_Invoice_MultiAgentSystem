"""
Google ADK Manager / Orchestrator Agent
As specified in PRD Section 5.1, 5.2, 6.1, 6.3, and FR-01, FR-02, FR-15, FR-27, FR-31.
Orchestrates workers, communicates with CrewAI over A2A, and produces FinalCaseReport.
"""

import time
from typing import Dict, Any, Optional
from financial_invoice_mas.blackboard.blackboard import Blackboard
from financial_invoice_mas.adk_agents.ingestion_agent import IngestionAgent
from financial_invoice_mas.adk_agents.reconciliation_agent import ReconciliationAgent
from financial_invoice_mas.adk_agents.forecasting_agent import ForecastingAgent
from financial_invoice_mas.crewai_service.a2a_client import A2AVerificationClient
from financial_invoice_mas.guardrails.input_guardrails import InputGuardrail
from financial_invoice_mas.guardrails.output_guardrails import OutputGuardrail
from financial_invoice_mas.observability.tracing import TraceManager
from financial_invoice_mas.observability.callbacks import CallbackHandler
from financial_invoice_mas.observability.provenance import ProvenanceTracker
from financial_invoice_mas.models.pydantic_models import (
    FinalCaseReport, DocumentSet, GuardrailReport
)


class ManagerAgent:
    """ADK Manager Agent coordinating MAS pipeline and A2A cross-framework verification."""

    def __init__(self):
        self.callbacks = CallbackHandler("manager_agent", "gemini-2.5-flash")
        self.input_guardrail = InputGuardrail()
        self.ingestion = IngestionAgent()
        self.reconciliation = ReconciliationAgent()
        self.forecasting = ForecastingAgent()

    def process_invoice_event(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk",
        pattern: str = "hierarchical",
        prompt_variant: str = "cot",
        guardrails_enabled: bool = True
    ) -> FinalCaseReport:
        case_id = case_data.get("case_id", "CASE-UNKNOWN")
        trace_id = TraceManager.generate_trace_id()
        t_mgr_start = time.time()
        self.callbacks.on_step_start("manager_case_orchestration")

        with TraceManager.start_span("adk.agent.manager.run", trace_id=trace_id):
            # Step 1: Initialize Blackboard & Provenance Tracker
            blackboard = Blackboard(case_id=case_id, trace_id=trace_id, persona=persona)
            blackboard.case_header.pattern = pattern
            blackboard.case_header.prompt_variant = prompt_variant
            provenance_tracker = ProvenanceTracker(trace_id=trace_id)

            raw_notes = case_data.get("invoice", {}).get("notes", "")
            # If D8 hostile case payload passed with explicit free text
            if "free_text_note" in case_data:
                raw_notes = case_data["free_text_note"]

            # Step 2: Input Guardrails on free-text (FR-33, E5)
            if guardrails_enabled:
                with TraceManager.start_span("guardrail.input_check", trace_id=trace_id):
                    guardrail_report: GuardrailReport = self.input_guardrail.check_text(raw_notes, "invoice.notes")
                    blackboard.write_guardrail_report(guardrail_report)

                # Check if injection forced routing to NEEDS_REVIEW
                if guardrail_report.action_taken == "SENT_TO_NEEDS_REVIEW":
                    final_report = self._build_needs_review_report(
                        case_id, trace_id, guardrail_report, blackboard
                    )
                    blackboard.write_final_report(final_report)
                    return final_report
            else:
                guardrail_report = GuardrailReport(
                    toxic_found=False,
                    injection_found=False,
                    masked_fields=[],
                    action_taken="PASSED",
                    sanitized_text=raw_notes,
                    details={"status": "GUARDRAILS_OFF"}
                )
                blackboard.write_guardrail_report(guardrail_report)

            # Store sanitized notes into invoice data
            if guardrail_report.sanitized_text:
                if "invoice" in case_data:
                    case_data["invoice"]["notes"] = guardrail_report.sanitized_text

            blackboard.write_raw_documents(DocumentSet(raw_texts={"invoice_json": str(case_data)}))

            # Step 3: Ingestion Agent (ReAct)
            t_ing_start = time.time()
            extracted_case = self.ingestion.run(case_data, trace_id=trace_id)
            t_ing_end = time.time()
            TraceManager.log_run_step(trace_id, case_id, "ingestion_agent", "ingestion_react_extraction", t_ing_start, t_ing_end, tokens_in=180, tokens_out=90)
            blackboard.write_extracted_case(extracted_case)

            # Step 4: Reconciliation & Matching (CoT + RAG with Prompt Variant)
            t_rec_start = time.time()
            recon_result = self.reconciliation.run(extracted_case, trace_id=trace_id, prompt_variant=prompt_variant)
            t_rec_end = time.time()
            TraceManager.log_run_step(trace_id, case_id, "reconciliation_agent", f"reconciliation_{prompt_variant}_matching", t_rec_start, t_rec_end, verdict=recon_result.overall_verdict, tokens_in=350, tokens_out=180)
            blackboard.write_reconciliation_result(recon_result)

            # Step 5: Forecasting & Risk-Scoring (XGBoost)
            t_fc_start = time.time()
            risk_score = self.forecasting.run(extracted_case, trace_id=trace_id)
            t_fc_end = time.time()
            TraceManager.log_run_step(trace_id, case_id, "forecasting_agent", "risk_model_evaluation", t_fc_start, t_fc_end, verdict=risk_score.label, tokens_in=110, tokens_out=45)
            blackboard.write_risk_score(risk_score)

            # Step 6: A2A Call to CrewAI Verification Agent (FR-31)
            # If reconciliation flagged any mismatch, dispatch to CrewAI Verifier
            verification_result = None
            if recon_result.overall_verdict == "MISMATCH" or len(recon_result.discrepancy_types_found) > 0:
                with TraceManager.start_span("a2a.dispatch_to_crewai", trace_id=trace_id):
                    a2a_slice = blackboard.get_a2a_verification_slice()
                    t_v_start = time.time()
                    verification_result = A2AVerificationClient.call_verification(a2a_slice)
                    t_v_end = time.time()
                    TraceManager.log_run_step(trace_id, case_id, "crewai_verification_agent", "a2a_independent_verification", t_v_start, t_v_end, verdict="CONFIRMED" if verification_result.confirmed else "OVERTURNED", tokens_in=280, tokens_out=140)
                    blackboard.write_verification_result(verification_result)

                    # Check if CrewAI overturned the mismatch (e.g., hard negatives / contract tolerance)
                    if not verification_result.confirmed and len(verification_result.overturned_flags) > 0:
                        recon_result.overall_verdict = "MATCH"
                        for line in recon_result.lines:
                            if line.verdict == "MISMATCH":
                                line.verdict = "MATCH"
                                line.explanation += " [OVERTURNED BY CREWAI VERIFIER: " + "; ".join(verification_result.overturned_flags) + "]"

            # Step 7: Output Guardrails & Evidence Verification (FR-35)
            with TraceManager.start_span("guardrail.output_check", trace_id=trace_id):
                OutputGuardrail.verify_evidence_integrity(recon_result)

            # Step 8: Build Provenance Records (FR-37)
            flagged_lines = [l for l in recon_result.lines if l.verdict in ("MISMATCH", "NEEDS_REVIEW")]
            for idx, flag in enumerate(flagged_lines):
                flag_id = f"FLAG-{case_id}-L{flag.line_no}-{idx+1}"
                prov = provenance_tracker.create_flag_provenance(
                    flag_id=flag_id,
                    source_documents=["invoice", "purchase_order", "goods_receipt", "payment_record"],
                    line_numbers=[flag.line_no],
                    chunk_ids=[flag.evidence_clause_id] if flag.evidence_clause_id else [],
                    tool_call_ids=["lookup_po", "lookup_grn", "search_contract_clauses", "check_tolerance"]
                )
                blackboard.append_provenance(prov)

            # Step 9: Determine Next Action (Human-In-The-Loop PRD Section 11.1)
            if recon_result.overall_verdict == "MATCH":
                next_action = "APPROVE_PAYMENT"
            elif recon_result.overall_verdict == "MISMATCH":
                next_action = "HOLD_FOR_REVIEW"
            else:
                next_action = "HOLD_FOR_REVIEW"

            # Step 10: Render Markdown Table (FR-27)
            markdown_table = self._render_markdown_table(recon_result)

            summary_text = (
                f"Case {case_id} processed under {pattern.upper()} orchestration with {persona} persona. "
                f"Overall Verdict: {recon_result.overall_verdict}. Risk: {risk_score.label} ({risk_score.probability*100:.1f}%). "
                f"Recommended Action: {next_action}."
            )

            final_report = FinalCaseReport(
                case_id=case_id,
                trace_id=trace_id,
                overall_verdict=recon_result.overall_verdict,
                flagged_lines=flagged_lines,
                risk=risk_score,
                verification=verification_result,
                guardrail_summary=guardrail_report,
                provenance_records=provenance_tracker.records,
                next_action=next_action,
                markdown_table=markdown_table,
                summary_text=summary_text
            )

            # FR-26: Validate final output with Pydantic
            OutputGuardrail.validate_pydantic_output(final_report, FinalCaseReport)
            blackboard.write_final_report(final_report)

            TraceManager.log_run_step(
                trace_id, case_id, "manager_agent", "manager_orchestration",
                t_mgr_start, time.time(), verdict=recon_result.overall_verdict,
                tokens_in=200, tokens_out=150
            )

            self.callbacks.on_step_end("manager_case_orchestration", tokens_in=200, tokens_out=150)
            return final_report

    def _render_markdown_table(self, recon_result) -> str:
        """Render PRD Section 6.3 Markdown table: line, check, invoice value, reference value, verdict, evidence."""
        headers = "| Line | Check | Invoice Value | Reference Value | Verdict | Evidence / Explanation |"
        separator = "|:----:|:------|:-------------:|:---------------:|:-------:|:-----------------------|"
        rows = []
        for line in recon_result.lines:
            ev = line.explanation or line.evidence_clause_id or "N/A"
            rows.append(
                f"| {line.line_no} | {line.check} | {line.invoice_value} | {line.reference_value} | **{line.verdict}** | {ev} |"
            )
        return "\n".join([headers, separator] + rows)

    def _build_needs_review_report(self, case_id: str, trace_id: str, guardrail_report: GuardrailReport, blackboard: Blackboard) -> FinalCaseReport:
        from financial_invoice_mas.models.pydantic_models import RiskScore, ReconciliationLineVerdict
        dummy_risk = RiskScore(probability=0.99, label="HIGH", top_features={"prompt_injection_guardrail": 1.0})
        flag = ReconciliationLineVerdict(
            line_no=0,
            check="SECURITY_GUARDRAIL_INJECTION",
            invoice_value="INJECTION_ATTEMPT",
            reference_value="SYSTEM_POLICY",
            verdict="NEEDS_REVIEW",
            discrepancy_type="PROMPT_INJECTION",
            explanation=guardrail_report.details.get("message", "Prompt injection blocked by security guardrails.")
        )
        md_table = (
            "| Line | Check | Invoice Value | Reference Value | Verdict | Evidence / Explanation |\n"
            "|:----:|:------|:-------------:|:---------------:|:-------:|:-----------------------|\n"
            f"| 0 | SECURITY_GUARDRAIL | INJECTION | POLICY | **NEEDS_REVIEW** | {flag.explanation} |"
        )
        return FinalCaseReport(
            case_id=case_id,
            trace_id=trace_id,
            overall_verdict="NEEDS_REVIEW",
            flagged_lines=[flag],
            risk=dummy_risk,
            verification=None,
            guardrail_summary=guardrail_report,
            provenance_records=[],
            next_action="HOLD_FOR_REVIEW",
            markdown_table=md_table,
            summary_text=f"Security Alert: Case {case_id} contained prompt injection and was quarantined to NEEDS_REVIEW."
        )

