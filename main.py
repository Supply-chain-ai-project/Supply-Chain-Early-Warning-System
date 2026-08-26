"""
FastAPI backend for the Supply Chain Early-Warning + Action System.

Exposes the existing (tested) logic as web API endpoints:
  GET  /                -> health check
  POST /scan            -> score a batch of shipments for risk
  POST /analyze         -> for one high-risk shipment: explanation + boardroom decision

Run with:  uvicorn main:app --reload
Then open  http://localhost:8000/docs  for interactive API testing.
"""

import os
import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

# Reuse the existing, tested logic
from predict_risk import score_frame, get_shipment_context
from warning_agents import explain_risk, recommend_action

app = FastAPI(title="Supply Chain Early-Warning API")

# Allow the React frontend (on a different port) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # for development; restrict in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load the dataset once at startup
DATA_PATH = "data/dataco_supply_chain.csv"
_df = pd.read_csv(DATA_PATH, encoding="latin-1")


# ---------- request/response models ----------
class ScanRequest(BaseModel):
    n_shipments: int = 12
    seed: int = 1


class AnalyzeRequest(BaseModel):
    # the details of one shipment to analyze deeply
    product: str
    customer_city: str
    order_region: str
    shipping_mode: str
    scheduled_days: str
    market: str
    risk_probability: float
    risk_level: str
    top_reasons: list


# ---------- endpoints ----------
@app.get("/")
def health():
    return {"status": "ok", "service": "Supply Chain Early-Warning API"}


@app.post("/scan")
def scan(req: ScanRequest):
    """Score a random batch of shipments for late-delivery risk."""
    sample = _df.sample(req.n_shipments, random_state=req.seed).reset_index(drop=True)
    results = score_frame(sample)

    shipments = []
    for i in range(len(sample)):
        ctx = get_shipment_context(sample.iloc[i])
        r = results[i]
        shipments.append({
            "id": i,
            "product": str(ctx["product"]),
            "customer_city": str(ctx["customer_city"]),
            "order_region": str(ctx["order_region"]),
            "shipping_mode": str(ctx["shipping_mode"]),
            "scheduled_days": str(ctx["scheduled_days"]),
            "market": str(ctx["market"]),
            "risk_probability": r["risk_probability"],
            "risk_level": r["risk_level"],
            "top_reasons": r["top_reasons"],
        })

    # sort highest risk first
    shipments.sort(key=lambda s: s["risk_probability"], reverse=True)

    summary = {
        "scanned": len(shipments),
        "high": sum(1 for s in shipments if s["risk_level"] == "HIGH"),
        "medium": sum(1 for s in shipments if s["risk_level"] == "MEDIUM"),
        "low": sum(1 for s in shipments if s["risk_level"] == "LOW"),
    }
    return {"summary": summary, "shipments": shipments}


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    """For one shipment: generate a plain-language explanation + recommended action."""
    context = {
        "product": req.product,
        "customer_city": req.customer_city,
        "order_region": req.order_region,
        "shipping_mode": req.shipping_mode,
        "scheduled_days": req.scheduled_days,
        "market": req.market,
    }
    risk_result = {
        "risk_probability": req.risk_probability,
        "risk_level": req.risk_level,
        "top_reasons": req.top_reasons,
    }

    explanation = explain_risk(context, risk_result)
    action = recommend_action(context, risk_result, explanation)

    return {
        "explanation": explanation,
        "action": action,
    }


# ---------- Dashboard: scored order pool + filtering + pagination ----------
# Score a large sample ONCE at startup so the dashboard is fast.
_DASH_SIZE = 800  # size of the order pool shown in the dashboard

def _build_dashboard_pool():
    sample = _df.sample(min(_DASH_SIZE, len(_df)), random_state=7).reset_index(drop=True)
    results = score_frame(sample)
    pool = []
    for i in range(len(sample)):
        ctx = get_shipment_context(sample.iloc[i])
        r = results[i]
        pool.append({
            "id": i,
            "product": str(ctx["product"]),
            "customer_city": str(ctx["customer_city"]),
            "order_region": str(ctx["order_region"]),
            "shipping_mode": str(ctx["shipping_mode"]),
            "scheduled_days": str(ctx["scheduled_days"]),
            "market": str(ctx["market"]),
            "risk_probability": r["risk_probability"],
            "risk_level": r["risk_level"],
            "top_reasons": r["top_reasons"],
        })
    return pool

_DASH_POOL = _build_dashboard_pool()


class DashboardRequest(BaseModel):
    risk_levels: list = []       # e.g. ["HIGH","MEDIUM"] -- empty = all
    region: str = ""             # "" = all
    shipping_mode: str = ""      # "" = all
    search: str = ""             # free text on product/city
    live_only: bool = False      # show only orders that arrived live
    page: int = 1
    page_size: int = 15


@app.get("/dashboard_summary")
def dashboard_summary():
    """Overview stats across the whole order pool (for the landing view)."""
    total = len(_DASH_POOL)
    high = sum(1 for s in _DASH_POOL if s["risk_level"] == "HIGH")
    med = sum(1 for s in _DASH_POOL if s["risk_level"] == "MEDIUM")
    low = sum(1 for s in _DASH_POOL if s["risk_level"] == "LOW")

    # risk by region + by shipping mode (for charts)
    from collections import defaultdict
    region_high = defaultdict(lambda: [0, 0])   # region -> [high_count, total]
    mode_high = defaultdict(lambda: [0, 0])
    for s in _DASH_POOL:
        region_high[s["order_region"]][1] += 1
        mode_high[s["shipping_mode"]][1] += 1
        if s["risk_level"] == "HIGH":
            region_high[s["order_region"]][0] += 1
            mode_high[s["shipping_mode"]][0] += 1

    regions = sorted({s["order_region"] for s in _DASH_POOL})
    modes = sorted({s["shipping_mode"] for s in _DASH_POOL})

    # chart data: high-risk % by region and by shipping mode
    region_chart = []
    for r in regions:
        cnt, tot = region_high[r]
        region_chart.append({"name": r, "high_pct": round(cnt / tot * 100, 1) if tot else 0, "total": tot})
    region_chart.sort(key=lambda x: x["high_pct"], reverse=True)

    mode_chart = []
    for m in modes:
        cnt, tot = mode_high[m]
        mode_chart.append({"name": m, "high_pct": round(cnt / tot * 100, 1) if tot else 0, "total": tot})
    mode_chart.sort(key=lambda x: x["high_pct"], reverse=True)

    return {
        "total": total, "high": high, "medium": med, "low": low,
        "high_pct": round(high / total * 100, 1) if total else 0,
        "regions": regions,
        "shipping_modes": modes,
        "region_chart": region_chart,
        "mode_chart": mode_chart,
    }


@app.get("/model_performance")
def model_performance():
    """Serve the model's validated evaluation metrics for the performance panel."""
    return {
        "roc_auc": 0.770,
        "high_risk_precision": 85.3,
        "explanation_faithfulness": 4.50,
        "explanation_clarity": 5.00,
        "tier_calibration": [
            {"tier": "HIGH", "actual_late_rate": 85.3},
            {"tier": "MEDIUM", "actual_late_rate": 57.1},
            {"tier": "LOW", "actual_late_rate": 36.3},
        ],
        "test_set_size": 36104,
    }


@app.post("/dashboard")
def dashboard(req: DashboardRequest):
    """Filter + paginate the scored order pool (live orders included first)."""
    if req.live_only:
        rows = list(_LIVE_ORDERS)
    else:
        # live orders first, then the static background pool
        rows = list(_LIVE_ORDERS) + _DASH_POOL

    if req.risk_levels:
        rows = [s for s in rows if s["risk_level"] in req.risk_levels]
    if req.region:
        rows = [s for s in rows if s["order_region"] == req.region]
    if req.shipping_mode:
        rows = [s for s in rows if s["shipping_mode"] == req.shipping_mode]
    if req.search:
        q = req.search.lower()
        rows = [s for s in rows if q in s["product"].lower() or q in s["customer_city"].lower()]

    # sort highest risk first
    rows = sorted(rows, key=lambda s: s["risk_probability"], reverse=True)

    total_matches = len(rows)
    start = (req.page - 1) * req.page_size
    end = start + req.page_size
    page_rows = rows[start:end]

    return {
        "total_matches": total_matches,
        "page": req.page,
        "page_size": req.page_size,
        "total_pages": (total_matches + req.page_size - 1) // req.page_size,
        "orders": page_rows,
    }


# ---------- Real-time live order feed ----------
import random as _random

# Live orders that have arrived accumulate here, and flow into the dashboard.
_LIVE_ORDERS = []

@app.get("/live_order")
def live_order():
    """
    Simulate a NEW order arriving in real time. Pulls one random order,
    scores it instantly, stores it in the live pool (so it also appears in
    the dashboard), and returns it. The frontend polls this for the feed.
    """
    from datetime import datetime
    idx = _random.randint(0, len(_df) - 1)
    row = _df.iloc[[idx]]
    result = score_frame(row)[0]
    ctx = get_shipment_context(row.iloc[0])
    order = {
        "id": f"ORD-{_random.randint(10000, 99999)}",
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "product": str(ctx["product"]),
        "customer_city": str(ctx["customer_city"]),
        "order_region": str(ctx["order_region"]),
        "shipping_mode": str(ctx["shipping_mode"]),
        "scheduled_days": str(ctx["scheduled_days"]),
        "market": str(ctx["market"]),
        "risk_probability": result["risk_probability"],
        "risk_level": result["risk_level"],
        "top_reasons": result["top_reasons"],
    }
    # persist into the live pool (newest first, cap to 500 to stay light)
    _LIVE_ORDERS.insert(0, order)
    if len(_LIVE_ORDERS) > 500:
        _LIVE_ORDERS.pop()
    return order


@app.get("/live_count")
def live_count():
    """How many orders have arrived live (for the dashboard badge)."""
    return {"count": len(_LIVE_ORDERS)}


# ---------- Boardroom action layer ----------
from boardroom_action import run_boardroom

@app.post("/boardroom")
def boardroom(req: AnalyzeRequest):
    """Run the 4-agent boardroom debate on a flagged high-risk shipment."""
    context = {
        "product": req.product,
        "customer_city": req.customer_city,
        "order_region": req.order_region,
        "shipping_mode": req.shipping_mode,
        "scheduled_days": req.scheduled_days,
        "market": req.market,
    }
    risk_result = {
        "risk_probability": req.risk_probability,
        "risk_level": req.risk_level,
        "top_reasons": req.top_reasons,
    }
    result = run_boardroom(context, risk_result)
    return result


# ---------- Manual scenario scoring + Q&A ----------
class ManualShipment(BaseModel):
    product: str
    customer_city: str
    order_region: str
    shipping_mode: str            # First Class / Second Class / Same Day / Standard Class
    scheduled_days: int
    market: str = "USCA"
    order_type: str = "DEBIT"


class AskRequest(BaseModel):
    shipment_summary: str
    opinions: dict
    decision: str
    question: str


@app.post("/score_manual")
def score_manual(req: ManualShipment):
    """Score a manually-entered shipment through the real model."""
    # Build a one-row dataframe with the columns the model expects
    row = pd.DataFrame([{
        "Category Name": req.product,
        "Order City": req.customer_city,
        "Order Region": req.order_region,
        "Shipping Mode": req.shipping_mode,
        "Days for shipment (scheduled)": req.scheduled_days,
        "Market": req.market,
        "Type": req.order_type,
    }])
    result = score_frame(row)[0]
    ctx = get_shipment_context(row.iloc[0])
    return {
        "product": str(ctx["product"]),
        "customer_city": str(ctx["customer_city"]),
        "order_region": str(ctx["order_region"]),
        "shipping_mode": str(ctx["shipping_mode"]),
        "scheduled_days": str(ctx["scheduled_days"]),
        "market": str(ctx["market"]),
        "risk_probability": result["risk_probability"],
        "risk_level": result["risk_level"],
        "top_reasons": result["top_reasons"],
    }


@app.post("/ask")
def ask(req: AskRequest):
    """Answer a follow-up question about a boardroom decision."""
    from boardroom_action import answer_followup
    board_result = {"opinions": req.opinions, "decision": req.decision}
    answer = answer_followup(req.shipment_summary, board_result, req.question)
    return {"answer": answer}


# ---------- Geo-aware dropdown options (cascading region -> city -> market) ----------
@app.get("/options")
def options():
    """
    Serve valid dropdown values. Regions drive cities and markets:
    for each region we list only the cities and the market that actually
    occur with it in the data -- preventing impossible combos like
    'Washington in Central Africa'.
    """
    def top_values(col, n=40):
        if col in _df.columns:
            return sorted(_df[col].dropna().astype(str).value_counts().head(n).index.tolist())
        return []

    # region -> top cities that actually occur in that region
    region_to_cities = {}
    region_to_market = {}
    if "Order Region" in _df.columns and "Order City" in _df.columns:
        for region, grp in _df.groupby("Order Region"):
            cities = grp["Order City"].dropna().astype(str).value_counts().head(40).index.tolist()
            region_to_cities[str(region)] = sorted(cities)
            # the market this region rolls up to (most common)
            if "Market" in _df.columns:
                region_to_market[str(region)] = str(grp["Market"].mode().iloc[0])

    sched = sorted(_df["Days for shipment (scheduled)"].dropna().unique().tolist()) \
        if "Days for shipment (scheduled)" in _df.columns else [0, 1, 2, 4]

    return {
        "products": top_values("Category Name"),
        "regions": sorted(region_to_cities.keys()),
        "region_to_cities": region_to_cities,
        "region_to_market": region_to_market,
        "shipping_modes": top_values("Shipping Mode"),
        "order_types": top_values("Type"),
        "scheduled_days": [int(x) for x in sched],
    }