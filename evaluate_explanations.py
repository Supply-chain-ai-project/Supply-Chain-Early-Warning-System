"""
EXPLANATION-QUALITY EVALUATION.

Targets the 'explainability gap' your paper is built on. For a small sample of
risky shipments, it:
  1. Gets the model's actual top risk factors (ground truth reasons)
  2. Gets the AI agent's plain-language explanation
  3. Uses a separate LLM call as a "judge" to score whether the explanation is
     FAITHFUL to the model's real reasons (not hallucinated) and CLEAR.

This gives you a quantitative explainability metric, not just "it looks good."

Run with: python evaluate_explanations.py
(Uses ~N*3 API calls, so keep SAMPLE_SIZE small -- default 10.)
"""

import os
import re
import pandas as pd
from dotenv import load_dotenv
from anthropic import Anthropic

from predict_risk import score_frame, get_shipment_context
from warning_agents import explain_risk, _readable_reasons

load_dotenv()
_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = "claude-sonnet-4-5"

SAMPLE_SIZE = 10  # keep small to control API cost


def judge_explanation(context, risk_result, explanation):
    """Use an LLM as a judge to score faithfulness + clarity, 1-5 each."""
    real_reasons = _readable_reasons(risk_result["top_reasons"])
    prompt = (
        f"You are evaluating the quality of an AI-generated explanation for a supply "
        f"chain risk prediction.\n\n"
        f"The prediction model's ACTUAL top risk factors were:\n{real_reasons}\n\n"
        f"The AI explanation given to the manager was:\n\"{explanation}\"\n\n"
        f"Score the explanation on two things, each from 1 to 5:\n"
        f"FAITHFULNESS: Does the explanation reflect the model's actual risk factors "
        f"above, without inventing unrelated reasons? (5 = fully faithful, 1 = hallucinated)\n"
        f"CLARITY: Would a non-technical supply chain manager easily understand it? "
        f"(5 = very clear, 1 = confusing)\n\n"
        f"Respond EXACTLY in this format:\n"
        f"FAITHFULNESS: X\n"
        f"CLARITY: Y"
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=60,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.content[0].text
    faith = re.search(r"FAITHFULNESS:\s*(\d)", text)
    clar = re.search(r"CLARITY:\s*(\d)", text)
    return (
        int(faith.group(1)) if faith else None,
        int(clar.group(1)) if clar else None,
    )


if __name__ == "__main__":
    df = pd.read_csv("data/dataco_supply_chain.csv", encoding="latin-1")

    # Sample risky shipments (mix of modes so explanations vary)
    risky = df[df["Shipping Mode"].isin(["First Class", "Second Class"])].sample(
        SAMPLE_SIZE, random_state=7
    ).reset_index(drop=True)

    results = score_frame(risky)

    faith_scores, clar_scores = [], []
    print(f"Evaluating {SAMPLE_SIZE} explanations...\n")

    for i in range(len(risky)):
        ctx = get_shipment_context(risky.iloc[i])
        r = results[i]
        explanation = explain_risk(ctx, r)
        faith, clar = judge_explanation(ctx, r, explanation)

        if faith: faith_scores.append(faith)
        if clar: clar_scores.append(clar)

        print(f"[{i+1}] {ctx['product']} -> {ctx['customer_city']} "
              f"({r['risk_level']}, {r['risk_probability']*100:.0f}%)")
        print(f"    Faithfulness: {faith}/5 | Clarity: {clar}/5")

    print("\n" + "=" * 55)
    print("EXPLANATION QUALITY SUMMARY")
    print("=" * 55)
    if faith_scores:
        print(f"Avg Faithfulness: {sum(faith_scores)/len(faith_scores):.2f}/5")
    if clar_scores:
        print(f"Avg Clarity:      {sum(clar_scores)/len(clar_scores):.2f}/5")
    print(f"(Based on {len(faith_scores)} scored explanations)")
