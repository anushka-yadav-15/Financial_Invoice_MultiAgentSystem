"""
Trained Risk Model for Financial Invoice Discrepancy & Reconciliation MAS
As specified in PRD Section 6.4 (MCP Risk Model Tool) and FR-11
Trained on D2 Historical Transactions.
"""

import os
import json
import joblib
import pandas as pd
import numpy as np

try:
    from xgboost import XGBClassifier
    MODEL_CLASS = XGBClassifier
except ImportError:
    from sklearn.ensemble import GradientBoostingClassifier
    MODEL_CLASS = GradientBoostingClassifier

from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score

MODEL_FILE = os.path.join(os.path.dirname(__file__), "risk_model.joblib")
DATA_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "D2_historical_transactions.json")

RISK_ENCODING = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
COUNTRY_ENCODING = {"US": 0, "DE": 1, "IN": 2, "GB": 3, "SG": 4, "JP": 5}


class InvoiceRiskModel:
    def __init__(self):
        self.model = None
        self.feature_names = [
            "vendor_risk_profile",
            "country",
            "po_amount",
            "invoice_amount",
            "amount_diff",
            "payment_terms_days"
        ]
        if os.path.exists(MODEL_FILE):
            self.load()

    def _extract_features(self, df: pd.DataFrame) -> pd.DataFrame:
        X = pd.DataFrame()
        X["vendor_risk_profile"] = df["vendor_risk_profile"].map(lambda x: RISK_ENCODING.get(x, 1))
        X["country"] = df["country"].map(lambda x: COUNTRY_ENCODING.get(x, 0))
        X["po_amount"] = df["po_amount"].astype(float)
        X["invoice_amount"] = df["invoice_amount"].astype(float)
        X["amount_diff"] = df["amount_diff"].astype(float)
        X["payment_terms_days"] = df["payment_terms_days"].astype(int)
        return X

    def train(self, data_path: str = DATA_FILE):
        with open(data_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        df = pd.DataFrame(data)
        X = self._extract_features(df)
        y = df["has_discrepancy"]

        # Time-based / sequential train-test split (80/20) as required by PRD Section 10.7
        split_idx = int(len(df) * 0.8)
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

        if MODEL_CLASS.__name__ == "XGBClassifier":
            self.model = MODEL_CLASS(
                n_estimators=100,
                max_depth=4,
                learning_rate=0.08,
                random_state=42,
                eval_metric="logloss"
            )
        else:
            self.model = MODEL_CLASS(
                n_estimators=100,
                max_depth=4,
                learning_rate=0.08,
                random_state=42
            )

        self.model.fit(X_train, y_train)
        y_pred_proba = self.model.predict_proba(X_test)[:, 1]
        auc = roc_auc_score(y_test, y_pred_proba)
        print(f"Risk Model Trained successfully. Time-split Test AUC: {auc:.4f}")

        joblib.dump(self.model, MODEL_FILE)
        return auc

    def load(self):
        self.model = joblib.load(MODEL_FILE)

    def predict(self, vendor_risk_profile: str, country: str, po_amount: float,
                invoice_amount: float, amount_diff: float, payment_terms_days: int) -> dict:
        if self.model is None:
            self.train()

        row = pd.DataFrame([{
            "vendor_risk_profile": RISK_ENCODING.get(vendor_risk_profile, 1),
            "country": COUNTRY_ENCODING.get(country, 0),
            "po_amount": float(po_amount),
            "invoice_amount": float(invoice_amount),
            "amount_diff": float(amount_diff),
            "payment_terms_days": int(payment_terms_days)
        }])

        proba = float(self.model.predict_proba(row)[0, 1])
        if proba < 0.25:
            label = "LOW"
        elif proba < 0.65:
            label = "MEDIUM"
        else:
            label = "HIGH"

        # Compute feature importance contributions
        importances = self.model.feature_importances_
        feature_contrib = {
            name: round(float(imp), 4)
            for name, imp in zip(self.feature_names, importances)
        }

        return {
            "probability": round(proba, 4),
            "label": label,
            "top_features": feature_contrib
        }


if __name__ == "__main__":
    rm = InvoiceRiskModel()
    auc = rm.train()
    sample = rm.predict("HIGH", "US", 1000.0, 1300.0, 300.0, 30)
    print("Sample prediction:", sample)

