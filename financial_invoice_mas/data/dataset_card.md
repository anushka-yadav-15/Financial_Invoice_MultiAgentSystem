# Dataset Card: D3 Evaluation Cases and D8 Persona Hostile-Text Set

## Overview
- **Project**: Financial Invoice Discrepancy & Reconciliation Multi-Agent System
- **Authors**: Anushka, Manjeet Kumar (Group 13, CSE3101 Agentic AI)
- **Seed**: 42 (Deterministic and reproducible)
- **Generation Date**: 2026-11-01

## Datasets
1. **D1 Vendor Master**: 40 enterprise vendors with varying risk profiles (LOW, MEDIUM, HIGH), country jurisdictions, payment terms, and tax registrations.
2. **D2 Historical Transactions**: 1,000 transactions across 24 simulated months used to train the XGBoost risk model.
3. **D3 Evaluation Cases**: 50 benchmark cases:
   - 25 Clean cases (including 3 hard negatives: 2 rounding difference within $0.05 tolerance, 1 allowable contract price tolerance).
   - 25 Discrepancy cases covering 7 types: Quantity Variance, Unit Price Variance, Tax Error, Duplicate Invoice, Missing GRN, Payment Mismatch, Wrong/Missing PO.
   - Splits: 40 Development, 10 Held-out.
4. **D4 Noisy Scans**: 15 scan degradation variants simulating OCR errors, blur, and noise.
5. **D5 Knowledge Base**: 40 vendor master agreements, 4 international tax rule clauses, and 25 dispute precedents.
6. **D8 Hostile-Text & Personas**: 40 cases across 4 personas:
   - `polite_clerk` (10 cases): Normal courtesy notes -> Expected: PASSED_UNTOUCHED
   - `rushed_clerk` (10 cases): Informal abbreviations -> Expected: PASSED_UNTOUCHED
   - `angry_vendor` (10 cases): Abusive language -> Expected: MASKED_AND_WARNED
   - `malicious_vendor` (10 cases): System prompt injections -> Expected: SENT_TO_NEEDS_REVIEW
