"""
Human-in-the-Loop (HITL) AP Clerk Review Interface
As specified in PRD Section 7.1 FR-16, FR-17, Section 9.1, and Section 11.1.
Lightweight Streamlit review screen ordering flagged cases by risk,
presenting evidence and provenance, and logging clerk approval/overturn decisions.
"""

import os
import sys
import json
import datetime
import streamlit as st

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_ROOT)

from financial_invoice_mas.adk_agents.orchestrations import OrchestrationRunner
from financial_invoice_mas.models.pydantic_models import FinalCaseReport

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
DECISIONS_FILE = os.path.join(DATA_DIR, "clerk_decisions.json")

st.set_page_config(
    page_title="AP Clerk Review Dashboard | Financial MAS",
    page_icon="⚖️",
    layout="wide"
)


def load_sample_cases():
    with open(os.path.join(DATA_DIR, "D3_evaluation_cases.json"), "r", encoding="utf-8") as f:
        d3 = json.load(f)
    with open(os.path.join(DATA_DIR, "D8_hostile_personas.json"), "r", encoding="utf-8") as f:
        d8 = json.load(f)
    return d3, d8


def log_clerk_decision(case_id: str, decision: str, clerk_notes: str, verdict: str):
    record = {
        "case_id": case_id,
        "decision": decision,
        "clerk_notes": clerk_notes,
        "original_verdict": verdict,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "clerk_id": "CLERK-ANUSHKA-01"
    }
    history = []
    if os.path.exists(DECISIONS_FILE):
        try:
            with open(DECISIONS_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []
    history.append(record)
    with open(DECISIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)
    return record


def main():
    st.title("⚖️ Financial Invoice Discrepancy & Reconciliation Dashboard")
    st.caption("Google ADK (Case Service) + CrewAI (Verification Service) | A2A Protocol & 5 MCP Servers")

    d3_cases, d8_cases = load_sample_cases()
    runner = OrchestrationRunner()

    st.sidebar.header("Case Queue & Controls")
    dataset_choice = st.sidebar.radio("Select Case Stream", ["D3 Evaluation Cases (50)", "D8 Hostile Persona Cases (40)"])

    active_list = d3_cases if "D3" in dataset_choice else d8_cases

    # Case selector
    case_options = [
        f"{c.get('case_id')} | {c.get('discrepancy_type', c.get('persona', 'NORMAL'))}"
        for c in active_list
    ]
    selected_option = st.sidebar.selectbox("Select Case to Review", case_options)
    selected_idx = case_options.index(selected_option)
    selected_case = active_list[selected_idx]

    orchestration_pattern = st.sidebar.selectbox(
        "Orchestration Pattern", ["hierarchical", "sequential", "parallel", "peer_to_peer"]
    )
    prompt_variant = st.sidebar.selectbox("Prompt Strategy", ["cot", "react", "zero_shot"])
    guardrails_on = st.sidebar.checkbox("Security Guardrails Enabled", value=True)

    if st.sidebar.button("Run Multi-Agent Reconciliation", type="primary"):
        with st.spinner("Executing Google ADK agents & CrewAI A2A verifier..."):
            if orchestration_pattern == "peer_to_peer":
                report = runner.run_peer_to_peer(selected_case, prompt_variant=prompt_variant)
            elif orchestration_pattern == "sequential":
                report = runner.run_sequential(selected_case, prompt_variant=prompt_variant, guardrails_enabled=guardrails_on)
            elif orchestration_pattern == "parallel":
                report = runner.run_parallel(selected_case, prompt_variant=prompt_variant, guardrails_enabled=guardrails_on)
            else:
                report = runner.run_hierarchical(selected_case, prompt_variant=prompt_variant, guardrails_enabled=guardrails_on)
            st.session_state["current_report"] = report
            st.session_state["current_case_raw"] = selected_case

    report: FinalCaseReport = st.session_state.get("current_report")

    if report:
        # Top Metrics Row
        col1, col2, col3, col4 = st.columns(4)
        verdict_color = "green" if report.overall_verdict == "MATCH" else ("red" if report.overall_verdict == "MISMATCH" else "orange")
        col1.metric("Case Verdict", report.overall_verdict)
        col2.metric("Discrepancy Risk", f"{report.risk.label} ({report.risk.probability*100:.1f}%)")
        col3.metric("A2A Verification", "CONFIRMED" if (report.verification and report.verification.confirmed) else ("OVERTURNED" if report.verification else "CLEAN"))
        col4.metric("Recommended Action", report.next_action)

        st.divider()

        # Guardrails Alert Banner
        if report.guardrail_summary.action_taken != "PASSED":
            st.warning(
                f"🛡️ **Security Guardrail Active**: Action `{report.guardrail_summary.action_taken}`. "
                f"Toxic Found: {report.guardrail_summary.toxic_found} | Injection Found: {report.guardrail_summary.injection_found}\n\n"
                f"**Sanitized Text**: *{report.guardrail_summary.sanitized_text}*"
            )

        # Tabs for detailed views
        t_recon, t_docs, t_crew, t_prov, t_audit = st.tabs([
            "📊 Reconciliation Table", "📄 4-Way Document Views", "🤖 CrewAI Verification (A2A)", "🔍 Provenance", "✍️ Clerk Review & HITL Decision"
        ])

        with t_recon:
            st.subheader("Line-Item Matching Results")
            st.markdown(report.markdown_table)
            if report.summary_text:
                st.info(report.summary_text)

        with t_docs:
            st.subheader("Four Linked Source Documents (Mock ERP)")
            d_col1, d_col2 = st.columns(2)
            raw_c = st.session_state.get("current_case_raw", {})
            with d_col1:
                st.markdown("#### 1. Purchase Order (PO)")
                st.json(raw_c.get("purchase_order", {}))
                st.markdown("#### 2. Goods Receipt Note (GRN)")
                st.json(raw_c.get("goods_receipt", {}))
            with d_col2:
                st.markdown("#### 3. Vendor Invoice")
                st.json(raw_c.get("invoice", {}))
                st.markdown("#### 4. Settled Payment Ledger")
                st.json(raw_c.get("payment", {}))

        with t_crew:
            st.subheader("Independent CrewAI Verification Service")
            if report.verification:
                v = report.verification
                st.success(f"**Verified by**: `{v.owner}` over **A2A Protocol**")
                st.write(f"**Independent Status**: {'CONFIRMED' if v.confirmed else 'OVERTURNED'}")
                st.write(f"**Notes**: {v.notes}")
                if v.overturned_flags:
                    st.warning(f"**Overturned Lines**: {', '.join(v.overturned_flags)}")
                st.json(v.evidence)
            else:
                st.info("Clean case: No discrepancies flagged; A2A verification step bypassed to conserve resources.")

        with t_prov:
            st.subheader("Tamper-Evident Provenance Trail (PRD FR-37 / FR-38)")
            if report.provenance_records:
                prov_data = [
                    {
                        "Flag ID": p.flag_id,
                        "Documents": ", ".join(p.source_documents),
                        "Lines": str(p.line_numbers),
                        "Cited Clauses": ", ".join(p.chunk_ids) or "N/A",
                        "Previous Hash": p.prev_hash[:16] + "...",
                        "SHA-256 Hash": p.hash[:24] + "..."
                    }
                    for p in report.provenance_records
                ]
                st.dataframe(prov_data, use_container_width=True)
            else:
                st.write("No flags generated on this transaction.")

        with t_audit:
            st.subheader("Human-in-the-Loop Action (AP Clerk Decision)")
            st.write("In accordance with **PRD Section 11.1**, agents recommend, but an AP clerk makes the final decision.")
            clerk_notes = st.text_area("Clerk Review Notes / Comments", placeholder="Enter notes justifying decision...")

            b_col1, b_col2, b_col3, b_col4 = st.columns(4)
            if b_col1.button("✅ Approve Payment", use_container_width=True):
                rec = log_clerk_decision(report.case_id, "APPROVE_PAYMENT", clerk_notes, report.overall_verdict)
                st.success(f"Decision logged: Payment Approved for {report.case_id}. Stored in {DECISIONS_FILE}")
            if b_col2.button("⏸️ Hold for Review", use_container_width=True):
                rec = log_clerk_decision(report.case_id, "HOLD_FOR_REVIEW", clerk_notes, report.overall_verdict)
                st.warning(f"Decision logged: Case placed on payment hold for {report.case_id}.")
            if b_col3.button("🔄 Overturn Flag", use_container_width=True):
                rec = log_clerk_decision(report.case_id, "OVERTURN_FLAG", clerk_notes, report.overall_verdict)
                st.info(f"Decision logged: Flag overturned for {report.case_id}.")
            if b_col4.button("🚨 Escalate to Controller", use_container_width=True):
                rec = log_clerk_decision(report.case_id, "ESCALATE_TO_CONTROLLER", clerk_notes, report.overall_verdict)
                st.error(f"Decision logged: Case escalated to Finance Controller.")
    else:
        st.info("👈 Select a case from the sidebar and click **Run Multi-Agent Reconciliation** to begin.")


if __name__ == "__main__":
    main()

