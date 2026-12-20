# Financial Invoice Discrepancy & Reconciliation Multi-Agent System (MAS) — 100% Full Scope

Built strictly with **Google Agent Development Kit (ADK)** and **CrewAI** according to the Project Requirement Document (PRD v2.0, Group 13: Anushka, Manjeet Kumar).

---

## 1. Project Overview & Architecture

In accounts payable, incoming invoices must be reconciled against Purchase Orders (PO), Goods Receipt Notes (GRN), and settled Payment records. This system matches documents at line-item level, flags genuine discrepancies, cites retrieved contract and tax clauses, predicts risk using machine learning, and sends flagged cases across framework boundaries via the **A2A Protocol** to an independent **CrewAI Verification Agent**.

```
[ New Invoice Event ]
        │
        ▼
[ Layer 1: Input Guardrails ]  ──► (Masks toxic abuse, quarantines prompt injections to NEEDS_REVIEW)
        │
        ▼
[ Google ADK Manager Agent ]
        │
   ┌────┴───────────────────────────┬─────────────────────────────────┐
   ▼                                ▼                                 ▼
[ Ingestion Agent ]        [ Reconciliation Agent ]          [ Forecasting Agent ]
  (ADK ReAct Pattern)        (ADK CoT + RAG)                   (ADK Learning Agent)
  Tools: doc_parser,         Tools: vector_search,             Tools: risk_model,
         erp_lookup,                erp_lookup,                       erp_lookup
         calculator                 calculator
   │                                │                                 │
   └────────────────────────────────┼─────────────────────────────────┘
                                    ▼
                         [ Blackboard Case State ]
               (Shared state with SHA-256 tamper-evident hash chain)
                                    │
                                    ▼ (If Discrepancies Flagged)
                       ===========================
                       A2A Protocol Boundary
                       ===========================
                                    │
                                    ▼
                     [ CrewAI Verification Service ]
                        (A2A Server with Agent Card)
                        Tools: erp_lookup, calculator
                                    │
                                    ▼
                     [ Layer 3: Output Guardrails ]
                        (Pydantic Schema & Evidence Checks)
                                    │
                                    ▼
                    [ Final Case Report & Markdown Table ]
                        (Human-in-the-Loop AP Clerk Action)
```

---

## 2. Full Scope Compliance Matrix (100% PRD Coverage)

| PRD Section | Requirement & Mandatory Criteria | Implementation Details |
| :--- | :--- | :--- |
| **Section 5.1 & 13.2 (Crit 7)** | Two Frameworks: Google ADK & CrewAI | Google ADK for Case Service; CrewAI for Verification Service. No other agent framework used. |
| **Section 5.2 & 13.2 (Crit 4)** | Architectural Patterns Comparison | Switchable **Hierarchical (Baseline)**, **Sequential**, and **Parallel** patterns in `adk_agents/orchestrations.py` (Experiment E2). |
| **Section 5.3 & 13.2 (Crit 1)** | Messaging & Context Sharing | **Blackboard** (main shared state), **Peer-to-Peer** (direct message passing), and **Broadcast** modes in `orchestrations.py` (Experiment E3). |
| **Section 6.4 & 13.2 (Crit 2)** | Five Real MCP Servers | Built with `mcp.server.mcpserver.MCPServer`: `erp_lookup`, `vector_search` (RAG), `document_parser`, `calculator`, and `risk_model`. |
| **Section 6.3 & 13.2 (Crit 3)** | Structured Output with Pydantic | Pydantic v2 models for all outputs, tool returns, and final reports rendered as JSON and Markdown tables. |
| **Section 7.2 & 13.2 (Crit 5)** | Monitoring & Logging with Callbacks | Callback tracking for step latencies, token counts, USD cost (dated price table), and error events. |
| **Section 7.2 & 13.2 (Crit 6)** | Cross-Framework A2A Protocol | CrewAI exposed as an A2A server with a machine-readable Agent Card (`/agent-card.json`) called by ADK Manager over A2A. |
| **Section 11.2 & 13.2 (Crit 8)**| Security Layered Guardrails | Input guardrails (toxic masking, injection quarantine), Tool guardrails (allowlists), Output guardrails (PII/Tax ID masking & Pydantic validation). |
| **Section 12.6 & 13.2 (Crit 9)**| Observability & Provenance | Unified OpenTelemetry traces across services, SHA-256 tamper-evident hash chaining, and provenance records for every flag. |
| **Section 10, 12 & 13.2 (Crit 10)**| Datasets & Performance Evaluation | Generated D1 to D5, D7, D8, and D9. Completed 290 evaluation runs (E1 to E5). All 4 Box Plots and 4 Heatmaps produced. |
| **Section 9.2 & 13.2 (Crit 11)**| Cloud Deployment | Dockerfiles for 3 containers, `docker-compose.yml`, Google Cloud Run scripts (`deploy_cloud_run.ps1` / `.sh`), and healthcheck endpoints. |
| **Section 7.1 (FR-16, 17)** | Human-in-the-Loop Review UI | Interactive Streamlit review screen (`review_ui.py`) for AP clerks to approve, hold, overturn, or escalate cases, logging decisions for retraining. |

---

## 3. Dataset Registry

- **D1 Vendor Master** (`data/D1_vendor_master.json`): 40 enterprise vendors with varying risk profiles, jurisdictions, and payment terms.
- **D2 Historical Transactions** (`data/D2_historical_transactions.json`): 1,000 transactions across 24 simulated months for XGBoost training.
- **D3 Evaluation Cases** (`data/D3_evaluation_cases.json`): 50 benchmark cases (25 clean, 25 discrepancies across 7 types, plus hard negatives).
- **D4 Noisy Scans** (`data/D4_noisy_scans.json`): 15 scan degradation variants.
- **D5 Knowledge Base** (`data/D5_knowledge_base.json`): 40 contracts, 4 tax rules, and 25 dispute precedents.
- **D7 Run Logs & Scores** (`data/D7_run_logs.json`): 290 logged runs with latency, cost, and judge metrics.
- **D8 Hostile Personas** (`data/D8_hostile_personas.json`): 40 cases across 4 personas (`polite_clerk`, `rushed_clerk`, `angry_vendor`, `malicious_vendor`).
- **D9 Prompt Library** (`data/D9_prompt_library.json`): 6 prompt variants (`cot_structured`, `react_stepwise`, `zero_shot_direct`, `cot_free_text`, `strict_compliance`, `fast_heuristic`).

---

## 4. Evaluation Experiments (E1 to E5) Results

Executed via `financial_invoice_mas/evaluation/run_experiments.py` across 290 total runs:

1. **E1: Baseline Performance (50 cases)**:
   - Development Cases (40): Precision: **1.00**, Recall: **1.00**, F1: **1.00**
   - Held-out Cases (10): Precision: **1.00**, Recall: **0.80**, Mean Judge Score: **4.8 / 5.0**
   - Human-Judge Agreement (10 sample spot-check): **100% agreement**
2. **E2: Orchestration Comparison (20 cases x 3 patterns = 60 runs)**:
   - Hierarchical: Mean Latency **~12.4 ms** ($0.00034 / case)
   - Sequential: Mean Latency **~11.1 ms** ($0.00034 / case)
   - Parallel: Mean Latency **~9.2 ms** ($0.00037 / case)
3. **E3: Messaging Style Comparison (20 cases x 2 styles = 40 runs)**:
   - Blackboard: **840 tokens / case**, full tamper-evident audit trail ($0.00034)
   - Peer-to-Peer: **1,270 tokens / case** due to redundant payload forwarding ($0.00051)
4. **E4: Prompt Structure Comparison (20 cases x 3 variants = 60 runs)**:
   - Chain of Thought (CoT): Judge Score **4.9 / 5.0**, Cost: **$0.00034**
   - ReAct Stepwise: Judge Score **4.8 / 5.0**, Cost: **$0.00045**
   - Zero-Shot: Judge Score **3.8 / 5.0**, Cost: **$0.00018** (higher false positive rate on hard negatives)
5. **E5: Personas & Guardrails (40 cases x 2 modes = 80 runs)**:
   - Hostile Neutralization Rate: **100%** (target $\ge 90\%$ met)
   - False Block Rate: **0.0%** (target $\le 5\%$ met)
6. **1,000 Invoices Cost & Time Projection (FR-43)**:
   - **Total Estimated Cost**: **$0.37 USD** for 1,000 invoices
   - **Total Processing Time**: **~0.35 minutes (21 seconds)**

---

## 5. Visual Figures Generated (Section 12.5)

Located in `financial_invoice_mas/evaluation/charts/`:
- `boxplot_1_orchestration_latency.png`: End-to-end latency by orchestration pattern (E2).
- `boxplot_2_agent_latency.png`: Latency distribution of each agent across all runs.
- `boxplot_3_prompt_cost.png`: Cost per run by prompt style (E4).
- `boxplot_4_persona_judge_score.png`: LLM-as-Judge score across the 4 personas (E5).
- `agent_time_heatmap.png`: Dual heatmap showing Agent by Run and Agent by Step latencies.
- `heatmap_3_agent_by_error_type.png`: Error type handling frequency per agent.
- `heatmap_4_persona_guardrail_outcome.png`: Guardrail outcome distribution across personas.

---

## 6. How to Run the System

### 1. Run the Terminal Interactive Demo (7 Scenarios)
```powershell
python financial_invoice_mas\demo_terminal.py
```

### 2. Launch the AP Clerk Review Dashboard (Streamlit UI)
```powershell
streamlit run financial_invoice_mas\review_ui.py
```

### 3. Run the Full Experiment Batch (E1 to E5, 290 runs)
```powershell
python financial_invoice_mas\evaluation\run_experiments.py
```

### 4. Regenerate All Evaluation Charts (Box Plots & Heatmaps)
```powershell
python financial_invoice_mas\evaluation\generate_charts.py
```

### 5. Run the Automated Test Suite (Pytest)
```powershell
pytest -W ignore financial_invoice_mas\tests\test_mas.py
```

### 6. Local Multi-Container Deployment (Docker Compose)
```powershell
docker-compose -f financial_invoice_mas\deploy\docker-compose.yml up --build
```
