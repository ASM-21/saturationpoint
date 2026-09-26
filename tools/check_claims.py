#!/usr/bin/env python3
"""Fail the build when the prose stops being true.

Four classes of check, all run against WHITESPACE-NORMALIZED document text (markdown
wraps lines and blockquotes add "> " prefixes, so a raw substring check silently never
matches a phrase that spans a line break; that bug hid a failed correction in an earlier
repo of the author's and is the reason for the normalization):

1. FIGURES   every number quoted in README.md / FINDINGS.md is recomputed from
             results/*.json and must appear, formatted exactly, in the named document.
2. LABELS    every findings-table row states whether its number is measured or modeled,
             and the label must match the provenance field in results/*.json.
3. REQUIRED  the employer-independence disclaimer, the prior-art attributions and the
             load-bearing scope caveats must be present. Deleting any of them fails.
4. FORBIDDEN overclaiming language may appear only inside a blockquote that opens with
             "> **Not claimed" (the place the repo lists what it does not claim).

    python tools/check_claims.py            # exit 0 = prose matches results
    python tools/check_claims.py --docs X   # check a different README (used by tests)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def norm(text: str) -> str:
    """Collapse whitespace and blockquote markers so wrapped phrases still match."""
    text = re.sub(r"(?m)^\s*>\s?", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_not_claimed(text: str) -> str:
    """Remove blockquotes opening with '> **Not claimed' before the forbidden-phrase scan."""
    out, skipping = [], False
    for line in text.splitlines():
        s = line.lstrip()
        if s.startswith("> **Not claimed"):
            skipping = True
            continue
        if skipping and s.startswith(">"):
            continue
        skipping = False
        out.append(line)
    return "\n".join(out)


def load_results() -> dict:
    res = {}
    for p in sorted(RESULTS.glob("*.json")):
        if p.name == "run_meta.json":
            continue
        with open(p) as fh:
            res.update(json.load(fh))
    return res


def g(res, name, *path):
    v = res[name]["value"]
    for k in path:
        v = v[str(k)] if isinstance(v, dict) and str(k) in v else v[k]
    return v


def pct(x, nd=0):
    return f"{100 * x:.{nd}f}%"


# (id, documents it must appear in, function(results) -> exact string)
FIGURES = [
    ("n_feeders", ("README.md", "FINDINGS.md"), lambda r: "300 feeders"),
    ("acn_sessions", ("README.md",), lambda r: "49,864 charging sessions"),
    # chapter 1
    ("ev_sat_unmanaged", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'unmanaged'):.1f}%"),
    ("ev_sat_tou_timer", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'tou_timer'):.1f}%"),
    ("ev_sat_managed", ("FINDINGS.md",),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'managed'):.1f}%"),
    ("tou_worse_share", ("README.md", "FINDINGS.md"),
     lambda r: pct(g(r, "tou_timer_worse_than_unmanaged_share"))),
    ("vf_worse_share", ("FINDINGS.md",),
     lambda r: pct(g(r, "valley_fill_worse_than_unmanaged_share"))),
    ("rebound_ratio", ("FINDINGS.md",),
     lambda r: f"{g(r, 'peak_ratio_vs_unmanaged', 'tou_timer'):.2f}x"),
    ("rebound_30pct", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'rebound_peak_ratio_under_heterogeneity', '30pct_respond'):.2f}x"),
    ("sharpening_timer", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'intra_hour_sharpening', 'tou_timer', 'sharpening'):.2f}x"),
    ("sharpening_unmanaged", ("FINDINGS.md",),
     lambda r: f"{g(r, 'intra_hour_sharpening', 'unmanaged', 'sharpening'):.2f}x"),
    # chapter 2
    ("hp_sat_alone", ("FINDINGS.md",),
     lambda r: f"{g(r, 'saturation_alone_vs_stacked', 'hp_alone_median'):.1f}%"),
    ("hp_sat_zone7", ("FINDINGS.md",),
     lambda r: f"{g(r, 'hp_saturation_by_zone', '7'):.1f}%"),
    ("hp_sat_zone1", ("FINDINGS.md",),
     lambda r: f"{g(r, 'hp_saturation_by_zone', '1'):.1f}%"),
    ("be_price_z3", ("FINDINGS.md",),
     lambda r: f"${g(r, 'breakeven_elec_price_by_zone', '3'):.3f}/kWh"),
    ("be_price_z5", ("README.md", "FINDINGS.md"),
     lambda r: f"${g(r, 'breakeven_elec_price_by_zone', '5'):.3f}/kWh"),
    ("be_price_z7", ("FINDINGS.md",),
     lambda r: f"${g(r, 'breakeven_elec_price_by_zone', '7'):.3f}/kWh"),
    ("hp_rho_design_t", ("FINDINGS.md",),
     lambda r: f"{g(r, 'hp_saturation_predictor', 'spearman_vs_design_temp_c'):.2f}"),
    ("hp_rho_hdd", ("FINDINGS.md",),
     lambda r: f"{g(r, 'hp_saturation_predictor', 'spearman_vs_hdd65'):.2f}"),
    ("early_ratio_identity", ("FINDINGS.md",),
     lambda r: f"{g(r, 'early_replacement_penalty_ratio'):.2f}"),
    ("dd_method", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'degree_day_method_effect', 'phoenix_sky'):.2f}x"),
    # chapter 3
    ("dc_median_mw", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'dc_hosting_capacity_mw', 'median'):.1f} MW"),
    ("dc_p90_mw", ("FINDINGS.md",),
     lambda r: f"{g(r, 'dc_hosting_capacity_mw', 'p90'):.1f} MW"),
    ("dc_max_mw", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'dc_hosting_capacity_mw', 'max'):.1f} MW"),
    ("dc_25mw_share", ("README.md", "FINDINGS.md"),
     lambda r: pct(g(r, "share_of_feeders_hosting_size", "25MW"))),
    ("dc_10mw_share", ("FINDINGS.md",),
     lambda r: pct(g(r, "share_of_feeders_hosting_size", "10MW"))),
    ("dc_voltage_binding", ("FINDINGS.md",),
     lambda r: pct(g(r, "dc_binding_constraint_mix", "voltage"))),
    ("completion_5yr", ("README.md", "FINDINGS.md"),
     lambda r: pct(g(r, "generation_completion_probability", "within_5_years"), 1)),
    ("curtail_f30_hours", ("FINDINGS.md",),
     lambda r: f"about {g(r, 'curtailment_hours_per_design_day', 'f30'):.0f} of the 24 hours"),
    ("lbnl_rows", ("README.md", "FINDINGS.md"),
     lambda r: f"{sum(g(r, 'lbnl_project_type_counts').values()):,}"),
    # chapter 4
    ("hp_first_share", ("FINDINGS.md",),
     lambda r: pct(g(r, "which_load_saturates_first", "hp"))),
    ("baseline_violated", ("README.md", "FINDINGS.md"),
     lambda r: pct(g(r, "baseline_scenario_already_violated_share"))),
    ("dc_zeroed", ("FINDINGS.md",),
     lambda r: pct(g(r, "dc_capacity_zeroed_share"))),
    ("joint_median", ("FINDINGS.md",),
     lambda r: f"{g(r, 'saturation_alone_vs_stacked', 'joint_trajectory_median'):.1f}%"),
    ("no_interaction_median", ("FINDINGS.md",),
     lambda r: f"{g(r, 'saturation_alone_vs_stacked', 'no_interaction_joint_median'):.1f}%"),
    ("shrink_p90", ("FINDINGS.md",),
     lambda r: pct(g(r, "capacity_shrinkage_from_co_occurrence", "hp_shrink_p90"))),
    ("h1_dc_median", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'h1_spillover_to_point_load_headroom', 'median_diff'):+.0f} kW"),
    ("h1_dc_ci", ("FINDINGS.md",),
     lambda r: (f"95% CI {g(r, 'h1_spillover_to_point_load_headroom', 'ci_low'):.0f} to "
                f"{g(r, 'h1_spillover_to_point_load_headroom', 'ci_high'):.0f} kW")),
    ("h1_dc_mde", ("FINDINGS.md",),
     lambda r: f"{g(r, 'h1_spillover_to_point_load_headroom', 'mde_units'):.0f} kW"),
    ("h1_hp_median", ("README.md", "FINDINGS.md"),
     lambda r: f"median {g(r, 'h1_spillover_to_heat_pump_capacity', 'median_diff'):+.1f} points"),
    ("h1_hp_share_pos", ("FINDINGS.md",),
     lambda r: f"{pct(g(r, 'h1_spillover_to_heat_pump_capacity', 'share_positive'))} of feeders gain"),
    ("h1_hp_share_neg", ("FINDINGS.md",),
     lambda r: f"{pct(g(r, 'h1_spillover_to_heat_pump_capacity', 'share_negative'))} lose"),
    ("h1_hp_p", ("FINDINGS.md",),
     lambda r: f"p = {g(r, 'h1_spillover_to_heat_pump_capacity', 'p_value'):.1e}"),
    ("h1_hp_mde", ("FINDINGS.md",),
     lambda r: f"{g(r, 'h1_spillover_to_heat_pump_capacity', 'mde_units'):.1f} points"),
    ("h1_worst_share", ("FINDINGS.md",),
     lambda r: f"{pct(g(r, 'h1_spillover_under_adversarial_mix', 'share_positive'))} of feeders gaining"),
    ("h1_price_share", ("FINDINGS.md",),
     lambda r: f"{pct(g(r, 'h1_under_price_based_flexibility', 'share_positive'))} of feeders gaining"),
    ("fx_h1_worst", ("FALSIFICATION.md",),
     lambda r: f"{pct(g(r, 'h1_spillover_under_adversarial_mix', 'share_positive'))} of feeders still gain"),
    ("fx_h1_price", ("FALSIFICATION.md",),
     lambda r: f"{pct(g(r, 'h1_under_price_based_flexibility', 'share_positive'))} of feeders still gain"),
    ("xval_stack", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'stacking_cross_validation_max_abs_diff'):.0e}"),
    # chapter 5
    ("flex_managed_kw", ("FINDINGS.md",),
     lambda r: f"{g(r, 'firm_headroom_gain_kw', 'managed_charging'):+.0f} kW"),
    ("flex_tou_kw", ("FINDINGS.md",),
     lambda r: f"{g(r, 'firm_headroom_gain_kw', 'tou_randomized_start'):+.0f} kW"),
    ("flex_hp_kw", ("FINDINGS.md",),
     lambda r: f"{g(r, 'firm_headroom_gain_kw', 'hp_preheat'):+.0f} kW"),
    ("flex_tou_cost", ("FINDINGS.md",),
     lambda r: f"${g(r, 'cost_per_kw_firm_year', 'tou_randomized_start'):.1f} per kW-year"),
    ("flex_managed_cost", ("FINDINGS.md",),
     lambda r: f"${g(r, 'cost_per_kw_firm_year', 'managed_charging'):.1f} per kW-year"),
    ("metric_same_winner", ("FINDINGS.md",),
     lambda r: pct(g(r, "metric_choice_agreement", "share_of_feeders_same_winner"))),
    # chapter 6
    ("h2_coef", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'h2_panel_regression', 'coef'):.2f} log points"),
    ("h2_ci", ("README.md", "FINDINGS.md"),
     lambda r: (f"95% CI {g(r, 'h2_panel_regression', 'ci_low'):.2f} to "
                f"{g(r, 'h2_panel_regression', 'ci_high'):.2f}")),
    ("stagger_single", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'staggered_vs_single_boundary_tou', 'median_saturation_single_pct'):.1f}%"),
    ("stagger_stag", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'staggered_vs_single_boundary_tou', 'median_saturation_staggered_pct'):.1f}%"),
    ("stagger_gain", ("FINDINGS.md",),
     lambda r: f"{g(r, 'staggering_capacity_gain', 'median_diff'):+.1f} points"),
    # falsification record
    ("fx_tau_envelope", ("FALSIFICATION.md",),
     lambda r: f"Kendall tau {g(r, 'zone_ranking_stability', 'leaky_envelope', 'kendall_tau'):.2f}"),
    ("fx_tau_cheap_elec", ("FALSIFICATION.md",),
     lambda r: f"{g(r, 'zone_ranking_stability', 'cheap_electricity', 'kendall_tau'):.2f} under cheap electricity"),
    ("fx_attrition", ("FALSIFICATION.md",),
     lambda r: (f"{g(r, 'attrition_sensitivity', 'x1.0', 'expected_online_5yr_gw'):.1f} GW to "
                f"{g(r, 'attrition_sensitivity', 'x2.0', 'expected_online_5yr_gw'):.1f} GW")),
    # analyst-choice robustness (track R.1)
    ("rb_held", ("FALSIFICATION.md", "README.md"),
     lambda r: (f"held in {min(v['held_in'] for v in g(r, 'robustness_direction_verdicts').values())}"
                f" of {len(g(r, 'robustness_by_variant'))} variants")),
    ("rb_xfmr12_ev", ("README.md", "FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'robustness_by_variant', 'xfmr_limit_1.2', 'ev_unmanaged_median'):.1f}%"),
    ("rb_base_ev", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'ev_unmanaged_median'):.1f}% |"),
    ("rb_ev_span", ("FALSIFICATION.md",),
     lambda r: "{:.1f}% to {:.1f}%".format(*g(r, "robustness_level_spans", "ev_unmanaged_median"))),
    ("rb_tou_span", ("FALSIFICATION.md",),
     lambda r: "{:.1f}% to {:.1f}%".format(*g(r, "robustness_level_spans", "ev_timer_median"))),
    ("rb_base_dc", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'dc_median_mw'):.1f} MW |"),
    ("rb_dc_span", ("FALSIFICATION.md", "FINDINGS.md"),
     lambda r: "{:.1f} MW to {:.1f} MW".format(*g(r, "robustness_level_spans", "dc_median_mw"))),
    ("rb_base_h1", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'h1_dc_median_kw'):+.0f} kW |"),
    ("rb_h1_span", ("FALSIFICATION.md",),
     lambda r: "{:+.0f} kW to {:+.0f} kW".format(*g(r, "robustness_level_spans", "h1_dc_median_kw"))),
    ("rb_base_stag", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'stagger_gain_median'):+.1f} points |"),
    ("rb_stag_span", ("FALSIFICATION.md",),
     lambda r: "{:+.1f} to {:+.1f} points".format(*g(r, "robustness_level_spans", "stagger_gain_median"))),
    ("rb_resampled_stag", ("FALSIFICATION.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'robustness_by_variant', 'resampled_population', 'stagger_gain_median'):+.1f} points"),
    ("rb_resampled_stag_share", ("FALSIFICATION.md",),
     lambda r: f"on only {pct(g(r, 'robustness_by_variant', 'resampled_population', 'stagger_share_positive'))} of feeders"),
]

# findings-table rows: (result name, label that must precede it in the README table row)
LABELS = [
    ("dc_hosting_capacity_mw", "modeled"),
    ("ev_saturation_median_by_strategy", "modeled"),
    ("breakeven_elec_price_by_zone", "modeled"),
    ("generation_completion_probability", "measured"),
    ("h1_spillover_to_point_load_headroom", "modeled"),
    ("h2_panel_regression", "modeled"),
    ("staggered_vs_single_boundary_tou", "modeled"),
    ("lbnl_project_type_counts", "measured"),
]

REQUIRED = {
    "README.md": [
        "independent personal project",
        "not affiliated with, sponsored by, endorsed by, or produced on behalf of "
        "PPL Electric Utilities",
        "uses only public data",
        "Edmunds et al. (2021)", "Damianakis et al. (2023)",
        "Gillingham & Palmer (2014)", "Synapse",
        "arXiv 2510.11476", "arXiv 2604.05376", "arXiv 2609.03030",
        "steady-state", "synthetic feeder population",
        "no git credentials", "secondary outcome", "primary one (heat pump capacity)",
    ],
    "FINDINGS.md": [
        "Edmunds et al. (2021)", "Damianakis et al. (2023)",
        "Scope conditions", "steady-state", "not a population-weighted national average",
        "identity", "BLOCKED", "nameplate", "pre-registered primary outcome",
        "secondary outcome",
    ],
    "FALSIFICATION.md": [
        "Rescoped in place", "nameplate-limit number", "Errors caught before publication",
    ],
}

FORBIDDEN = [
    r"\bfirst to\b", r"\bnovel finding\b", r"\bfor the first time\b", r"\bwe discovered\b",
    r"\bproves?\b", r"\bguaranteed?\b", r"\bunprecedented\b", r"\bdefinitively\b",
    r"\bfills? (a|the) gap\b",
]


def check(readme: Path | None = None, findings: Path | None = None,
          results: dict | None = None, falsification: Path | None = None) -> list[str]:
    docs = {"README.md": readme or ROOT / "README.md",
            "FINDINGS.md": findings or ROOT / "FINDINGS.md",
            "FALSIFICATION.md": falsification or ROOT / "FALSIFICATION.md"}
    raw = {k: Path(v).read_text() for k, v in docs.items()}
    text = {k: norm(v) for k, v in raw.items()}
    res = results if results is not None else load_results()
    errors = []

    for cid, where, fn in FIGURES:
        try:
            want = fn(res)
        except (KeyError, TypeError, IndexError) as exc:
            errors.append(f"[figure] {cid}: cannot recompute from results ({exc!r})")
            continue
        for d in where:
            if norm(want) not in text[d]:
                errors.append(f"[figure] {cid}: '{want}' not found in {d}")

    for name, label in LABELS:
        if name not in res:
            errors.append(f"[label] {name}: missing from results")
            continue
        prov = res[name]["provenance"]
        if prov != label:
            errors.append(f"[label] {name}: README says {label}, results say {prov}")
        row = re.search(r"\|[^\n]*`" + re.escape(name) + r"`[^\n]*\|", raw["README.md"])
        if not row:
            errors.append(f"[label] {name}: no findings-table row cites it")
        elif f"| {label} |" not in row.group(0):
            errors.append(f"[label] {name}: table row does not carry '| {label} |'")

    for d, phrases in REQUIRED.items():
        for ph in phrases:
            if norm(ph) not in text[d]:
                errors.append(f"[required] {d}: missing '{ph}'")

    for d in docs:
        scan = norm(strip_not_claimed(raw[d])).lower()
        for pat in FORBIDDEN:
            m = re.search(pat, scan)
            if m:
                ctx = scan[max(0, m.start() - 40): m.end() + 40]
                errors.append(f"[forbidden] {d}: '{m.group(0)}' outside a Not-claimed "
                              f"blockquote: ...{ctx}...")

    # the H2 coefficient may never be quoted without its interval
    coef = f"{g(res, 'h2_panel_regression', 'coef'):.2f} log points"
    ci = (f"95% CI {g(res, 'h2_panel_regression', 'ci_low'):.2f} to "
          f"{g(res, 'h2_panel_regression', 'ci_high'):.2f}")
    for d in docs:
        n_coef = text[d].count(norm(coef))
        n_ci = text[d].count(norm(ci))
        if n_coef > n_ci:
            errors.append(f"[h2] {d}: coefficient quoted {n_coef}x but its CI only {n_ci}x")

    for fig in re.findall(r"figures/[\w\-]+\.png", raw["README.md"]):
        if not (ROOT / fig).exists():
            errors.append(f"[figure-file] {fig} referenced in README but missing")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=None, help="alternate README path")
    ap.add_argument("--findings", default=None, help="alternate FINDINGS path")
    a = ap.parse_args()
    errs = check(Path(a.docs) if a.docs else None, Path(a.findings) if a.findings else None)
    n = len(FIGURES) + len(LABELS) + sum(len(v) for v in REQUIRED.values())
    if errs:
        print(f"check_claims: {len(errs)} problem(s)")
        for e in errs:
            print("  " + e)
        return 1
    print(f"check_claims: OK ({len(FIGURES)} figures, {len(LABELS)} provenance labels, "
          f"{sum(len(v) for v in REQUIRED.values())} required phrases, "
          f"{len(FORBIDDEN)} forbidden patterns; {n} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
