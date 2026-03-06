"""
Pipeline Orchestrator — wires all 7 agent layers together.
This is the single entry point for end-to-end scientific research automation.
"""

from langchain_anthropic import ChatAnthropic

from orchestrator.state import PipelineState
from orchestrator.callbacks import PipelineCallbackHandler
from orchestrator.agents import (
    l1_hypothesis,
    l2_architect,
    l3_simulation,
    l4_analysis,
    l5_bias_auditor,
    l6_memory,
    l7_review,
)

# ── Shared LLM for Claude-backed agents (L1, L3, L4, L5, L6, L7) ─────────────
# L2 uses Ollama (llama3) internally with a Claude fallback.
SHARED_LLM = ChatAnthropic(
    model       = "claude-sonnet-4-20250514",
    temperature = 0,
    max_tokens  = 4096,
)

MAX_RETRIES = 2   # retry from L2 if audit score < 0.4


def run_pipeline(research_question: str, verbose: bool = True) -> PipelineState:
    """
    Run all 7 layers in sequence.

    Usage:
        from orchestrator.pipeline import run_pipeline
        result = run_pipeline("Does temperature affect enzyme reaction rate?")
        print(result.review_verdict)
        print(result.pdf_path)
    """
    state     = PipelineState(research_question=research_question)
    callbacks = PipelineCallbackHandler(run_id=state.run_id, verbose=verbose)
    cb_list   = [callbacks]

    print(f"\n{'='*60}")
    print(f"  SCIENTIFIC RESEARCH AGENT PIPELINE")
    print(f"  Run ID  : {state.run_id}")
    print(f"  Question: {research_question}")
    print(f"{'='*60}\n")

    retry_count = 0
    while retry_count <= MAX_RETRIES:
        try:
            # ── L1: Hypothesis Generation ───────────────────────
            print("\n[ORCHESTRATOR] → L1: Hypothesis Agent")
            state = l1_hypothesis.run_l1(state, SHARED_LLM, cb_list)

            # ── L2: Experiment Architect ─────────────────────────
            print("\n[ORCHESTRATOR] → L2: Experiment Architect (llama3 / Claude fallback)")
            state = l2_architect.run_l2(state, cb_list)

            # ── L3: Simulation ───────────────────────────────────
            print("\n[ORCHESTRATOR] → L3: Simulation Agent")
            state = l3_simulation.run_l3(state, SHARED_LLM, cb_list)

            # ── L4: Analysis ─────────────────────────────────────
            print("\n[ORCHESTRATOR] → L4: Analysis Agent")
            state = l4_analysis.run_l4(state, SHARED_LLM, cb_list)

            # ── L5: Bias & Robustness Audit ──────────────────────
            print("\n[ORCHESTRATOR] → L5: Bias & Robustness Auditor")
            state = l5_bias_auditor.run_l5(state, SHARED_LLM, cb_list)

            # ── Retry if audit score too low ─────────────────────
            if state.retry_required and retry_count < MAX_RETRIES:
                retry_count += 1
                print(f"\n[ORCHESTRATOR] ⚠ Audit score {state.audit_score:.2f} < 0.4 — Retry {retry_count}/{MAX_RETRIES}")
                print("[ORCHESTRATOR] ↩ Re-running from L2 with audit feedback...")
                state.procedure["audit_feedback"] = state.audit_report.get("recommendations", [])
                state.retry_required = False
                continue

            # ── L6: Memory & Knowledge ───────────────────────────
            print("\n[ORCHESTRATOR] → L6: Memory & Knowledge Agent")
            state = l6_memory.run_l6(state, SHARED_LLM, cb_list)

            # ── L7: Review & Evaluation ──────────────────────────
            print("\n[ORCHESTRATOR] → L7: Review & Evaluation Agent")
            state = l7_review.run_l7(state, SHARED_LLM, cb_list)

            break  # success

        except Exception as e:
            print(f"\n[ORCHESTRATOR] ❌ Pipeline error: {e}")
            state.status = "failed"
            state.pipeline_log.append(f"[ERROR] {str(e)}")
            break

    print(f"\n{'='*60}")
    print(f"  PIPELINE COMPLETE")
    print(f"  Status   : {state.status}")
    print(f"  Verdict  : {state.review_verdict.get('verdict', '?')}")
    print(f"  Score    : {state.review_verdict.get('overall_score', '?')}/10")
    print(f"  PDF      : {state.pdf_path}")
    print(f"  Animation: {state.html_animation_path}")
    print(f"{'='*60}\n")
    return state
