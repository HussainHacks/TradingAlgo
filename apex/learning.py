"""Offline research only. Models remain unapproved and are never loaded by execution."""

import hashlib
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.preprocessing import StandardScaler

from .quant import research

FIELDS = ["z", "rsi", "vol", "roc", "adx", "volume_z", "drawdown", "momentum"]


def regimes(train: pd.DataFrame, test: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Latent IDs intentionally unmapped. Score filtered next-state distributions."""
    from hmmlearn.hmm import GaussianHMM
    from scipy.special import softmax
    from scipy.stats import multivariate_normal
    from sklearn.mixture import GaussianMixture

    if train.index.max() >= test.index.min():
        raise ValueError("time overlap")
    normal = StandardScaler()
    x = normal.fit_transform(train)
    y = normal.transform(test)
    if kind == "mixture":
        p = GaussianMixture(4, random_state=17).fit(x).predict_proba(y)
    elif kind == "hmm":
        m = GaussianHMM(4, covariance_type="diag", n_iter=100, random_state=17).fit(x)
        prior = m.startprob_
        ll = np.column_stack(
            [
                multivariate_normal.logpdf(np.vstack([x, y]), mu, cov)
                for mu, cov in zip(m.means_, m.covars_)
            ]
        )
        p = []
        for row in ll:
            post = softmax(np.log(np.maximum(prior, 1e-300)) + row)
            p.append(post)
            prior = post @ m.transmat_
        p = p[len(x) :]
    else:
        raise ValueError(kind)
    out = pd.DataFrame(p, index=test.index, columns=[f"state{i}" for i in range(4)])
    out["confidence"] = out.max(axis=1)
    out["transition"] = out.idxmax(axis=1).ne(out.idxmax(axis=1).shift())
    out["change"] = np.abs(pd.Series(y[:, 0], index=test.index).rolling(10).mean()) > 1
    return out


def candidates():
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier

    params = {"random_state": 17, "n_estimators": 60, "max_depth": 3, "n_jobs": 1}
    return {
        "logistic": LogisticRegression(class_weight="balanced"),
        "forest": RandomForestClassifier(**params),
        "light": LGBMClassifier(**params, verbosity=-1),
        "xgb": XGBClassifier(**params),
    }


def evaluate(
    bars: pd.DataFrame, cost_bps: float = 50, registry: Path | None = None
) -> pd.DataFrame:
    """Expanding train, gap, calibration, gap, evaluation. No final holdout input."""
    import joblib

    f = research(bars)
    if (f.available_at > f.index).any():
        raise ValueError("requires timely bars")
    f["net"] = f.open.shift(-6) / f.open.shift(-1) - 1 - 2 * cost_bps / 10000
    f = f.dropna(subset=FIELDS + ["net"])
    y = (f.net > 0).astype(int)
    records = []
    for j in range(339, len(f) - 62, 63):
        tr, cal, val = f.iloc[: j - 87], f.iloc[j - 75 : j - 12], f.iloc[j : j + 63]
        scaler = StandardScaler().fit(tr[FIELDS])
        a, b, c = [scaler.transform(t[FIELDS]) for t in (tr, cal, val)]
        for name, model in candidates().items():
            record = {
                "model": name,
                "start": str(tr.index[0]),
                "end": str(tr.index[-1]),
                "cal_start": str(cal.index[0]),
                "cal_end": str(cal.index[-1]),
                "validation": str(val.index[0]),
                "through": str(val.index[-1]),
                "approved": False,
            }
            records.append(record)
            if min(y.loc[t.index].nunique() for t in [tr, cal]) < 2:
                record["failure"] = "one class"
                continue
            model.fit(a, y.loc[tr.index])

            def scores(x, model=model):
                return model.predict_proba(x)[:, 1:]

            link = LogisticRegression().fit(scores(b), y.loc[cal.index])
            p = link.predict_proba(scores(c))[:, 1]
            base = y.loc[tr.index].mean()
            active = p >= 0.55
            record.update(
                brier=brier_score_loss(y.loc[val.index], p),
                baseline=float(((y.loc[val.index] - base) ** 2).mean()),
                prevalence=base,
                mean_prediction=p.mean(),
                prediction_shift=p.mean() - link.predict_proba(scores(b))[:, 1].mean(),
                max_feature_shift=float(abs(c.mean(axis=0)).max()),
                signals=int(active.sum()),
                mean_label=float(val.net[active].mean()) if active.any() else None,
            )
            if registry:
                fingerprint = hashlib.sha256(
                    pd.util.hash_pandas_object(f.iloc[: j + 63]).values.tobytes()
                ).hexdigest()
                source = subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip()
                key = hashlib.sha256(
                    (
                        fingerprint
                        + source
                        + name
                        + str(cost_bps)
                        + Path(__file__).read_text()
                    ).encode()
                ).hexdigest()
                folder = registry / key
                folder.mkdir(exist_ok=True, parents=True)
                joblib.dump((scaler, model, link), folder / "model.joblib")
                metadata = dict(
                    record,
                    dataset=fingerprint,
                    source=source,
                    version=key,
                    fields=FIELDS,
                    params=model.get_params(),
                    cost_bps=cost_bps,
                    dependencies={
                        k: version(k)
                        for k in (
                            "scikit-learn",
                            "pandas",
                            "numpy",
                            "lightgbm",
                            "xgboost",
                            "joblib",
                        )
                    },
                    importance=(
                        model.coef_[0]
                        if name == "logistic"
                        else model.feature_importances_
                    ).tolist(),
                )
                (folder / "metadata.json").write_text(
                    json.dumps(metadata, default=str).replace(": NaN", ": null")
                )
    return pd.DataFrame(records)


if __name__ == "__main__":
    data = pd.read_parquet(sys.argv[1])
    if not isinstance(data.index, pd.DatetimeIndex):
        data = data.set_index("timestamp")
    result = evaluate(data, registry=Path(".local/registry"))
    result.to_csv(".local/ml.csv", index=False)
    if "brier" in result:
        print(
            result.groupby("model")[
                ["brier", "baseline", "signals", "mean_label"]
            ].mean()
        )
    else:
        print("No eligible folds")
