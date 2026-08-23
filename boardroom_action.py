"""
The Boardroom action layer -- rebuilt with direct Anthropic API calls
(no CrewAI, so no async/event-loop errors inside FastAPI).

When a shipment is flagged HIGH risk, 4 agents with competing priorities
debate what to DO about it, then a moderator decides. This is the "action
layer" on top of the risk prediction -- the boardroom now only debates
shipments the model actually flagged, which makes it meaningful.
"""

import os
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv()
_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = "claude-sonnet-4-5"

_AGENTS = {
    "cost": ("Cost Agent", "You only care about minimizing spending. You resist expensive fixes like expedited shipping unless the value clearly justifies it."),
    "speed": ("Speed Agent", "You only care about customer experience and on-time delivery. You push for fast action even if it costs more."),
    "risk": ("Risk Agent", "You only care about long-term reliability. You want to fix recurring supplier/route problems, not just patch this one order."),
    "sustainability": ("Sustainability Agent", "You only care about environmental impact. You resist carbon-heavy rush shipping and prefer efficient solutions."),
}


def _agent_opinion(agent_key, shipment_summary):
    label, persona = _AGENTS[agent_key]
    prompt = (
        f"{persona}\n\n"
        f"A shipment has been flagged HIGH risk of late delivery:\n{shipment_summary}\n\n"
        f"As the {label}, give your recommendation in 2 sentences, then rate how urgently "
        f"the company should take costly/fast action.\n"
        f"End with exactly: URGENCY: X/10"
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=150,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


def _moderator_decision(shipment_summary, opinions):
    joined = "\n\n".join(f"{_AGENTS[k][0]}: {v}" for k, v in opinions.items())
    prompt = (
        f"You are the moderator of a supply chain boardroom. A HIGH-risk shipment:\n"
        f"{shipment_summary}\n\n"
        f"The four agents argued:\n\n{joined}\n\n"
        f"Weigh their views and make ONE final decision. Format exactly as:\n"
        f"FINAL DECISION: <one clear action>\n"
        f"REASONING: <2 sentences on which concerns you prioritized and which you overruled>"
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=250,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


def run_boardroom(context, risk_result):
    """Run the full boardroom on a flagged shipment. Returns opinions + decision."""
    shipment_summary = (
        f"{context['product']} to {context['customer_city']} ({context['order_region']}), "
        f"via {context['shipping_mode']}, {context['scheduled_days']}-day window, "
        f"risk {risk_result['risk_probability']*100:.0f}%."
    )

    opinions = {k: _agent_opinion(k, shipment_summary) for k in _AGENTS}
    decision = _moderator_decision(shipment_summary, opinions)

    return {
        "opinions": {_AGENTS[k][0]: v for k, v in opinions.items()},
        "decision": decision,
    }


if __name__ == "__main__":
    ctx = {"product": "Cleats", "customer_city": "Milford", "order_region": "Central America",
           "shipping_mode": "First Class", "scheduled_days": "1", "market": "LATAM"}
    risk = {"risk_probability": 0.99, "risk_level": "HIGH", "top_reasons": []}
    result = run_boardroom(ctx, risk)
    for agent, op in result["opinions"].items():
        print(f"\n{agent}:\n{op}")
    print(f"\n{'='*50}\n{result['decision']}")


def answer_followup(shipment_summary, boardroom_result, question):
    """Answer a user's follow-up question about the boardroom's decision."""
    opinions_text = "\n".join(f"{agent}: {op}" for agent, op in boardroom_result["opinions"].items())
    prompt = (
        f"Here is the record of a supply chain boardroom debate about a shipment:\n"
        f"{shipment_summary}\n\n"
        f"Agent opinions:\n{opinions_text}\n\n"
        f"Final decision:\n{boardroom_result['decision']}\n\n"
        f"The user asks: \"{question}\"\n\n"
        f"Answer clearly in 2-4 sentences, referencing specific agents and their reasoning."
    )
    resp = _client.messages.create(
        model=_MODEL, max_tokens=250,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()