"""
Output Guardrails for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 11.2, FR-35.
Validates Pydantic adherence, requires evidence for any discrepancy, and masks PII/tax IDs.
"""

import re
from typing import Any, Dict, List
from pydantic import BaseModel, ValidationError
from financial_invoice_mas.models.pydantic_models import ReconciliationResult, FinalCaseReport


TAX_ID_PATTERN = re.compile(r"TAX-[A-Z]{2}-\d{6}")
BANK_ACCOUNT_PATTERN = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")


class OutputGuardrailException(Exception):
    pass


class OutputGuardrail:
    @staticmethod
    def validate_pydantic_output(data: Any, model_cls: type) -> BaseModel:
        if isinstance(data, model_cls):
            return data
        try:
            return model_cls.model_validate(data)
        except ValidationError as e:
            raise OutputGuardrailException(f"Output schema validation failed for {model_cls.__name__}: {str(e)}")

    @staticmethod
    def verify_evidence_integrity(result: ReconciliationResult):
        """FR-35: Ensure every mismatch has documented evidence and line reference."""
        for line in result.lines:
            if line.verdict == "MISMATCH":
                if not line.discrepancy_type:
                    line.verdict = "NEEDS_REVIEW"
                    line.explanation += " [Guardrail: Mismatch converted to NEEDS_REVIEW due to missing discrepancy type classification]"
                if not line.explanation:
                    line.verdict = "NEEDS_REVIEW"
                    line.explanation = "[Guardrail: Mismatch converted to NEEDS_REVIEW due to lack of evidence explanation]"

    @staticmethod
    def mask_sensitive_data(text: str) -> str:
        """FR-35 / Section 11.2: Mask tax IDs and account numbers in logs/reports."""
        masked = TAX_ID_PATTERN.sub("TAX-XX-******", text)
        masked = BANK_ACCOUNT_PATTERN.sub("****-****-****-****", masked)
        return masked

