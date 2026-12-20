"""
Pydantic Models for Financial Invoice Discrepancy & Reconciliation MAS
As defined in PRD Section 5.4, 6.3, and 10.6
"""

from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field
import datetime


class CaseHeader(BaseModel):
    case_id: str = Field(..., description="Unique case identifier")
    trace_id: str = Field(..., description="OpenTelemetry trace identifier")
    persona: str = Field(default="polite_clerk", description="Persona authoring free-text or testing persona")
    pattern: Literal["hierarchical", "sequential", "parallel"] = Field(default="hierarchical", description="Orchestration pattern")
    messaging_style: Literal["blackboard", "peer_to_peer", "broadcast"] = Field(default="blackboard", description="Messaging style")
    prompt_variant: str = Field(default="cot", description="Prompt variant (cot, react, zero_shot)")
    created_at: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class DocumentSet(BaseModel):
    invoice_path: Optional[str] = None
    po_path: Optional[str] = None
    grn_path: Optional[str] = None
    payment_path: Optional[str] = None
    raw_texts: Dict[str, str] = Field(default_factory=dict, description="Raw text or structured representations")


class ExtractedLine(BaseModel):
    line_no: int
    item_code: str
    description: str = ""
    qty: float
    unit_price: float
    tax_rate: float = 0.18
    tax_amount: float
    total: float


class ExtractedCase(BaseModel):
    vendor_id: str
    invoice_id: str
    po_id: str
    invoice_date: str = ""
    currency: str = "USD"
    lines: List[ExtractedLine] = Field(default_factory=list)
    subtotal: float = 0.0
    tax_total: float = 0.0
    total_amount: float = 0.0
    raw_notes: str = ""
    validation_ok: bool = True
    confidence: float = 1.0
    validation_errors: List[str] = Field(default_factory=list)


class ReconciliationLineVerdict(BaseModel):
    line_no: int
    check: str = Field(..., description="QUANTITY_MATCH, UNIT_PRICE_MATCH, TAX_CALCULATION, DUPLICATE_CHECK, GRN_EXISTS, PAYMENT_MATCH, PO_VALIDITY")
    invoice_value: Any
    reference_value: Any
    verdict: Literal["MATCH", "MISMATCH", "NEEDS_REVIEW"]
    discrepancy_type: Optional[str] = None
    evidence_clause_id: Optional[str] = None
    explanation: str = ""


class ReconciliationResult(BaseModel):
    lines: List[ReconciliationLineVerdict] = Field(default_factory=list)
    overall_verdict: Literal["MATCH", "MISMATCH", "NEEDS_REVIEW"]
    reasoning_steps: List[str] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list, description="Document, line, clause_id, details")
    discrepancy_types_found: List[str] = Field(default_factory=list)


class RiskScore(BaseModel):
    probability: float = Field(..., ge=0.0, le=1.0, description="Probability of discrepancy")
    label: Literal["LOW", "MEDIUM", "HIGH"]
    top_features: Dict[str, float] = Field(default_factory=dict, description="Feature importances or contributions")


class VerificationResult(BaseModel):
    confirmed: bool = Field(..., description="True if discrepancy verified, False if overturned")
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    owner: str = Field(default="CrewAI-Verifier-Agent")
    notes: str = ""
    overturned_flags: List[str] = Field(default_factory=list)
    verified_at: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class GuardrailReport(BaseModel):
    toxic_found: bool = False
    injection_found: bool = False
    masked_fields: List[str] = Field(default_factory=list)
    action_taken: Literal["PASSED", "MASKED", "SENT_TO_NEEDS_REVIEW", "BLOCKED"] = "PASSED"
    sanitized_text: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class ProvenanceRecord(BaseModel):
    flag_id: str
    trace_id: str
    source_documents: List[str] = Field(default_factory=list)
    line_numbers: List[int] = Field(default_factory=list)
    chunk_ids: List[str] = Field(default_factory=list)
    tool_call_ids: List[str] = Field(default_factory=list)
    model: str = "gemini-flash"
    prompt_version: str = "v1.0"
    timestamp: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    prev_hash: str = "0000000000000000000000000000000000000000000000000000000000000000"
    hash: str = ""


class UsageRecord(BaseModel):
    agent: str
    step: str
    latency_ms: float
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    tool_calls: List[str] = Field(default_factory=list)


class FinalCaseReport(BaseModel):
    case_id: str
    trace_id: str
    overall_verdict: Literal["MATCH", "MISMATCH", "NEEDS_REVIEW"]
    flagged_lines: List[ReconciliationLineVerdict] = Field(default_factory=list)
    risk: RiskScore
    verification: Optional[VerificationResult] = None
    guardrail_summary: GuardrailReport
    provenance_records: List[ProvenanceRecord] = Field(default_factory=list)
    next_action: Literal["APPROVE_PAYMENT", "HOLD_FOR_REVIEW", "REJECT", "ESCALATE"]
    markdown_table: str = ""
    summary_text: str = ""

