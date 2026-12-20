"""
Provenance Tracker for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 5.4, FR-37, and 12.6.
Attaches provenance records to every discrepancy flag with SHA-256 tamper-evident chaining.
"""

import hashlib
import datetime
from typing import List, Dict, Any, Optional
from financial_invoice_mas.models.pydantic_models import ProvenanceRecord


class ProvenanceTracker:
    def __init__(self, trace_id: str):
        self.trace_id = trace_id
        self.records: List[ProvenanceRecord] = []
        self._last_hash = "0000000000000000000000000000000000000000000000000000000000000000"

    def create_flag_provenance(
        self,
        flag_id: str,
        source_documents: List[str],
        line_numbers: List[int],
        chunk_ids: List[str],
        tool_call_ids: List[str],
        model: str = "gemini-2.5-flash",
        prompt_version: str = "v1.0-cot"
    ) -> ProvenanceRecord:
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        raw_to_hash = f"{flag_id}:{self.trace_id}:{','.join(source_documents)}:{','.join(map(str, line_numbers))}:{','.join(chunk_ids)}:{timestamp}:{self._last_hash}"
        record_hash = hashlib.sha256(raw_to_hash.encode("utf-8")).hexdigest()

        record = ProvenanceRecord(
            flag_id=flag_id,
            trace_id=self.trace_id,
            source_documents=source_documents,
            line_numbers=line_numbers,
            chunk_ids=chunk_ids,
            tool_call_ids=tool_call_ids,
            model=model,
            prompt_version=prompt_version,
            timestamp=timestamp,
            prev_hash=self._last_hash,
            hash=record_hash
        )

        self._last_hash = record_hash
        self.records.append(record)
        return record

