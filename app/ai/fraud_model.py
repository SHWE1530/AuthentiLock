import json
import os
import pickle
import numpy as np

FEATURE_COLUMNS = [
    "failed_attempt_count",
    "secret_reuse_count",
    "ownership_conflict",
    "invoice_mismatch",
    "seller_complaint_count",
    "verification_frequency",
    "stolen_status",
    "location_anomaly",
]

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
MODEL_PATH = os.path.join(DATA_DIR, "fraud_model.pkl")
METRICS_PATH = os.path.join(DATA_DIR, "fraud_metrics.json")


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z))


def generate_synthetic_dataset(n_samples: int = 600, seed: int = 42):
    """Generate a reproducible synthetic dataset for prototype ML fraud classification."""
    rng = np.random.default_rng(seed)
    X = np.column_stack([
        rng.poisson(1.1, n_samples),
        rng.binomial(1, 0.22, n_samples),
        rng.binomial(1, 0.20, n_samples),
        rng.binomial(1, 0.18, n_samples),
        rng.poisson(0.6, n_samples),
        rng.integers(1, 10, n_samples),
        rng.binomial(1, 0.10, n_samples),
        rng.binomial(1, 0.15, n_samples),
    ]).astype(float)

    latent_score = (
        X[:, 0] * 10
        + X[:, 1] * 35
        + X[:, 2] * 25
        + X[:, 3] * 20
        + X[:, 4] * 8
        + X[:, 6] * 40
        + X[:, 7] * 15
        + rng.normal(0, 4, n_samples)
    )
    y = (latent_score >= 45).astype(int)
    return X, y


def train_and_save_model(seed: int = 42) -> dict:
    """Train Logistic Regression classifier on synthetic data and persist model + metrics."""
    os.makedirs(DATA_DIR, exist_ok=True)
    X, y = generate_synthetic_dataset(n_samples=600, seed=seed)

    rng = np.random.default_rng(seed)
    indices = rng.permutation(len(X))
    split = int(0.8 * len(X))
    train_idx, test_idx = indices[:split], indices[split:]
    X_train, y_train = X[train_idx], y[train_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    # Standardize features
    mean = X_train.mean(axis=0)
    std = np.where(X_train.std(axis=0) > 1e-8, X_train.std(axis=0), 1.0)
    X_tr_s = (X_train - mean) / std
    X_te_s = (X_test - mean) / std

    # Train Logistic Regression via gradient descent
    weights = np.zeros(X_tr_s.shape[1], dtype=float)
    bias = 0.0
    lr = 0.15
    for _ in range(400):
        preds_prob = _sigmoid(X_tr_s @ weights + bias)
        err = preds_prob - y_train
        weights -= lr * (X_tr_s.T @ err) / len(y_train)
        bias -= lr * err.mean()

    test_probs = _sigmoid(X_te_s @ weights + bias)
    preds = (test_probs >= 0.5).astype(int)

    tp = int(np.sum((preds == 1) & (y_test == 1)))
    fp = int(np.sum((preds == 1) & (y_test == 0)))
    fn = int(np.sum((preds == 0) & (y_test == 1)))
    tn = int(np.sum((preds == 0) & (y_test == 0)))

    acc = (tp + tn) / len(y_test)
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    metrics = {
        "model_type": "LogisticRegression (synthetic)",
        "dataset": "synthetic_600_samples",
        "random_seed": seed,
        "train_size": int(len(X_train)),
        "test_size": int(len(X_test)),
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1_score": round(float(f1), 4),
        "disclaimer": "Metrics evaluated on synthetic prototype data only; not real-world fraud accuracy.",
    }

    model_bundle = {"weights": weights, "bias": float(bias), "mean": mean, "std": std}
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model_bundle, f)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    return metrics


def predict_fraud_risk(features: dict):
    """Predict suspicious vs normal using trained model; returns None if unavailable."""
    if not os.path.exists(MODEL_PATH):
        return None
    try:
        with open(MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        row = np.array([float(features.get(col, 0)) for col in FEATURE_COLUMNS], dtype=float)
        row_s = (row - bundle["mean"]) / bundle["std"]
        prob = float(_sigmoid(row_s @ bundle["weights"] + bundle["bias"]))
        label = "SUSPICIOUS" if prob >= 0.5 else "NORMAL"
        return {"label": label, "confidence": round(prob, 4)}
    except Exception:
        return None


def get_model_metrics():
    if os.path.exists(METRICS_PATH):
        with open(METRICS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return None
