"""
The agentic layer for the Early-Warning System.

Two agents sit on top of the risk model:
  1. Explanation Agent -- turns a cold risk score into a plain-language "why"
  2. Action Agent      -- recommends what the manager should do about it

Both use the Anthropic API directly (simpler + more reliable inside Streamlit
than CrewAI's async engine, which caused the event-loop errors before).
"""

import os
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv()
_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = "claude-sonnet-4-5"


def _readable_reasons(reasons):
    """Turn raw feature names into cleaner phrases for the prompt."""
    cleaned = []
    for r in reasons:
        r = r.replace("Shipping Mode_", "shipping mode: ")
        r = r.replace("Order Region_", "region: ")
        r = r.replace("Market_", "market: ")
        r = r.replace("Category Name_", "product: ")
        r = r.replace("Type_", "transaction type: ")
        r = r.replace("Days for shipment (scheduled)", "scheduled delivery window")
        cleaned.append(r)
    return ", ".join(cleaned)


def explain_risk(context, risk_result):
    """Generate a plain-language explanation of why a shipment is risky."""
    prompt = (
        f"You are a supply chain risk analyst. A machine learning model flagged this "
        f"shipment with a late-delivery risk of {risk_result['risk_probability']*100:.0f}% "
        f"({risk_result['risk_level']} risk).\n\n"
        f"Shipment details:\n"
        f"- Product: {context['product']}\n"
        f"- Destination: {context['customer_city']} ({context['order_region']})\n"
        f"- Shipping mode: {context['shipping_mode']}\n"
        f"- Scheduled delivery window: {context['scheduled_days']} days\n"
        f"- Market: {context['market']}\n\n"
        f"The model's top risk factors were: {_readable_reasons(risk_result['top_reasons'])}\n\n"
        f"In 2-3 plain-English sentences, explain to a supply chain manager WHY this "
        f"shipment is at this risk level. Be specific and practical. Do not repeat the "
        f"percentage; explain the underlying reasons."
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=250,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


def recommend_action(context, risk_result, explanation):
    """Recommend a concrete action based on the risk + explanation."""
    prompt = (
        f"You are a supply chain operations advisor. A shipment has been flagged as "
        f"{risk_result['risk_level']} risk ({risk_result['risk_probability']*100:.0f}% "
        f"chance of late delivery).\n\n"
        f"Shipment: {context['product']} to {context['customer_city']} "
        f"({context['order_region']}) via {context['shipping_mode']}, "
        f"{context['scheduled_days']}-day window.\n\n"
        f"Risk explanation: {explanation}\n\n"
        f"Recommend ONE clear, specific action the manager should take. "
        f"Format exactly as:\n"
        f"ACTION: <one concrete action in a few words>\n"
        f"WHY: <1-2 sentences justifying it>"
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


if __name__ == "__main__":
    # Quick standalone test using the prediction function
    import pandas as pd
    from predict_risk import score_frame, get_shipment_context

    df = pd.read_csv("data/dataco_supply_chain.csv", encoding="latin-1")
    sample = df[df["Shipping Mode"] == "First Class"].sample(1, random_state=3)
    result = score_frame(sample)[0]
    context = get_shipment_context(sample.iloc[0])

    print("SHIPMENT:", context)
    print("RISK:", result)
    print("\n--- EXPLANATION ---")
    explanation = explain_risk(context, result)
    print(explanation)
    print("\n--- RECOMMENDED ACTION ---")
    print(recommend_action(context, result, explanation))
