"""Psychometric validation engine (PRD §24): reliability, content validity, item analysis, inter-rater agreement."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy import stats

PII_COLUMN = re.compile(r"(name|email|e-mail|phone|mobile|address|aadhaar|aadhar|dob|birth|ip_?addr|roll|"
                        r"participant|respondent|subject|^id$|_id$|uuid|timestamp|date)", re.IGNORECASE)


class PsychometricError(ValueError):
    pass


# ---------------------------------------------------------------- data preparation
def prepare_responses(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Pseudonymize & clean pilot data: drop identifier columns and non-numeric columns.

    Returns (numeric item matrix, dropped column names). Participant-identifiable information is never retained.
    """
    dropped = []
    keep = []
    for col in df.columns:
        name = str(col).strip()
        if PII_COLUMN.search(name):
            dropped.append(name)
            continue
        series = pd.to_numeric(df[col], errors="coerce")
        if series.notna().mean() < 0.5:  # mostly non-numeric -> free text, drop
            dropped.append(name)
            continue
        keep.append((name, series))
    if not keep:
        raise PsychometricError("No numeric item columns found in the dataset")
    out = pd.DataFrame({n: s for n, s in keep})
    out = out.dropna(how="all")
    return out, dropped


def _complete(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna(how="any")


# ---------------------------------------------------------------- reliability
def cronbach_alpha(df: pd.DataFrame) -> float:
    x = _complete(df).to_numpy(dtype=float)
    n, k = x.shape
    if k < 2 or n < 2:
        raise PsychometricError("Cronbach's alpha requires at least 2 items and 2 complete responses")
    item_var = x.var(axis=0, ddof=1).sum()
    total_var = x.sum(axis=1).var(ddof=1)
    if total_var == 0:
        return float("nan")
    return float(k / (k - 1) * (1 - item_var / total_var))


def alpha_confidence_interval(alpha: float, n: int, k: int, level: float = 0.95) -> Tuple[float, float]:
    """Feldt (1965) F-distribution confidence interval for Cronbach's alpha."""
    if not np.isfinite(alpha) or n < 3:
        return (float("nan"), float("nan"))
    df1, df2 = n - 1, (n - 1) * (k - 1)
    lo_f = stats.f.ppf(1 - (1 - level) / 2, df1, df2)
    hi_f = stats.f.ppf((1 - level) / 2, df1, df2)
    return (float(1 - (1 - alpha) * lo_f), float(1 - (1 - alpha) * hi_f))


def one_factor_loadings(df: pd.DataFrame, max_iter: int = 200, tol: float = 1e-6) -> np.ndarray:
    """Principal axis factoring with one factor on the correlation matrix (iterated communalities)."""
    r = _complete(df).corr().to_numpy()
    if np.isnan(r).any():
        raise PsychometricError("Correlation matrix undefined (an item has zero variance)")
    k = r.shape[0]
    try:
        comm = 1 - 1 / np.diag(np.linalg.inv(r))  # squared multiple correlations
    except np.linalg.LinAlgError:
        comm = np.abs(r - np.eye(k)).max(axis=0)
    comm = np.clip(comm, 0.01, 0.995)
    loadings = np.zeros(k)
    for _ in range(max_iter):
        rr = r.copy()
        np.fill_diagonal(rr, comm)
        vals, vecs = np.linalg.eigh(rr)
        lam = vecs[:, -1] * np.sqrt(max(vals[-1], 0))
        new_comm = np.clip(lam ** 2, 0.005, 0.995)
        loadings = lam
        if np.max(np.abs(new_comm - comm)) < tol:
            break
        comm = new_comm
    if loadings.sum() < 0:
        loadings = -loadings
    return loadings


def mcdonald_omega(df: pd.DataFrame) -> float:
    lam = one_factor_loadings(df)
    num = lam.sum() ** 2
    return float(num / (num + (1 - lam ** 2).sum()))


def interpret_reliability(v: float) -> str:
    if not np.isfinite(v):
        return "Undefined"
    if v >= 0.9:
        return "Excellent (≥ 0.90)"
    if v >= 0.8:
        return "Good (0.80–0.89)"
    if v >= 0.7:
        return "Acceptable (0.70–0.79)"
    if v >= 0.6:
        return "Questionable (0.60–0.69)"
    return "Poor (< 0.60)"


def reliability(df: pd.DataFrame) -> Dict[str, Any]:
    comp = _complete(df)
    n, k = comp.shape
    alpha = cronbach_alpha(comp)
    lo, hi = alpha_confidence_interval(alpha, n, k)
    try:
        omega: Optional[float] = mcdonald_omega(comp)
    except (PsychometricError, np.linalg.LinAlgError):
        omega = None
    return {
        "cronbach_alpha": _r(alpha), "alpha_ci95": [_r(lo), _r(hi)], "mcdonald_omega": _r(omega),
        "items_count": int(k), "sample_size": int(n), "excluded_incomplete_rows": int(len(df) - n),
        "interpretation": interpret_reliability(alpha),
    }


# ---------------------------------------------------------------- item analysis
def item_analysis(df: pd.DataFrame, scale_min: Optional[float] = None,
                  scale_max: Optional[float] = None) -> List[Dict[str, Any]]:
    comp = _complete(df)
    lo = float(np.nanmin(comp.to_numpy())) if scale_min is None else scale_min
    hi = float(np.nanmax(comp.to_numpy())) if scale_max is None else scale_max
    total = comp.sum(axis=1)
    loadings = None
    try:
        loadings = one_factor_loadings(comp)
    except (PsychometricError, np.linalg.LinAlgError):
        pass
    out = []
    for i, col in enumerate(comp.columns):
        x = comp[col]
        rest = total - x
        r_it = x.corr(rest) if x.std() > 0 and rest.std() > 0 else float("nan")
        alpha_del = cronbach_alpha(comp.drop(columns=[col])) if comp.shape[1] > 2 else float("nan")
        counts = x.value_counts().sort_index()
        out.append({
            "item": str(col),
            "n": int(x.count()),
            "mean": _r(x.mean(), 3), "sd": _r(x.std(ddof=1), 3),
            "difficulty": _r((x.mean() - lo) / (hi - lo), 3) if hi > lo else None,
            "corrected_item_total_r": _r(r_it),
            "alpha_if_deleted": _r(alpha_del),
            "factor_loading": _r(loadings[i]) if loadings is not None else None,
            "floor_pct": _r((x == lo).mean() * 100, 1), "ceiling_pct": _r((x == hi).mean() * 100, 1),
            "distribution": {str(_num(k)): int(v) for k, v in counts.items()},
            "flag": ("Low item-total correlation (< 0.30)" if np.isfinite(r_it) and r_it < 0.3 else None),
        })
    return out


# ---------------------------------------------------------------- content validity
def content_validity(ratings: Sequence[Dict[str, Any]], relevant_threshold: int = 3) -> Dict[str, Any]:
    """I-CVI / S-CVI from expert relevance ratings.

    Each rating: {"item": id, "rating": int}. A rating >= relevant_threshold counts as relevant
    (3 on the classic 4-point relevance scale; use 4 for 5-point scales).
    """
    by_item: Dict[str, List[int]] = {}
    for r in ratings:
        by_item.setdefault(str(r["item"]), []).append(int(r["rating"]))
    if not by_item:
        return {"s_cvi_ave": None, "s_cvi_ua": None, "items": [], "interpretation": "No expert ratings yet"}
    items = []
    for item, rs in by_item.items():
        relevant = sum(1 for x in rs if x >= relevant_threshold)
        i_cvi = relevant / len(rs)
        cutoff = 1.0 if len(rs) <= 5 else 0.78  # Lynn (1986); Polit & Beck (2006)
        items.append({"item": item, "experts": len(rs), "relevant": relevant, "i_cvi": _r(i_cvi),
                      "acceptable": bool(i_cvi >= cutoff - 1e-9)})
    s_ave = float(np.mean([i["i_cvi"] for i in items]))
    s_ua = float(np.mean([1.0 if i["relevant"] == i["experts"] else 0.0 for i in items]))
    return {"s_cvi_ave": _r(s_ave), "s_cvi_ua": _r(s_ua), "items": items,
            "relevant_threshold": relevant_threshold,
            "interpretation": "Excellent content validity (S-CVI/Ave ≥ 0.90)" if s_ave >= 0.9 else
            "Acceptable (S-CVI/Ave ≥ 0.80)" if s_ave >= 0.8 else "Needs revision (S-CVI/Ave < 0.80)"}


# ---------------------------------------------------------------- inter-rater agreement
def cohen_kappa(a: Sequence[Any], b: Sequence[Any]) -> float:
    if len(a) != len(b) or not a:
        raise PsychometricError("Cohen's kappa needs two equal-length, non-empty rating lists")
    cats = sorted(set(a) | set(b), key=str)
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    return float("nan") if pe == 1 else float((po - pe) / (1 - pe))


def fleiss_kappa(table: Sequence[Sequence[int]]) -> float:
    """table[i][j] = number of raters assigning subject i to category j (same number of raters per subject)."""
    m = np.asarray(table, dtype=float)
    if m.ndim != 2 or m.shape[0] < 1:
        raise PsychometricError("Fleiss' kappa needs a subjects × categories count table")
    n_raters = m.sum(axis=1)
    if not np.allclose(n_raters, n_raters[0]) or n_raters[0] < 2:
        raise PsychometricError("Fleiss' kappa requires the same number (≥ 2) of raters for every subject")
    n = n_raters[0]
    p_j = m.sum(axis=0) / m.sum()
    p_i = ((m ** 2).sum(axis=1) - n) / (n * (n - 1))
    p_bar, pe = p_i.mean(), (p_j ** 2).sum()
    return float("nan") if pe == 1 else float((p_bar - pe) / (1 - pe))


def interpret_kappa(k: Optional[float]) -> str:
    if k is None or not np.isfinite(k):
        return "Insufficient data"
    for cut, label in [(0.81, "Almost perfect"), (0.61, "Substantial"), (0.41, "Moderate"), (0.21, "Fair"),
                       (0.0, "Slight")]:
        if k >= cut:
            return f"{label} agreement (Landis & Koch)"
    return "Poor agreement (Landis & Koch)"


def rater_agreement(ratings: Sequence[Dict[str, Any]], categories: Sequence[Any]) -> Dict[str, Any]:
    """ratings: [{"subject": s, "rater": r, "value": v}]. Uses subjects rated by the modal number of raters."""
    by_subject: Dict[Any, Dict[Any, Any]] = {}
    for r in ratings:
        by_subject.setdefault(r["subject"], {})[r["rater"]] = r["value"]
    multi = {s: v for s, v in by_subject.items() if len(v) >= 2}
    if not multi:
        return {"method": None, "kappa": None, "subjects": 0, "interpretation": interpret_kappa(None)}
    sizes = [len(v) for v in multi.values()]
    modal = max(set(sizes), key=sizes.count)
    used = {s: v for s, v in multi.items() if len(v) == modal}
    cats = list(categories)
    if modal == 2:
        raters = sorted({r for v in used.values() for r in v})
        if len(raters) == 2:
            a = [v[raters[0]] for v in used.values()]
            b = [v[raters[1]] for v in used.values()]
            k = cohen_kappa(a, b)
            return {"method": "cohen", "kappa": _r(k), "subjects": len(used), "raters_per_subject": 2,
                    "interpretation": interpret_kappa(k)}
    table = [[sum(1 for x in v.values() if x == c) for c in cats] for v in used.values()]
    k = fleiss_kappa(table)
    return {"method": "fleiss", "kappa": _r(k), "subjects": len(used), "raters_per_subject": modal,
            "interpretation": interpret_kappa(k)}


# ---------------------------------------------------------------- full analysis
def analyze(df: pd.DataFrame, scale_min: Optional[float] = None, scale_max: Optional[float] = None) -> Dict[str, Any]:
    if df.shape[1] < 2:
        raise PsychometricError("At least 2 item columns are required")
    if len(_complete(df)) < 10:
        raise PsychometricError("At least 10 complete responses are required for reliability analysis")
    rel = reliability(df)
    items = item_analysis(df, scale_min, scale_max)
    totals = _complete(df).sum(axis=1)
    return {
        "reliability": rel,
        "items": items,
        "total_score": {"mean": _r(totals.mean(), 3), "sd": _r(totals.std(ddof=1), 3),
                        "min": _r(totals.min(), 3), "max": _r(totals.max(), 3),
                        "skewness": _r(stats.skew(totals), 3), "kurtosis": _r(stats.kurtosis(totals), 3)},
        "notes": [
            "Statistics are preliminary pilot estimates; full validation requires factor analysis, measurement "
            "invariance and convergent/discriminant validity in an adequately powered sample.",
        ],
    }


def synthetic_pilot(n: int = 150, k: int = 7, seed: int = 42, prefix: str = "item") -> pd.DataFrame:
    """Synthetic 0-3 Likert data from a one-factor model, for demos and tests only."""
    rng = np.random.default_rng(seed)
    theta = rng.normal(1.2, 0.8, n)
    return pd.DataFrame({f"{prefix}_{i}": np.clip(np.round(theta + rng.normal(0, 0.55, n)), 0, 3).astype(int)
                         for i in range(1, k + 1)})


def _num(x):
    return int(x) if float(x).is_integer() else float(x)


def _r(x, nd: int = 3):
    if x is None:
        return None
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return None
    return round(xf, nd) if np.isfinite(xf) else None
