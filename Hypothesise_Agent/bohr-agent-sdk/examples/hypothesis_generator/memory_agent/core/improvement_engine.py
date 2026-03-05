"""
ImprovementEngine
=================
1. Reweights ChromaDB retrieval based on feedback scores
   → good memories are surfaced more, bad ones less.
2. Auto-generates improvement prompts for each weak layer.
3. Prunes low-quality memories below a score threshold.

Depends only on: core.feedback, core.accuracy_tracker, stdlib.
The LLM improvement plan gracefully degrades if anthropic/langchain is absent.
"""

import json
import re
from datetime import datetime

from core.feedback import (
    get_memory_avg_score,
    update_retrieval_weight,
    get_all_weights,
    _conn,
)
from core.accuracy_tracker import get_accuracy_report

PRUNE_THRESHOLD    = 0.25   # memories with avg feedback below this are candidates
MIN_FEEDBACK_COUNT = 3      # only consider items with at least this many feedbacks

# ── Retrieval weight recomputation ────────────────────────────────────────────

def recompute_retrieval_weights() -> dict:
    """
    Reads average feedback scores per memory type and recomputes
    retrieval weights using an exponential moving average.

    Formula: new_weight = 0.6 * old_weight + 0.4 * (0.2 + avg_score * 1.8)
    Maps avg_score 0→1 to weight range 0.2→2.0 smoothly.
    """
    avg_scores  = get_memory_avg_score()
    old_weights = get_all_weights()
    new_weights = {}

    memory_types = [
        "chat_history", "experiment_result", "hypothesis_procedure",
        "agent_conversation", "model_learning",
    ]

    for mtype in memory_types:
        old_w = old_weights.get(mtype, 1.0)

        if mtype in avg_scores and avg_scores[mtype]["count"] >= MIN_FEEDBACK_COUNT:
            avg_s    = avg_scores[mtype]["avg_score"]
            target_w = 0.2 + avg_s * 1.8
            new_w    = round(0.6 * old_w + 0.4 * target_w, 4)
        else:
            new_w = old_w   # not enough data — leave unchanged

        update_retrieval_weight(mtype, new_w)
        new_weights[mtype] = {"old": old_w, "new": new_w}

    return new_weights


# ── Memory pruning ─────────────────────────────────────────────────────────────

def prune_low_quality_memories(dry_run: bool = True) -> dict:
    """
    Identifies memory items with consistently low feedback scores.

    dry_run=True  → returns what WOULD be pruned (safe preview).
    dry_run=False → deletes them via chromadb_store if available.
    """
    with _conn() as db:
        rows = db.execute("""
            SELECT memory_id, memory_type, AVG(score) AS avg_score, COUNT(*) AS cnt
            FROM memory_feedback
            GROUP BY memory_id
            HAVING avg_score < ? AND cnt >= ?
        """, (PRUNE_THRESHOLD, MIN_FEEDBACK_COUNT)).fetchall()

    pruned = []
    for row in rows:
        entry = {
            "memory_id"   : row["memory_id"],
            "memory_type" : row["memory_type"],
            "avg_score"   : round(row["avg_score"], 4),
            "feedback_cnt": row["cnt"],
        }

        if not dry_run:
            try:
                from core import chromadb_store as local_db
                col = local_db._get_collection(
                    local_db.COLLECTIONS.get(row["memory_type"], row["memory_type"])
                )
                col.delete(ids=[row["memory_id"]])
                entry["status"] = "deleted"
            except ImportError:
                entry["status"] = "skipped (chromadb_store not configured)"
            except Exception as e:
                entry["status"] = f"error: {e}"
        else:
            entry["status"] = "would_delete"

        pruned.append(entry)

    return {
        "dry_run"     : dry_run,
        "pruned_count": len(pruned),
        "items"       : pruned,
    }


# ── LLM improvement plan ───────────────────────────────────────────────────────

def generate_improvement_plan(domain: str = None) -> dict:
    """
    Uses the accuracy report + feedback data to generate a concrete
    improvement plan for each weak pipeline layer via Claude.

    Gracefully returns a text plan if langchain_anthropic is not installed.
    """
    report  = get_accuracy_report(domain)
    weights = get_all_weights()
    scores  = get_memory_avg_score()

    if report.get("status") == "no_data":
        return {"plan": [], "summary": "No run data yet — run the pipeline first."}

    # Build context regardless of LLM availability
    context = (
        f"Pipeline accuracy report:\n"
        f"- Total runs: {report['total_runs']}\n"
        f"- Overall trend: {report['overall_trend'].get('direction','?')} "
        f"(slope={report['overall_trend'].get('slope', 0.0)})\n"
        f"- Weakest layer: {report.get('weakest_layer', '?')}\n"
        f"- Per-layer averages: "
        f"{json.dumps({k: v['average'] for k, v in report['metrics'].items()}, indent=2)}\n"
        f"- Memory retrieval weights: {json.dumps(weights, indent=2)}\n"
        f"- Memory feedback scores: "
        f"{json.dumps({k: v['avg_score'] for k, v in scores.items()}, indent=2)}\n"
        f"- Recommendations: {report['recommendations']}\n"
    )

    prompt = (
        context + "\n"
        "Based on this data, generate a concrete improvement plan.\n"
        "For each underperforming layer, specify EXACTLY what to change.\n"
        "Respond ONLY with valid JSON:\n"
        '{\n'
        '  "summary": "One paragraph summary of current state",\n'
        '  "priority_layers": ["layer_name"],\n'
        '  "plan": [\n'
        '    {\n'
        '      "layer": "L1_hypothesis | L2_architect | L3_simulation | '
        'L4_analysis | L5_auditor | L6_memory | L7_review",\n'
        '      "current_score": 0.0,\n'
        '      "target_score": 0.0,\n'
        '      "actions": [\n'
        '        {\n'
        '          "action": "specific action description",\n'
        '          "type": "prompt_improvement | retrieval_tuning | '
        'parameter_change | data_augmentation",\n'
        '          "expected_gain": 0.0,\n'
        '          "priority": "high | medium | low"\n'
        '        }\n'
        '      ]\n'
        '    }\n'
        '  ],\n'
        '  "memory_recommendations": [\n'
        '    {\n'
        '      "memory_type": "...",\n'
        '      "action": "increase_weight | decrease_weight | prune | augment",\n'
        '      "reason": "..."\n'
        '    }\n'
        '  ]\n'
        '}'
    )

    # Try LLM — fall back to rule-based if unavailable
    try:
        from langchain_anthropic import ChatAnthropic

        llm      = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0, max_tokens=2048, top_p=0.95)
        response = llm.invoke(prompt)
        clean    = re.sub(r"```json|```", "", response.content).strip()
        match    = re.search(r"\{.*\}", clean, re.DOTALL)
        if match:
            return json.loads(match.group())
        return {"plan": [], "summary": clean}

    except ImportError:
        # LLM not available — return rule-based recommendations
        return _rule_based_plan(report, weights, scores)
    except Exception as e:
        return {"plan": [], "summary": f"LLM plan generation failed: {e}", "error": str(e)}


def _rule_based_plan(report: dict, weights: dict, scores: dict) -> dict:
    """Fallback improvement plan when LLM is not available."""
    plan = []
    for layer, data in report.get("metrics", {}).items():
        if data["average"] < 0.65:
            plan.append({
                "layer"        : layer,
                "current_score": data["average"],
                "target_score" : min(data["average"] + 0.15, 1.0),
                "actions"      : [{
                    "action"       : f"Review and improve {layer} logic / prompts",
                    "type"         : "prompt_improvement",
                    "expected_gain": 0.10,
                    "priority"     : "high" if data["average"] < 0.5 else "medium",
                }],
            })

    mem_recs = []
    for mtype, info in scores.items():
        if info["avg_score"] < PRUNE_THRESHOLD:
            mem_recs.append({"memory_type": mtype, "action": "decrease_weight",
                             "reason": f"avg feedback={info['avg_score']:.2f}"})
        elif info["avg_score"] > 0.75:
            mem_recs.append({"memory_type": mtype, "action": "increase_weight",
                             "reason": f"avg feedback={info['avg_score']:.2f}"})

    return {
        "summary"               : (
            f"Rule-based plan (LLM unavailable). "
            f"Weakest layer: {report.get('weakest_layer', 'N/A')}. "
            f"Overall trend: {report['overall_trend'].get('direction', 'N/A')}."
        ),
        "priority_layers"       : [report.get("weakest_layer")] if report.get("weakest_layer") else [],
        "plan"                  : plan,
        "memory_recommendations": mem_recs,
    }


# ── Full improvement cycle ─────────────────────────────────────────────────────

def run_improvement_cycle(domain: str = None, prune: bool = False) -> dict:
    """
    Full improvement cycle — run after every N pipeline runs or on schedule:
      1. Recompute retrieval weights from feedback scores.
      2. Generate an improvement plan (LLM or rule-based).
      3. Optionally prune low-quality memories (dry_run unless prune=True).
    """
    print("[ImprovementEngine] Starting improvement cycle...")

    weight_updates = recompute_retrieval_weights()
    print(f"[ImprovementEngine] Weight updates: {weight_updates}")

    plan = generate_improvement_plan(domain)
    print(f"[ImprovementEngine] Plan: {len(plan.get('plan', []))} layer action(s)")

    prune_result = prune_low_quality_memories(dry_run=not prune)

    return {
        "cycle_time"      : datetime.utcnow().isoformat(),
        "weight_updates"  : weight_updates,
        "improvement_plan": plan,
        "prune_result"    : prune_result,
    }
