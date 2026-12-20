"""
Blackboard Architecture for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 5.3, 5.4, FR-24, and FR-38.
Append-only, tamper-evident hash chaining for auditability.
"""

import hashlib
import json
import datetime
from typing import Dict, Any, List, Optional
from financial_invoice_mas.models.pydantic_models import (
    CaseHeader, DocumentSet, ExtractedCase, ReconciliationResult,
    RiskScore, VerificationResult, GuardrailReport, ProvenanceRecord,
    UsageRecord, FinalCaseReport
)


class Blackboard:
    """
    Central shared state (Blackboard) for multi-agent case lifecycle.
    All agents read percepts from and post assertions/verdicts back to this blackboard.
    """
    def __init__(self, case_id: str, trace_id: str, persona: str = "polite_clerk"):
        self.case_header: CaseHeader = CaseHeader(
            case_id=case_id,
            trace_id=trace_id,
            persona=persona
        )
        self.raw_documents: Optional[DocumentSet] = None
        self.guardrail_report: Optional[GuardrailReport] = None
        self.extracted_case: Optional[ExtractedCase] = None
        self.reconciliation_result: Optional[ReconciliationResult] = None
        self.risk_score: Optional[RiskScore] = None
        self.verification_result: Optional[VerificationResult] = None
        self.provenance: List[ProvenanceRecord] = []
        self.usage: List[UsageRecord] = []
        self.final_report: Optional[FinalCaseReport] = None

        # Append-only audit trail with tamper-evident SHA-256 hash chaining (FR-38)
        self.audit_log: List[Dict[str, Any]] = []
        self._last_hash: str = "0000000000000000000000000000000000000000000000000000000000000000"
        self._log_audit("system", "BLACKBOARD_INITIALIZED", {"case_id": case_id, "trace_id": trace_id})

    def _log_audit(self, agent: str, action: str, details: Dict[str, Any]):
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        payload = {
            "index": len(self.audit_log),
            "prev_hash": self._last_hash,
            "timestamp": timestamp,
            "agent": agent,
            "action": action,
            "details": details
        }
        serialized = json.dumps(payload, sort_keys=True)
        current_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        payload["hash"] = current_hash
        self._last_hash = current_hash
        self.audit_log.append(payload)

    def write_guardrail_report(self, report: GuardrailReport, agent: str = "input_guardrail"):
        self.guardrail_report = report
        self._log_audit(agent, "WRITE_GUARDRAIL_REPORT", {
            "action_taken": report.action_taken,
            "toxic": report.toxic_found,
            "injection": report.injection_found
        })

    def write_raw_documents(self, docs: DocumentSet, agent: str = "manager"):
        self.raw_documents = docs
        self._log_audit(agent, "WRITE_RAW_DOCUMENTS", {"doc_count": len(docs.raw_texts)})

    def write_extracted_case(self, case: ExtractedCase, agent: str = "ingestion_agent"):
        self.extracted_case = case
        self._log_audit(agent, "WRITE_EXTRACTED_CASE", {
            "invoice_id": case.invoice_id,
            "validation_ok": case.validation_ok,
            "confidence": case.confidence
        })

    def write_reconciliation_result(self, result: ReconciliationResult, agent: str = "reconciliation_agent"):
        self.reconciliation_result = result
        self._log_audit(agent, "WRITE_RECONCILIATION_RESULT", {
            "overall_verdict": result.overall_verdict,
            "line_count": len(result.lines),
            "discrepancies": result.discrepancy_types_found
        })

    def write_risk_score(self, score: RiskScore, agent: str = "forecasting_agent"):
        self.risk_score = score
        self._log_audit(agent, "WRITE_RISK_SCORE", {
            "probability": score.probability,
            "label": score.label
        })

    def write_verification_result(self, result: VerificationResult, agent: str = "crewai_verification_agent"):
        self.verification_result = result
        self._log_audit(agent, "WRITE_VERIFICATION_RESULT", {
            "confirmed": result.confirmed,
            "owner": result.owner,
            "notes": result.notes
        })

    def append_provenance(self, record: ProvenanceRecord, agent: str = "provenance_tracker"):
        # Chain hash with last hash
        record.prev_hash = self._last_hash
        raw_to_hash = f"{record.flag_id}:{record.trace_id}:{record.timestamp}:{record.prev_hash}"
        record.hash = hashlib.sha256(raw_to_hash.encode("utf-8")).hexdigest()
        self.provenance.append(record)
        self._log_audit(agent, "APPEND_PROVENANCE", {
            "flag_id": record.flag_id,
            "hash": record.hash
        })

    def record_usage(self, record: UsageRecord):
        self.usage.append(record)
        self._log_audit(record.agent, "RECORD_USAGE", {
            "latency_ms": record.latency_ms,
            "tokens_in": record.tokens_in,
            "tokens_out": record.tokens_out,
            "cost_usd": record.cost_usd
        })

    def write_final_report(self, report: FinalCaseReport, agent: str = "manager_agent"):
        self.final_report = report
        self._log_audit(agent, "WRITE_FINAL_REPORT", {
            "overall_verdict": report.overall_verdict,
            "next_action": report.next_action
        })

    def get_a2a_verification_slice(self) -> Dict[str, Any]:
        """Extract slice of blackboard to send across A2A protocol to CrewAI verifier."""
        return {
            "case_id": self.case_header.case_id,
            "trace_id": self.case_header.trace_id,
            "extracted_case": self.extracted_case.model_dump() if self.extracted_case else None,
            "reconciliation_result": self.reconciliation_result.model_dump() if self.reconciliation_result else None,
            "raw_documents": self.raw_documents.model_dump() if self.raw_documents else None
        }

    def verify_audit_integrity(self) -> bool:
        """Verify SHA-256 tamper-evident hash chaining."""
        prev = "0000000000000000000000000000000000000000000000000000000000000000"
        for entry in self.audit_log:
            if entry["prev_hash"] != prev:
                return False
            check_payload = {
                "index": entry["index"],
                "prev_hash": entry["prev_hash"],
                "timestamp": entry["timestamp"],
                "agent": entry["agent"],
                "action": entry["action"],
                "details": entry["details"]
            }
            computed_hash = hashlib.sha256(json.dumps(check_payload, sort_keys=True).encode("utf-8")).hexdigest()
            if entry["hash"] != computed_hash:
                return False
            prev = entry["hash"]
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_header": self.case_header.model_dump(),
            "guardrail_report": self.guardrail_report.model_dump() if self.guardrail_report else None,
            "extracted_case": self.extracted_case.model_dump() if self.extracted_case else None,
            "reconciliation_result": self.reconciliation_result.model_dump() if self.reconciliation_result else None,
            "risk_score": self.risk_score.model_dump() if self.risk_score else None,
            "verification_result": self.verification_result.model_dump() if self.verification_result else None,
            "provenance": [p.model_dump() for p in self.provenance],
            "usage": [u.model_dump() for u in self.usage],
            "final_report": self.final_report.model_dump() if self.final_report else None,
            "audit_log_length": len(self.audit_log)
        }

