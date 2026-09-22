"""Statistical machinery for the two hypotheses that carry headline claims.

H1 (4.3) is a paired, non-parametric comparison across the feeder population.
H2 (6.2) is a panel regression of cost per MW on a load-vs-generation indicator.

`wilcoxon_paired` reports the minimum detectable effect *alongside* the p-value, so a
null reads as "no effect larger than X detectable at this power", never as an ambiguous
absence of significance. The MDE is in standardized units (d_z) fixed before the data is
seen, in PREREGISTRATION.md, and converted to headroom units with the observed spread.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from scipy import stats

ARE_SIGNED_RANK = 3.0 / np.pi          # 0.955, asymptotic relative efficiency vs the t-test


@dataclass
class PairedTest:
    n: int
    median_diff: float
    mean_diff: float
    sd_diff: float
    statistic: float
    p_value: float
    ci_low: float
    ci_high: float
    mde_dz: float
    mde_units: float
    share_positive: float
    n_nonzero: int = 0
    share_negative: float = 0.0
    median_nonzero: float = 0.0
    alpha: float = 0.05
    power: float = 0.80

    def to_dict(self) -> dict:
        return asdict(self)


def mde_dz(n: int, alpha: float = 0.05, power: float = 0.80) -> float:
    """Standardized minimum detectable paired effect for a signed-rank test."""
    z_a = stats.norm.ppf(1 - alpha / 2)
    z_b = stats.norm.ppf(power)
    return float((z_a + z_b) / np.sqrt(n * ARE_SIGNED_RANK))


def bootstrap_ci(x: np.ndarray, fn=np.median, n_boot: int = 2000, alpha: float = 0.05,
                 seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return float("nan"), float("nan")
    idx = rng.integers(0, len(x), (n_boot, len(x)))
    vals = fn(x[idx], axis=1)
    return float(np.quantile(vals, alpha / 2)), float(np.quantile(vals, 1 - alpha / 2))


def wilcoxon_paired(a: np.ndarray, b: np.ndarray, alpha: float = 0.05,
                    power: float = 0.80, seed: int = 0) -> PairedTest:
    """Paired comparison of a - b across feeders (a = treated, b = control)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    d = a[mask] - b[mask]
    n = len(d)
    sd = float(np.std(d, ddof=1)) if n > 1 else float("nan")
    m = mde_dz(n, alpha, power)
    if np.allclose(d, 0):
        stat, p = 0.0, 1.0
    else:
        stat, p = stats.wilcoxon(d, zero_method="wilcox", alternative="two-sided")
    lo, hi = bootstrap_ci(d, np.median, alpha=alpha, seed=seed)
    return PairedTest(n=n, median_diff=float(np.median(d)), mean_diff=float(np.mean(d)),
                      sd_diff=sd, statistic=float(stat), p_value=float(p), ci_low=lo,
                      ci_high=hi, mde_dz=m, mde_units=m * sd,
                      share_positive=float((d > 0).mean()), n_nonzero=int((d != 0).sum()),
                      share_negative=float((d < 0).mean()),
                      median_nonzero=float(np.median(d[d != 0])) if (d != 0).any() else 0.0,
                      alpha=alpha, power=power)


@dataclass
class PanelFit:
    coef: float
    ci_low: float
    ci_high: float
    se: float
    p_value: float
    n: int
    terms: dict
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def panel_cost_regression(df, y="cost_per_mw", key="is_load", size="mw",
                          group="region", cluster=None) -> PanelFit:
    """log(y) ~ key + log(size) + group fixed effects, cluster-robust.

    Reports the coefficient *with* its confidence interval. check_claims.py fails the
    build if a published H2 coefficient ever appears without one.
    """
    import pandas as pd
    import statsmodels.formula.api as smf

    d = df.copy()
    d = d[(d[y] > 0) & (d[size] > 0)]
    d["_ly"] = np.log(d[y])
    d["_ls"] = np.log(d[size])
    d["_k"] = d[key].astype(float)
    formula = "_ly ~ _k + _ls + C(%s)" % group
    model = smf.ols(formula, data=d)
    if cluster is not None:
        res = model.fit(cov_type="cluster", cov_kwds={"groups": d[cluster]})
    else:
        res = model.fit(cov_type="HC1")
    ci = res.conf_int().loc["_k"]
    return PanelFit(coef=float(res.params["_k"]), ci_low=float(ci[0]), ci_high=float(ci[1]),
                    se=float(res.bse["_k"]), p_value=float(res.pvalues["_k"]), n=int(res.nobs),
                    terms={k: float(v) for k, v in res.params.items() if not k.startswith("C(")})


def kendall_tau(a, b) -> tuple[float, float]:
    t, p = stats.kendalltau(a, b)
    return float(t), float(p)
