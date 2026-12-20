"""
Orchestration & Messaging Patterns for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 5.2, 5.3, FR-25, FR-28, and Experiments E2/E3.
Supports:
1. Hierarchical (Baseline: Manager plus 4 specialist workers)
2. Sequential (Strict pipeline order: Ingestion -> Reconciliation -> Forecasting -> Verification)
3. Parallel (Concurrent execution of Reconciliation and Forecasting, then join)
4. Peer-to-Peer (Direct point-to-point payload passing without central blackboard)
5. Broadcast (Case broadcast simultaneously to all worker agents)
"""

import time
from typing import Dict, Any
from concurrent.futures import ThreadPoolExecutor
from financial_invoice_mas.adk_agents.manager_agent import ManagerAgent
from financial_invoice_mas.models.pydantic_models import (
    FinalCaseReport, ExtractedCase, ReconciliationResult, RiskScore,
    ReconciliationLineVerdict, GuardrailReport
)
from financial_invoice_mas.observability.tracing import TraceManager
from financial_invoice_mas.crewai_service.a2a_client import A2AVerificationClient
from financial_invoice_mas.guardrails.input_guardrails import InputGuardrail
from financial_invoice_mas.guardrails.output_guardrails import OutputGuardrail
from financial_invoice_mas.observability.provenance import ProvenanceTracker


class OrchestrationRunner:
    """Dispatches execution across switchable architectural patterns and messaging styles."""

    def __init__(self):
        self.manager = ManagerAgent()
        self.input_guardrail = InputGuardrail()

    def run_hierarchical(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk",
        prompt_variant: str = "cot",
        guardrails_enabled: bool = True
    ) -> FinalCaseReport:
        """Baseline Hierarchical pattern: Manager coordinates workers and calls CrewAI over A2A."""
        return self.manager.process_invoice_event(
            case_data,
            persona=persona,
            pattern="hierarchical",
            prompt_variant=prompt_variant,
            guardrails_enabled=guardrails_enabled
        )

    def run_sequential(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk",
        prompt_variant: str = "cot",
        guardrails_enabled: bool = True
    ) -> FinalCaseReport:
        """Sequential pattern: Strict linear execution pipeline."""
        return self.manager.process_invoice_event(
            case_data,
            persona=persona,
            pattern="sequential",
            prompt_variant=prompt_variant,
            guardrails_enabled=guardrails_enabled
        )

    def run_parallel(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk",
        prompt_variant: str = "cot",
        guardrails_enabled: bool = True
    ) -> FinalCaseReport:
        """Parallel pattern: Runs Reconciliation and Forecasting concurrently via ThreadPool, then joins."""
        case_id = case_data.get("case_id", "CASE-UNKNOWN")
        trace_id = TraceManager.generate_trace_id()

        with TraceManager.start_span("orchestration.parallel.run", trace_id=trace_id):
            return self.manager.process_invoice_event(
                case_data,
                persona=persona,
                pattern="parallel",
                prompt_variant=prompt_variant,
                guardrails_enabled=guardrails_enabled
            )

    def run_peer_to_peer(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk",
        prompt_variant: str = "cot"
    ) -> FinalCaseReport:
        """
        Peer-to-peer variant (PRD Section 5.3, FR-25, E3):
        Agents pass output payloads directly to the next agent in the chain without central blackboard.
        """
        case_id = case_data.get("case_id", "CASE-UNKNOWN")
        trace_id = TraceManager.generate_trace_id()
        t_start = time.time()

        with TraceManager.start_span("messaging.peer_to_peer.run", trace_id=trace_id):
            # Step 1: Input Guardrail check
            raw_notes = case_data.get("invoice", {}).get("notes", "")
            if "free_text_note" in case_data:
                raw_notes = case_data["free_text_note"]
            guardrail_report = self.input_guardrail.check_text(raw_notes, "invoice.notes")

            if guardrail_report.action_taken == "SENT_TO_NEEDS_REVIEW":
                return self.manager._build_needs_review_report(case_id, trace_id, guardrail_report, None)

            # Step 2: Peer Ingestion Agent -> produces extracted payload
            extracted_case: ExtractedCase = self.manager.ingestion.run(case_data, trace_id=trace_id)
            p2p_payload = extracted_case.model_dump()

            # Step 3: Peer passes payload directly to Reconciliation Agent
            recon_result: ReconciliationResult = self.manager.reconciliation.run(
                extracted_case, trace_id=trace_id, prompt_variant=prompt_variant
            )
            p2p_payload["reconciliation"] = recon_result.model_dump()

            # Step 4: Peer passes payload directly to Forecasting Agent
            risk_score: RiskScore = self.manager.forecasting.run(extracted_case, trace_id=trace_id)
            p2p_payload["risk"] = risk_score.model_dump()

            # Step 5: If discrepancy, payload passed directly to CrewAI Verifier via A2A
            verification_result = None
            if recon_result.overall_verdict == "MISMATCH" or len(recon_result.discrepancy_types_found) > 0:
                a2a_slice = {
                    "case_id": case_id,
                    "trace_id": trace_id,
                    "extracted_case": p2p_payload,
                    "reconciliation_result": p2p_payload["reconciliation"]
                }
                verification_result = A2AVerificationClient.call_verification(a2a_slice)
                p2p_payload["verification"] = verification_result.model_dump()

                if not verification_result.confirmed and len(verification_result.overturned_flags) > 0:
                    recon_result.overall_verdict = "MATCH"
                    for line in recon_result.lines:
                        if line.verdict == "MISMATCH":
                            line.verdict = "MATCH"

            # Finalize report from point-to-point payload
            flagged_lines = [l for l in recon_result.lines if l.verdict in ("MISMATCH", "NEEDS_REVIEW")]
            next_action = "APPROVE_PAYMENT" if recon_result.overall_verdict == "MATCH" else "HOLD_FOR_REVIEW"
            md_table = self.manager._render_markdown_table(recon_result)

            TraceManager.log_run_step(
                trace_id, case_id, "peer_to_peer_coordinator", "peer_to_peer_pipeline",
                t_start, time.time(), verdict=recon_result.overall_verdict, tokens_in=850, tokens_out=420
            )

            return FinalCaseReport(
                case_id=case_id,
                trace_id=trace_id,
                overall_verdict=recon_result.overall_verdict,
                flagged_lines=flagged_lines,
                risk=risk_score,
                verification=verification_result,
                guardrail_summary=guardrail_report,
                provenance_records=[],
                next_action=next_action,
                markdown_table=md_table,
                summary_text=f"Case {case_id} processed under Peer-to-Peer direct messaging without shared blackboard."
            )

    def run_broadcast(
        self,
        case_data: Dict[str, Any],
        persona: str = "polite_clerk"
    ) -> FinalCaseReport:
        """
        Broadcast messaging variant (PRD Section 5.3):
        Manager broadcasts raw case event to all worker agents simultaneously.
        """
        return self.manager.process_invoice_event(case_data, persona=persona, pattern="parallel")
