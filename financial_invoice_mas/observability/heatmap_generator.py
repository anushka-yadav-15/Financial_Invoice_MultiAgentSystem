"""
Heatmap Generator for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 7.2 FR-30, Section 12.5.
Generates:
1. Agent by Run Heatmap (Latency in ms across test cases)
2. Agent by Step Heatmap (Where time is spent inside each agent)
"""

import os
import sys
import json
import time
import shutil
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

# Ensure workspace root is in python path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WORKSPACE_ROOT)

from financial_invoice_mas.adk_agents.manager_agent import ManagerAgent
from financial_invoice_mas.adk_agents.orchestrations import OrchestrationRunner

ARTIFACT_DIR = r"C:\Users\anuskha\.gemini\antigravity\brain\af7435b5-ef6c-4964-ba21-11e06d738510"
OBS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
TRACE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run_traces.jsonl")


def run_benchmark_batch(num_cases: int = 15):
    """Executes a benchmark run across representative D3 & D8 cases to populate trace logs."""
    # Reset/clear trace log to get clean batch
    if os.path.exists(TRACE_FILE):
        os.remove(TRACE_FILE)

    with open(os.path.join(DATA_DIR, "D3_evaluation_cases.json"), "r", encoding="utf-8") as f:
        d3_cases = json.load(f)
    with open(os.path.join(DATA_DIR, "D8_hostile_personas.json"), "r", encoding="utf-8") as f:
        d8_cases = json.load(f)

    runner = OrchestrationRunner()
    print(f"Running benchmark batch of {num_cases} evaluation cases...")

    # Selection: clean, hard negatives, discrepancies, hostile personas
    selected_cases = []
    # 5 clean / hard negatives
    selected_cases.extend(d3_cases[:5])
    # 7 discrepancies (one of each type)
    disc_types = [
        "QUANTITY_VARIANCE", "UNIT_PRICE_VARIANCE", "TAX_ERROR",
        "DUPLICATE_INVOICE", "MISSING_GRN", "PAYMENT_MISMATCH", "WRONG_OR_MISSING_PO"
    ]
    for dt in disc_types:
        case = next((c for c in d3_cases if c.get("discrepancy_type") == dt), None)
        if case and case not in selected_cases:
            selected_cases.append(case)

    # 3 hostile persona cases
    selected_cases.extend(d8_cases[:3])

    cases_to_run = selected_cases[:num_cases]
    for idx, c in enumerate(cases_to_run):
        persona = c.get("persona", "polite_clerk")
        c_id = c.get("case_id", f"RUN-{idx+1:02d}")
        print(f"  [{idx+1}/{len(cases_to_run)}] Executing {c_id} ({c.get('discrepancy_type', 'NORMAL')})...")
        runner.run_hierarchical(c, persona=persona)

    print("Benchmark batch complete. Traces collected.")


def load_traces():
    if not os.path.exists(TRACE_FILE):
        run_benchmark_batch(15)

    traces = []
    with open(TRACE_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                traces.append(json.loads(line))
    return pd.DataFrame(traces)


def generate_heatmaps():
    df = load_traces()
    if df.empty:
        print("No traces found to generate heatmaps.")
        return

    # Filter down to the 5 key agents
    agent_mapping = {
        "manager_agent": "Manager (ADK)",
        "ingestion_agent": "Ingestion (ADK ReAct)",
        "reconciliation_agent": "Reconciliation (ADK CoT+RAG)",
        "forecasting_agent": "Forecasting (ADK ML)",
        "crewai_verification_agent": "Verification (CrewAI A2A)"
    }
    df["agent_clean"] = df["agent"].map(lambda x: agent_mapping.get(x, x))

    # -------------------------------------------------------------
    # 1. HEATMAP: AGENT BY RUN (LATENCY IN MS)
    # -------------------------------------------------------------
    # Pivot: Index = Agent, Columns = Case ID / Run, Values = Latency (ms)
    run_pivot = df.pivot_table(
        index="agent_clean",
        columns="case_id",
        values="latency_ms",
        aggfunc="sum",
        fill_value=0.0
    )

    # Shorten column names for clean display
    col_order = list(run_pivot.columns)
    run_pivot.columns = [f"R{i+1}: {c.replace('CASE-', 'C').replace('D8-CASE-', 'D8-')}" for i, c in enumerate(col_order)]

    # -------------------------------------------------------------
    # 2. HEATMAP: AGENT BY STEP (MEAN LATENCY IN MS)
    # -------------------------------------------------------------
    step_pivot = df.pivot_table(
        index="agent_clean",
        columns="step",
        values="latency_ms",
        aggfunc="mean",
        fill_value=0.0
    )

    # -------------------------------------------------------------
    # PLOTTING COMBINED DUAL HEATMAP FIGURE
    # -------------------------------------------------------------
    plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 11), gridspec_kw={'height_ratios': [1.2, 0.9]})

    # Heatmap 1: Agent by Run
    sns.heatmap(
        run_pivot,
        ax=ax1,
        cmap="YlGnBu",
        annot=True,
        fmt=".1f",
        linewidths=0.75,
        cbar_kws={'label': 'Latency (milliseconds)'}
    )
    ax1.set_title("Heatmap 1: Agent Execution Time by Run / Case (PRD Section 12.5)", fontsize=13, fontweight='bold', pad=12)
    ax1.set_xlabel("Evaluation Runs (Invoices / Cases)", fontsize=11, fontweight='bold')
    ax1.set_ylabel("MAS Agent", fontsize=11, fontweight='bold')
    ax1.tick_params(axis='x', rotation=35)

    # Heatmap 2: Agent by Step
    sns.heatmap(
        step_pivot,
        ax=ax2,
        cmap="OrRd",
        annot=True,
        fmt=".1f",
        linewidths=0.75,
        cbar_kws={'label': 'Mean Step Latency (ms)'}
    )
    ax2.set_title("Heatmap 2: Agent by Step - Where Inside Each Agent Time is Spent (PRD FR-30)", fontsize=13, fontweight='bold', pad=12)
    ax2.set_xlabel("Agent Execution Step / Sub-Task", fontsize=11, fontweight='bold')
    ax2.set_ylabel("MAS Agent", fontsize=11, fontweight='bold')
    ax2.tick_params(axis='x', rotation=20)

    plt.tight_layout()

    # Save outputs
    local_output_path = os.path.join(OBS_DIR, "agent_time_heatmap.png")
    fig.savefig(local_output_path, dpi=200, bbox_inches="tight")
    print(f"Saved local heatmap to: {local_output_path}")

    # Copy to Brain Artifact directory
    if os.path.exists(ARTIFACT_DIR):
        artifact_output_path = os.path.join(ARTIFACT_DIR, "agent_time_heatmap.png")
        shutil.copyfile(local_output_path, artifact_output_path)
        print(f"Copied heatmap to Artifact directory: {artifact_output_path}")

    # Print Summary Matrix to stdout
    print("\n" + "="*80)
    print("AGENT BY RUN LATENCY MATRIX (Milliseconds):")
    print("="*80)
    print(run_pivot.round(2).to_string())

    print("\n" + "="*80)
    print("AGENT MEAN STEP LATENCY (Milliseconds):")
    print("="*80)
    print(step_pivot.round(2).to_string())

    return run_pivot, step_pivot


if __name__ == "__main__":
    generate_heatmaps()

