"""Exploratory factor analysis (PRD §24 future extensions, roadmap v4) — pure numpy/scipy.

- Sampling adequacy: Kaiser-Meyer-Olkin (overall and per item), Bartlett's test of sphericity
- Number of factors: Kaiser criterion and Horn's parallel analysis
- Extraction: iterated principal axis factoring
- Rotation: varimax (orthogonal) or promax (oblique, with factor correlations)
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

import numpy as np
import pandas as pd
from scipy import stats

from packages.psychometrics.engine import PsychometricError, _r


def _corr(df: pd.DataFrame) -> np.ndarray:
    r = df.dropna().corr().to_numpy()
    if np.isnan(r).any():
        raise PsychometricError("Correlation matrix undefined (an item has zero variance)")
    return r


def kmo(df: pd.DataFrame) -> Dict[str, Any]:
    r = _corr(df)
    try:
        inv = np.linalg.inv(r)
    except np.linalg.LinAlgError:
        inv = np.linalg.pinv(r)
    d = np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    partial = -inv / d
    np.fill_diagonal(partial, 0)
    r0 = r.copy()
    np.fill_diagonal(r0, 0)
    r2, p2 = (r0 ** 2), (partial ** 2)
    per_item = r2.sum(axis=0) / (r2.sum(axis=0) + p2.sum(axis=0))
    overall = r2.sum() / (r2.sum() + p2.sum())
    return {"overall": _r(overall), "per_item": {str(c): _r(v) for c, v in zip(df.columns, per_item)},
            "interpretation": _kmo_label(overall)}


def _kmo_label(v: float) -> str:
    for cut, label in [(0.9, "Marvelous"), (0.8, "Meritorious"), (0.7, "Middling"), (0.6, "Mediocre"),
                       (0.5, "Miserable")]:
        if v >= cut:
            return f"{label} sampling adequacy (Kaiser, 1974)"
    return "Unacceptable sampling adequacy (< 0.50): factor analysis not advisable"


def bartlett_sphericity(df: pd.DataFrame) -> Dict[str, Any]:
    comp = df.dropna()
    n, p = comp.shape
    r = _corr(comp)
    sign, logdet = np.linalg.slogdet(r)
    if sign <= 0:
        return {"chi_square": None, "df": None, "p_value": None, "note": "Correlation matrix is singular"}
    chi2 = -(n - 1 - (2 * p + 5) / 6) * logdet
    dof = p * (p - 1) / 2
    return {"chi_square": _r(chi2, 2), "df": int(dof), "p_value": float(stats.chi2.sf(chi2, dof))}


def parallel_analysis(df: pd.DataFrame, iterations: int = 100, percentile: float = 95.0,
                      seed: int = 0) -> Dict[str, Any]:
    """Horn's parallel analysis on principal-component eigenvalues."""
    comp = df.dropna()
    n, p = comp.shape
    observed = np.sort(np.linalg.eigvalsh(_corr(comp)))[::-1]
    rng = np.random.default_rng(seed)
    sims = np.empty((iterations, p))
    for i in range(iterations):
        x = rng.standard_normal((n, p))
        sims[i] = np.sort(np.linalg.eigvalsh(np.corrcoef(x, rowvar=False)))[::-1]
    threshold = np.percentile(sims, percentile, axis=0)
    n_factors = 0
    for o, t in zip(observed, threshold):
        if o > t:
            n_factors += 1
        else:
            break
    return {"observed_eigenvalues": [_r(v) for v in observed], "random_eigenvalues": [_r(v) for v in threshold],
            "suggested_factors": max(1, n_factors), "kaiser_factors": int(max(1, (observed > 1).sum()))}


def paf(r: np.ndarray, n_factors: int, max_iter: int = 500, tol: float = 1e-6) -> np.ndarray:
    p = r.shape[0]
    try:
        comm = 1 - 1 / np.diag(np.linalg.inv(r))
    except np.linalg.LinAlgError:
        comm = np.abs(r - np.eye(p)).max(axis=0)
    comm = np.clip(comm, 0.005, 0.995)
    for _ in range(max_iter):
        rr = r.copy()
        np.fill_diagonal(rr, comm)
        vals, vecs = np.linalg.eigh(rr)
        idx = np.argsort(vals)[::-1][:n_factors]
        load = vecs[:, idx] * np.sqrt(np.clip(vals[idx], 0, None))
        new = np.clip((load ** 2).sum(axis=1), 0.005, 0.995)
        if np.max(np.abs(new - comm)) < tol:
            comm = new
            break
        comm = new
    # sign convention: each factor's largest loading positive
    for j in range(load.shape[1]):
        if load[np.argmax(np.abs(load[:, j])), j] < 0:
            load[:, j] *= -1
    return load


def varimax(load: np.ndarray, max_iter: int = 1000, tol: float = 1e-8) -> np.ndarray:
    p, k = load.shape
    if k < 2:
        return load
    # Kaiser normalization
    h = np.sqrt((load ** 2).sum(axis=1, keepdims=True))
    h[h == 0] = 1
    a = load / h
    rot = np.eye(k)
    d_old = 0.0
    for _ in range(max_iter):
        lam = a @ rot
        u, s, vt = np.linalg.svd(a.T @ (lam ** 3 - lam @ np.diag((lam ** 2).sum(axis=0)) / p))
        rot = u @ vt
        d = s.sum()
        if d_old and d / d_old < 1 + tol:
            break
        d_old = d
    return (a @ rot) * h


def promax(load: np.ndarray, power: int = 4):
    k = load.shape[1]
    if k < 2:
        return load, np.eye(k)
    v = varimax(load)
    h = np.sqrt((v ** 2).sum(axis=1, keepdims=True))
    h[h == 0] = 1
    target = np.abs(v / h) ** power * np.sign(v)
    u = np.linalg.lstsq(v, target, rcond=None)[0]
    d = np.diag(np.linalg.inv(u.T @ u))
    u = u @ np.diag(np.sqrt(d))
    pattern = v @ u
    phi = np.linalg.inv(u.T @ u)
    return pattern, phi


def efa(df: pd.DataFrame, n_factors: Optional[int] = None,
        rotation: Literal["varimax", "promax", "none"] = "promax") -> Dict[str, Any]:
    comp = df.dropna()
    n, p = comp.shape
    if p < 3:
        raise PsychometricError("EFA needs at least 3 items")
    if n < max(50, 3 * p):
        raise PsychometricError(f"EFA needs at least {max(50, 3 * p)} complete responses for {p} items (have {n})")
    adequacy = kmo(comp)
    sphericity = bartlett_sphericity(comp)
    pa = parallel_analysis(comp)
    requested = int(n_factors or pa["suggested_factors"])
    k = max(1, min(requested, p - 1))
    notes = [] if k == requested else [f"Requested {requested} factors; capped at {k} (items − 1)."]
    r = _corr(comp)
    load = paf(r, k)
    phi = None
    if rotation == "varimax":
        load = varimax(load)
    elif rotation == "promax" and k > 1:
        load, phi = promax(load)
    elif rotation == "promax":
        rotation = "none"
    if phi is None:
        communal = (load ** 2).sum(axis=1)
        ss = (load ** 2).sum(axis=0)
    else:
        structure = load @ phi
        communal = (load * structure).sum(axis=1)
        ss = (load * structure).sum(axis=0)
    items: List[Dict[str, Any]] = []
    for i, c in enumerate(comp.columns):
        row = load[i]
        primary = int(np.argmax(np.abs(row)))
        sorted_abs = np.sort(np.abs(row))[::-1]
        items.append({"item": str(c), "loadings": [_r(v) for v in row], "communality": _r(communal[i]),
                      "primary_factor": primary + 1,
                      "flag": ("Weak loading (< 0.40)" if sorted_abs[0] < 0.4 else
                               "Cross-loading (second loading ≥ 0.30)" if k > 1 and sorted_abs[1] >= 0.3 else None)})
    return {
        "n": int(n), "items_count": int(p), "n_factors": k, "requested_factors": requested, "notes": notes,
        "rotation": rotation, "extraction": "principal axis",
        "kmo": adequacy, "bartlett": sphericity, "parallel_analysis": pa, "items": items,
        "variance_explained": [_r(v / p) for v in ss], "total_variance_explained": _r(ss.sum() / p),
        "factor_correlations": None if phi is None else [[_r(v) for v in row] for row in phi],
    }
