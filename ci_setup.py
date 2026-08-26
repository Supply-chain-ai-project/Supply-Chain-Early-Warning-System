"""
CI environment setup.

The full DataCo dataset (90MB+) and the trained model are excluded from the
repository via .gitignore. This script generates a small synthetic dataset
with the same schema and trains a lightweight model, so the test suite can
run in CI without those artifacts.

Locally, if the real dataset is present, it uses that instead.
"""

import os
import numpy as np
import pandas as pd

DATA_PATH = "data/dataco_supply_chain.csv"
os.makedirs("data", exist_ok=True)

if os.path.exists(DATA_PATH):
    print("Real dataset found -- using a 5,000-row sample.")
    df = pd.read_csv(DATA_PATH, encoding="latin-1").sample(5000, random_state=0)
else:
    print("Real dataset absent (expected in CI) -- generating synthetic stand-in.")
    n = 6000
    rng = np.random.default_rng(0)

    # Mirror the real relationship between shipping mode, schedule and lateness
    modes = rng.choice(
        ["First Class", "Second Class", "Same Day", "Standard Class"],
        n, p=[0.154, 0.195, 0.054, 0.597]
    )
    sched = {"First Class": 1, "Second Class": 2, "Same Day": 0, "Standard Class": 4}
    late_rate = {"First Class": 0.953, "Second Class": 0.766,
                 "Same Day": 0.457, "Standard Class": 0.381}

    df = pd.DataFrame({
        "Shipping Mode": modes,
        "Days for shipment (scheduled)": [sched[m] for m in modes],
        "Order Region": rng.choice(
            ["Western Europe", "Central America", "South Asia", "East of USA"], n),
        "Order City": rng.choice(["Berlin", "Managua", "Mumbai", "Boston"], n),
        "Customer City": rng.choice(["Caguas", "Chicago", "Miami", "New York"], n),
        "Market": rng.choice(["Europe", "LATAM", "Pacific Asia", "USCA"], n),
        "Category Name": rng.choice(
            ["Cleats", "Men's Footwear", "Fishing", "Camping & Hiking"], n),
        "Type": rng.choice(["DEBIT", "TRANSFER", "PAYMENT", "CASH"], n),
        "Late_delivery_risk": [int(rng.random() < late_rate[m]) for m in modes],
    })
    df.to_csv(DATA_PATH, index=False)
    print(f"Synthetic dataset written: {len(df)} rows")

# ---- Train a lightweight model using the same pipeline logic ----
from sklearn.model_selection import train_test_split
import xgboost as xgb
import joblib

TARGET = "Late_delivery_risk"
LEAKAGE = ["Days for shipping (real)", "Delivery Status", "Order Status"]

df_model = df.drop(columns=[c for c in LEAKAGE if c in df.columns]).dropna(subset=[TARGET])
y = df_model[TARGET]
X = df_model.drop(columns=[TARGET])
X = pd.get_dummies(X, columns=X.select_dtypes(include=["object"]).columns.tolist(),
                   drop_first=True).fillna(0)

model = xgb.XGBClassifier(n_estimators=60, max_depth=4,
                          eval_metric="logloss", random_state=42)
model.fit(X, y)

joblib.dump(model, "risk_model.pkl")
joblib.dump(list(X.columns), "model_features.pkl")
print(f"CI model trained and saved ({len(X.columns)} features).")
