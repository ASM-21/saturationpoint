#!/usr/bin/env python3
"""Fail the build when the prose stops being true.

Four classes of check, all run against WHITESPACE-NORMALIZED document text (markdown
wraps lines and blockquotes add "> " prefixes, so a raw substring check silently never
matches a phrase that spans a line break; that bug hid a failed correction in an earlier
repo of the author's and is the reason for the normalization):

1. FIGURES   every number quoted in README.md / FINDINGS.md / FALSIFICATION.md and
             docs/practitioner-brief.md is recomputed from results/*.json and must
             appear, formatted exactly, in the named document. The real-feeder table in FALSIFICATION.md is rebuilt row by
             row from results/realfeeders.json, so every cell is checked.
2. LABELS    every findings-table row states whether its number is measured or modeled,
             and the label must match the provenance field in results/*.json.
3. REQUIRED  the employer-independence disclaimer, the prior-art attributions and the
             load-bearing scope caveats must be present. Deleting any of them fails.
4. FORBIDDEN overclaiming language may appear only inside a blockquote that opens with
             "> **Not claimed" (the place the repo lists what it does not claim). This
             scan also covers LITERATURE.md and both files under docs/.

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


WORDS = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
         7: "seven"}


def v2_summary(r):
    return g(r, "real_vs_synthetic_ev_saturation", "summary")


def v2_ev(r, key):
    return g(r, "real_feeder_ev_saturation", key)


def v2_tested_shares(r):
    return {k: v["share_unmanaged"]["median"] for k, v in g(r, "real_feeder_ev_saturation").items()}


def v2_z4(r, *path):
    return g(r, "real_vs_synthetic_ev_saturation", "synthetic_zone4", *path)


def v2_before_cell(b) -> str:
    parts = []
    n = b["service_areas_over_nameplate"]
    if n:
        parts.append(f"{n} service area{'s' if n != 1 else ''} over nameplate")
    line = b["max_rated_primary_line_loading"]
    if line is not None and line > 1.0:
        parts.append(f"a rated primary line at {pct(line)}")
    n = b["customer_nodes_below_0_95"]
    if n:
        parts.append(f"{n:,} customer node{'s' if n != 1 else ''} below 0.95 pu")
    if not parts:
        parts.append("within every limit; most loaded service area at "
                     f"{pct(b['max_service_area_loading'], 1)} of nameplate")
    return "; ".join(parts)


def v2_table_rows(r) -> list[str]:
    """The FALSIFICATION.md section 3 table, rebuilt from results: every cell is checked."""
    struct = g(r, "real_feeder_structure")
    before = g(r, "real_feeder_before_any_ev")
    ev = g(r, "real_feeder_ev_saturation")
    keys = [k for k in struct if k in ev] + [k for k in struct if k not in ev]
    rows = []
    for k in keys:
        st, b = struct[k], before[k]
        name = k if st["voltage_class"] == "12.47 kV" else f"{k} ({st['voltage_class']})"
        cust = (f"{st['customers']:,}" if st["customers"] is not None
                else f"not in the model ({st['customer_sites']:,} load points)")
        cells = [name, cust, v2_before_cell(b)]
        if k in ev:
            e = ev[k]
            cells.append(f"{e['first_unmanaged']['median']:.1f}%"
                         if e["first_violation_defined"] else "undefined")
            cells += [f"{e[c]['median']:.1f}%"
                      for c in ("share_unmanaged", "share_tou_timer", "share_staggered")]
        else:
            cells += [f"not run ({st['note']})", "", "", ""]
        rows.append("| " + " | ".join(cells) + " |")
    z = g(r, "real_vs_synthetic_ev_saturation", "synthetic_zone4")
    rows.append("| " + " | ".join([
        f"Synthetic zone 4, median ({z['first_unmanaged']['n']} feeders)", "",
        "every limit at 95% or less (the population's screen)",
        f"{z['first_unmanaged']['median']:.1f}%", f"{z['share_unmanaged']['median']:.1f}%",
        f"{z['share_tou_timer']['median']:.1f}%", f"{z['share_staggered']['median']:.1f}%"])
        + " |")
    return rows


def v2_over_parts(r) -> str:
    before = g(r, "real_feeder_before_any_ev").values()
    over = [b for b in before if b["over_a_limit_before_any_ev"]]
    a = sum(1 for b in over if b["service_areas_over_nameplate"])
    v = sum(1 for b in over if b["customer_nodes_below_0_95"])
    line = sum(1 for b in over if (b["max_rated_primary_line_loading"] or 0) > 1.0)
    return (f"service transformers above nameplate on {WORDS[a]} of them, customers below "
            f"0.95 pu on {WORDS[v]}, and a rated primary line on {WORDS[line]}")


def v2_j1_first(r) -> str:
    j1 = v2_ev(r, "EPRI J1")["first_unmanaged"]
    n = r["real_feeder_ev_saturation"]["inputs"]["n_draws"]
    return (f"{j1['median']:.1f}% adoption (median of {n} draws, range {j1['min']:.1f}% to "
            f"{j1['max']:.1f}%)")


# ---------------------------------------------------------------- v1.2.0 helpers
R2_ROWS = (("nameplate", "Nameplate kVA (the headline)"),
           ("pct120", "Flat 120% of nameplate"),
           ("normal_life", "C57.91 normal life"),
           ("gassing", "C57.91 gassing limit"))


def r2(r, crit, *path):
    return g(r, "saturation_under_thermal_limits", crit, *path)


def r2_table_rows(r) -> list[str]:
    """The FALSIFICATION.md R.2 table, rebuilt from results: every cell is checked."""
    rows = []
    for crit, label in R2_ROWS:
        d = g(r, "saturation_under_thermal_limits", crit)
        rows.append("| " + " | ".join([
            label, f"{d['ev_unmanaged_median']:.1f}%", f"{d['ev_tou_timer_median']:.1f}%",
            f"{d['hp_median']:.1f}%", pct(d["timer_below_unmanaged_share"]),
            pct(d["ev_unmanaged_no_limit_by_100pct_share"]),
            pct(d["ev_unmanaged_transformer_binding_share"])]) + " |")
    return rows


def h48(r, *path):
    return g(r, "h1_aware_coordination_heat_pump_capacity", *path)


def h48_predictions(r) -> list[str]:
    p = g(r, "h1_aware_coordination_predictions")
    keys = ("P1_fewer_losers_and_less_ev_in_hp_peak", "P2_positive_significant_median",
            "P3_transformer_gains_on_at_least_as_many")
    failed = [str(i + 1) for i, k in enumerate(keys) if not p[k]]
    held = [str(i + 1) for i, k in enumerate(keys) if p[k]]

    def phrase(nums, verb):
        if not nums:
            return None
        if len(nums) == 1:
            return f"prediction {nums[0]} {verb}"
        return f"predictions {' and '.join(nums)} {verb}"
    return [x for x in (phrase(failed, "failed"), phrase(held, "held")) if x]


def nonzero_or_none(share) -> str:
    return "none" if share == 0 else pct(share)


V3_RUNS = (("protocol", "Baltimore profile (the V.2 protocol)"),
           ("climate", "Houston profile (Austin's climate zone)"),
           ("native", "its own August load shapes, summer only"))


def v3(r, mode, *path):
    return g(r, "smartds_ev_saturation", mode, *path)


def v3c(r, mode, *path):
    return g(r, "smartds_vs_synthetic", mode, *path)


def sat_cell(v) -> str:
    return "none by 100%" if v >= 100.0 else f"{v:.1f}%"


def v3_table_rows(r) -> list[str]:
    """The FALSIFICATION.md V.3 table, rebuilt from results."""
    rows = []
    for mode, label in V3_RUNS:
        e, c = g(r, "smartds_ev_saturation", mode), g(r, "smartds_vs_synthetic", mode)
        b = g(r, "smartds_before_any_ev", mode)
        q = c["synthetic_share_unmanaged"]
        rows.append("| " + " | ".join([
            label, v2_before_cell(b),
            sat_cell(e["first_unmanaged"]["median"]) if e["first_violation_defined"]
            else "undefined",
            sat_cell(e["share_unmanaged"]["median"]), sat_cell(e["share_tou_timer"]["median"]),
            sat_cell(e["share_staggered"]["median"]),
            f"{c['comparator']}: {q['p25']:.1f}% to {q['p75']:.0f}%",
            f"{c['share_unmanaged_percentile']:.0f}th"]) + " |")
    return rows


def us(r, *path):
    return g(r, "ev_model_vs_us_field_data", *path)


def cop(r, t, k):
    return g(r, "hp_model_vs_field_cop", t, k)


# the practitioner brief quotes a few headline numbers; each is checked like the README's
BRIEF = "docs/practitioner-brief.md"
POSITIONING = "docs/academic-positioning.md"

# (id, documents it must appear in, function(results) -> exact string)
FIGURES = [
    ("n_feeders", ("README.md", "FINDINGS.md"), lambda r: "300 feeders"),
    ("acn_sessions", ("README.md",), lambda r: "49,864 charging sessions"),
    # chapter 1
    ("ev_sat_unmanaged", ("README.md", "FINDINGS.md", "FALSIFICATION.md", BRIEF),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'unmanaged'):.1f}%"),
    ("ev_sat_tou_timer", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'tou_timer'):.1f}%"),
    ("ev_sat_managed", ("FINDINGS.md",),
     lambda r: f"{g(r, 'ev_saturation_median_by_strategy', 'managed'):.1f}%"),
    ("tou_worse_share", ("README.md", "FINDINGS.md", BRIEF),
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
    ("be_price_z5", ("README.md", "FINDINGS.md", BRIEF),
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
    ("dc_median_mw", ("README.md", "FINDINGS.md", "FALSIFICATION.md", BRIEF),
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
    ("completion_5yr", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: pct(g(r, "generation_completion_probability", "within_5_years"), 1)),
    ("curtail_f30_hours", ("FINDINGS.md", BRIEF),
     lambda r: f"about {g(r, 'curtailment_hours_per_design_day', 'f30'):.0f} of the 24 hours"),
    ("lbnl_rows", ("README.md", "FINDINGS.md"),
     lambda r: f"{sum(g(r, 'lbnl_project_type_counts').values()):,}"),
    # chapter 4
    ("hp_first_share", ("FINDINGS.md",),
     lambda r: pct(g(r, "which_load_saturates_first", "hp"))),
    ("baseline_violated", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: pct(g(r, "baseline_scenario_already_violated_share"))),
    ("dc_zeroed", ("FINDINGS.md",),
     lambda r: pct(g(r, "dc_capacity_zeroed_share"))),
    ("joint_median", ("FINDINGS.md",),
     lambda r: f"{g(r, 'saturation_alone_vs_stacked', 'joint_trajectory_median'):.1f}%"),
    ("no_interaction_median", ("FINDINGS.md",),
     lambda r: f"{g(r, 'saturation_alone_vs_stacked', 'no_interaction_joint_median'):.1f}%"),
    ("shrink_p90", ("FINDINGS.md",),
     lambda r: pct(g(r, "capacity_shrinkage_from_co_occurrence", "hp_shrink_p90"))),
    ("h1_dc_median", ("README.md", "FINDINGS.md", BRIEF),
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
    ("flex_tou_cost", ("FINDINGS.md", BRIEF),
     lambda r: f"${g(r, 'cost_per_kw_firm_year', 'tou_randomized_start'):.1f} per kW-year"),
    ("flex_managed_cost", ("FINDINGS.md", BRIEF),
     lambda r: f"${g(r, 'cost_per_kw_firm_year', 'managed_charging'):.1f} per kW-year"),
    # track 5.6: chapter 5 discounted by phantomload's measured residential realisation
    ("dr_real_mean", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{100 * r['retained_gain_at_measured_realisation']['inputs']['anchors']['mean']:.1f}%"),
    ("dr_real_range", ("FINDINGS.md",),
     lambda r: (lambda a: f"{100 * a['low']:.1f}% in {a['low_year']} to "
                          f"{100 * a['high']:.1f}% in {a['high_year']}")(
         r["retained_gain_at_measured_realisation"]["inputs"]["anchors"])),
    ("dr_managed_retained", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: (lambda ci: f"keeps {pct(g(r, 'retained_gain_at_measured_realisation', 'retained', 'managed_charging', '0.429'))} of its firm "
                           f"headroom gain (95% CI {pct(ci[0])} to {pct(ci[1])})")(
         g(r, "retained_gain_at_measured_realisation", "ci95_at_mean", "managed_charging"))),
    ("dr_tou_retained", ("FINDINGS.md",),
     lambda r: (lambda ci: f"randomized start {pct(g(r, 'retained_gain_at_measured_realisation', 'retained', 'tou_randomized_start', '0.429'))} "
                           f"({pct(ci[0])} to {pct(ci[1])})")(
         g(r, "retained_gain_at_measured_realisation", "ci95_at_mean", "tou_randomized_start"))),
    ("dr_gains_at_mean", ("FINDINGS.md",),
     lambda r: f"{g(r, 'firm_gain_by_responder_share', 'managed_charging', '0.429'):+.0f} kW "
               f"against {g(r, 'firm_gain_by_responder_share', 'tou_randomized_start', '0.429'):+.0f} kW"),
    ("dr_costs_at_mean", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"${g(r, 'cost_per_kw_firm_year_by_responder_share', 'managed_charging', '0.429'):.1f} per kW-firm-year against "
               f"${g(r, 'cost_per_kw_firm_year_by_responder_share', 'tou_randomized_start', '0.429'):.1f}"),
    ("dr_beat_full_tou", ("FINDINGS.md",),
     lambda r: f"{100 * g(r, 'delivered_flexibility_predictions', 'managed_share_to_beat_full_tou'):.1f}% of enrolled vehicles"),
    ("dr_keep_positive", ("FINDINGS.md",),
     lambda r: (lambda k: f"{pct(k['managed_charging'])} (managed) and "
                          f"{pct(k['tou_randomized_start'])} (randomized start)")(
         g(r, "delivered_flexibility_predictions", "feeders_keeping_a_positive_gain"))),
    ("metric_same_winner", ("FINDINGS.md",),
     lambda r: pct(g(r, "metric_choice_agreement", "share_of_feeders_same_winner"))),
    # chapter 6
    ("h2_coef", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: f"{g(r, 'h2_panel_regression', 'coef'):.2f} log points"),
    ("h2_ci", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: (f"95% CI {g(r, 'h2_panel_regression', 'ci_low'):.2f} to "
                f"{g(r, 'h2_panel_regression', 'ci_high'):.2f}")),
    ("stagger_single", ("README.md", "FINDINGS.md"),
     lambda r: f"{g(r, 'staggered_vs_single_boundary_tou', 'median_saturation_single_pct'):.1f}%"),
    ("stagger_stag", ("README.md", "FINDINGS.md", BRIEF),
     lambda r: f"{g(r, 'staggered_vs_single_boundary_tou', 'median_saturation_staggered_pct'):.1f}%"),
    ("stagger_gain", ("FINDINGS.md",),
     lambda r: f"{g(r, 'staggering_capacity_gain', 'median_diff'):+.1f} points"),
    # added after the October 2026 literature review
    ("delay_600_peak", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'randomized_delay_peak_ratio', 'delay_600s'):.2f}x"),
    ("delay_600_ramp_cut", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{pct(1 - g(r, 'randomized_delay_ramp_ratio', 'delay_600s'))} of the switch-on step"),
    ("delay_600_worse", ("FINDINGS.md",),
     lambda r: f"{pct(g(r, 'randomized_delay_share_worse', 'delay_600s'))} of feeders"),
    ("delay_3600_peak", ("FINDINGS.md",),
     lambda r: f"{g(r, 'randomized_delay_peak_ratio', 'delay_3600s'):.2f}x"),
    ("delay_parity", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'randomized_delay_needed_for_parity') / 3600:.0f} hours"),
    ("fuel_propane_z5", ("FINDINGS.md",),
     lambda r: f"{g(r, 'payback_by_displaced_fuel', 'propane', 'median_payback_yr_by_zone', '5'):.1f} years"),
    ("fuel_oil_z5", ("FINDINGS.md",),
     lambda r: f"{g(r, 'payback_by_displaced_fuel', 'fuel_oil', 'median_payback_yr_by_zone', '5'):.1f} years"),
    ("fuel_resistance_z5", ("FINDINGS.md",),
     lambda r: f"{g(r, 'payback_by_displaced_fuel', 'electric_resistance', 'median_payback_yr_by_zone', '5'):.1f} years"),
    ("lbnl_rep_operational", ("FINDINGS.md",),
     lambda r: pct(g(r, "lbnl_headline_replication", "operational_share_of_capacity"), 1)),
    ("lbnl_rep_withdrawn", ("FINDINGS.md",),
     lambda r: pct(g(r, "lbnl_headline_replication", "withdrawn_share_of_capacity"), 1)),
    ("lbnl_rep_active", ("FINDINGS.md",),
     lambda r: pct(g(r, "lbnl_headline_replication", "active_share_of_capacity"), 1)),
    ("h1_mech_unmanaged", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: pct(g(r, "h1_mechanism_ev_energy_in_heat_pump_peak_hours", "median_share_unmanaged"), 1)),
    ("h1_mech_managed", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: pct(g(r, "h1_mechanism_ev_energy_in_heat_pump_peak_hours", "median_share_managed"), 1)),
    ("h1_mech_overnight", ("FINDINGS.md",),
     lambda r: (f"{pct(g(r, 'h1_mechanism_ev_energy_in_heat_pump_peak_hours', 'share_hp_binding_overnight_unmanaged'))} to "
                f"{pct(g(r, 'h1_mechanism_ev_energy_in_heat_pump_peak_hours', 'share_hp_binding_overnight_managed'))}")),
    ("h2_convention_range", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: "{:.2f} to {:.2f} log points".format(
         min(v["coef"] for v in g(r, "h2_by_balancing_convention").values()),
         max(v["coef"] for v in g(r, "h2_by_balancing_convention").values()))),
    ("h2_nongen", ("FINDINGS.md",),
     lambda r: "{:.2f} (95% CI {:.2f} to {:.2f})".format(
         *(g(r, "h2_by_bus_type", "counterparty", "at_buses_without_generation", k)
           for k in ("coef", "ci_low", "ci_high")))),
    ("h2_genbus", ("FINDINGS.md",),
     lambda r: "{:.2f} (95% CI {:.2f} to {:.2f})".format(
         *(g(r, "h2_by_bus_type", "counterparty", "at_generation_buses", k)
           for k in ("coef", "ci_low", "ci_high")))),
    ("h2_headroom_range", ("FINDINGS.md",),
     lambda r: "{:.2f} to {:.2f}".format(
         min(c["coef"] for h in g(r, "h2_by_rating_headroom").values() for c in h.values()),
         max(c["coef"] for h in g(r, "h2_by_rating_headroom").values() for c in h.values()))),
    ("v1_peak_below", ("FINDINGS.md",),
     lambda r: pct(g(r, "population_vs_published_feeder_benchmarks", "peak_mw", "share_below"))),
    ("v1_xfmr_cust_inside", ("FINDINGS.md",),
     lambda r: pct(g(r, "population_vs_published_feeder_benchmarks",
                     "customers_per_service_transformer", "share_inside_published_range"))),
    ("v1_trunk_above", ("FINDINGS.md",),
     lambda r: pct(g(r, "population_vs_published_feeder_benchmarks",
                     "first_trunk_section_ampacity_a", "share_above"))),
    ("rb_trunk400_dc", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"{g(r, 'robustness_by_variant', 'trunk_limit_400a', 'dc_median_mw'):.1f} MW"),
    # real-feeder check (track V.2)
    ("v2_over", ("README.md", "FINDINGS.md", "FALSIFICATION.md"),
     lambda r: (f"{v2_summary(r)['circuits_over_a_limit_before_any_ev']} of "
                f"{v2_summary(r)['circuits_total']}")),
    ("v2_screen", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: ("none" if v2_summary(r)["circuits_passing_population_screen"] == 0
                else f"{v2_summary(r)['circuits_passing_population_screen']} of "
                     f"{v2_summary(r)['circuits_total']}")
     + " would pass the population's screen"),
    ("v2_over_parts", ("FINDINGS.md",), v2_over_parts),
    ("v2_j1_first", ("FINDINGS.md", "FALSIFICATION.md"), v2_j1_first),
    ("v2_j1_first_readme", ("README.md",),
     lambda r: f"comes at {v2_ev(r, 'EPRI J1')['first_unmanaged']['median']:.1f}% adoption"),
    ("v2_j1_maxarea", ("FINDINGS.md",),
     lambda r: (f"most loaded service area is at "
                f"{pct(g(r, 'real_feeder_before_any_ev', 'EPRI J1', 'max_service_area_loading'), 1)}"
                f" of nameplate")),
    ("v2_first_row", ("README.md",),
     lambda r: (f"| {v2_ev(r, 'EPRI J1')['first_unmanaged']['median']:.1f}% vs "
                f"{v2_z4(r, 'first_unmanaged', 'median'):.1f}% |")),
    ("v2_z4_first", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: f"synthetic zone 4 median of {v2_z4(r, 'first_unmanaged', 'median'):.1f}%"),
    ("v2_share_row", ("README.md",),
     lambda r: (f"| {min(v2_tested_shares(r).values()):.1f}% to "
                f"{max(v2_tested_shares(r).values()):.1f}% vs "
                f"{v2_z4(r, 'share_unmanaged', 'median'):.1f}% |")),
    ("v2_share_range", ("README.md",),
     lambda r: (f"{min(v2_tested_shares(r).values()):.1f}% to "
                f"{max(v2_tested_shares(r).values()):.1f}% against a synthetic median of "
                f"{v2_z4(r, 'share_unmanaged', 'median'):.1f}%")),
    ("v2_z4_share", ("FINDINGS.md",),
     lambda r: f"synthetic zone 4 median of {v2_z4(r, 'share_unmanaged', 'median'):.1f}%"),
    ("v2_iqr", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: (f"interquartile range of {v2_z4(r, 'share_unmanaged', 'p25'):.1f}% to "
                f"{v2_z4(r, 'share_unmanaged', 'p75'):.0f}%")),
    ("v2_inside", ("README.md", "FALSIFICATION.md"),
     lambda r: WORDS[sum(1 for v in g(r, "real_vs_synthetic_ev_saturation", "real").values()
                         if v["inside_synthetic_zone4_iqr"])]
     + " of them inside the synthetic interquartile range"),
    ("v2_levels", ("FINDINGS.md",),
     lambda r: "J1 at {:.1f}% and Ckt24 at {:.1f}%".format(
         *(v2_tested_shares(r)[k] for k in ("EPRI J1", "EPRI Ckt24")))),
    ("v2_levels_m1", ("FINDINGS.md",),
     lambda r: f"M1 at {v2_tested_shares(r)['EPRI M1']:.1f}% below it"),
    ("v2_levels_low", ("FINDINGS.md",),
     lambda r: "Ckt5 and IEEE 8500 at {:.1f}% and {:.1f}%".format(
         *(v2_tested_shares(r)[k] for k in ("EPRI Ckt5", "IEEE 8500-node")))),
    ("v2_dir_timer_readme", ("README.md",),
     lambda r: (f"timer direction holds on {v2_summary(r)['timer_below_unmanaged']} of "
                f"{v2_summary(r)['circuits_with_ev_test']}")),
    ("v2_dir_stag_readme", ("README.md",),
     lambda r: (f"staggering direction on {v2_summary(r)['staggered_above_timer']} of "
                f"{v2_summary(r)['circuits_with_ev_test']}")),
    ("v2_dir_timer", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: (f"on {v2_summary(r)['timer_below_unmanaged']} of "
                f"{v2_summary(r)['circuits_with_ev_test']} circuits, against "
                f"{pct(v2_z4(r, 'share_of_feeders_timer_below_unmanaged'))} of synthetic "
                f"zone 4 feeders")),
    ("v2_dir_stag", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: (f"on {v2_summary(r)['staggered_above_timer']} of "
                f"{v2_summary(r)['circuits_with_ev_test']}, against "
                f"{pct(v2_z4(r, 'share_of_feeders_staggered_above_timer'))}")),
    ("v2_kva", ("FINDINGS.md",),
     lambda r: "{} of the {} whose models carry a customer count have more installed service "
               "transformer kVA per customer than any synthetic feeder".format(
         WORDS[sum(1 for v in g(r, "real_feeder_structure").values()
                   if (v["percentile_in_population"]["installed_service_kva_per_customer"]
                       or 0) >= 100.0)],
         WORDS[sum(1 for v in g(r, "real_feeder_structure").values()
                   if v["installed_service_kva_per_customer"] is not None)])),
    ("v2_peak_pct", ("FINDINGS.md",),
     lambda r: "{:.0f}th to {:.0f}th percentile".format(
         min(v["percentile_in_population"]["customer_peak_mw"]
             for v in g(r, "real_feeder_structure").values()),
         max(v["percentile_in_population"]["customer_peak_mw"]
             for v in g(r, "real_feeder_structure").values()))),
    ("v2_j1_span", ("FALSIFICATION.md",),
     lambda r: "{:.1f}% to {:.1f}%".format(v2_ev(r, "EPRI J1")["share_unmanaged"]["min"],
                                          v2_ev(r, "EPRI J1")["share_unmanaged"]["max"])),
    ("v2_held", ("FALSIFICATION.md",),
     lambda r: "{} of {:,} power flows".format(
         sum(v["snapshots_with_controls_held"] for v in g(r, "real_feeder_ev_saturation").values()),
         sum(v["snapshots"] for v in g(r, "real_feeder_ev_saturation").values()))),
    ("v2_8500_unrated", ("FALSIFICATION.md",),
     lambda r: pct(g(r, "real_feeder_before_any_ev", "IEEE 8500-node",
                     "max_unrated_line_loading_at_400a"), 1)),
    ("v1_kva_low", ("FALSIFICATION.md",),
     lambda r: "{:.1f} kVA per customer".format(g(
         r, "population_vs_published_feeder_benchmarks", "installed_kva_per_customer",
         "published_range")[0])),
    ("v2_stub", ("FALSIFICATION.md",),
     lambda r: "no longer than {:g} length units".format(max(
         v["longest_unitless_line_in_file_units"] for k, v in g(r, "real_feeder_structure").items()
         if k not in ("EPRI M1", "EPRI Ckt24")))),
    ("v2_ckt24_tie", ("FALSIFICATION.md",),
     lambda r: "Ckt24's {:g}-unit tie".format(
         g(r, "real_feeder_structure", "EPRI Ckt24", "longest_unitless_line_in_file_units"))),
    # EV model against UK field trials (V.1) and program costs (chapter 5 inputs)
    ("ev_admd_ratio", ("FINDINGS.md",),
     lambda r: pct(g(r, "ev_model_vs_field_trials", "after_diversity_ratio_to_charger_kw",
                     "n_2000"), 1) + " of the mean charger rating"),
    ("ev_plugged_hours", ("FINDINGS.md",),
     lambda r: f"{g(r, 'ev_model_vs_field_trials', 'mean_plugged_hours'):.1f} hours on average"),
    ("ev_sessions", ("FINDINGS.md",),
     lambda r: (f"({g(r, 'ev_model_vs_field_trials', 'mean_charging_hours'):.1f} hours and "
                f"{g(r, 'ev_model_vs_field_trials', 'plugins_per_week'):.1f} plug-ins a week")),
    ("cold_zone_cop", ("FINDINGS.md", "LITERATURE.md"),
     lambda r: "({:.1f} and {:.1f}".format(
         g(r, "realized_vs_rated_cop_by_zone", "6", "seasonal_cop"),
         g(r, "realized_vs_rated_cop_by_zone", "7", "seasonal_cop"))),
    ("managed_cost_assumption", ("FINDINGS.md", "LITERATURE.md"),
     lambda r: "${:.0f} per EV-year".format(
         r["cost_per_kw_firm_year"]["inputs"]["costs"]["managed_charging_usd_per_ev_year"])),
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
    ("rb_xfmr12_ev", ("FALSIFICATION.md",),
     lambda r: f"{g(r, 'robustness_by_variant', 'xfmr_limit_1.2', 'ev_unmanaged_median'):.1f}%"),
    ("rb_base_ev", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'ev_unmanaged_median'):.1f}% |"),
    ("rb_ev_span", ("FALSIFICATION.md",),
     lambda r: "{:.1f}% to {:.1f}%".format(*g(r, "robustness_level_spans", "ev_unmanaged_median"))),
    ("rb_base_tou", ("FALSIFICATION.md",),
     lambda r: f"| {g(r, 'robustness_by_variant', 'base', 'ev_timer_median'):.1f}% |"),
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
    # v1.2.0: the transformer limit as a temperature (track R.2)
    ("r2_ev_normal", ("FINDINGS.md",),
     lambda r: f"reaches {r2(r, 'normal_life', 'ev_unmanaged_median'):.1f}% EV adoption"),
    ("r2_ev_normal_readme", ("README.md",),
     lambda r: f"the median feeder reaches {r2(r, 'normal_life', 'ev_unmanaged_median'):.1f}%"),
    ("r2_ev_row", ("README.md",),
     lambda r: (f"| {r2(r, 'normal_life', 'ev_unmanaged_median'):.1f}% vs "
                f"{r2(r, 'nameplate', 'ev_unmanaged_median'):.1f}% |")),
    ("r2_sens_ev", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: "{:.1f}% to {:.1f}%".format(
         *g(r, "thermal_parameter_sensitivity", "ev_unmanaged_median_range"))),
    ("r2_sens_hp", ("FALSIFICATION.md",),
     lambda r: "{:.1f}% to {:.1f}%".format(
         *g(r, "thermal_parameter_sensitivity", "hp_median_range"))),
    ("r2_ev_gassing", ("FINDINGS.md",),
     lambda r: f"it reaches {r2(r, 'gassing', 'ev_unmanaged_median'):.1f}%"),
    ("r2_ev_120", ("FINDINGS.md",),
     lambda r: f"the earlier sensitivity bound, gives {r2(r, 'pct120', 'ev_unmanaged_median'):.1f}%"),
    ("r2_k", ("FINDINGS.md",),
     lambda r: ("{:.2f} per unit at saturation on the winter day and {:.2f} on the summer "
                "day").format(*(r2(r, "normal_life", "ev_unmanaged_transformer_peak_loading_when_binding", s)
                                for s in ("winter", "summer")))),
    ("r2_k_fx", ("FALSIFICATION.md",),
     lambda r: "{:.2f} per unit in winter and {:.2f} in summer".format(
         *(r2(r, "normal_life", "ev_unmanaged_transformer_peak_loading_when_binding", s)
           for s in ("winter", "summer")))),
    ("r2_hp_normal", ("FINDINGS.md",),
     lambda r: f"{r2(r, 'normal_life', 'hp_median'):.1f}% under the normal-life criterion"),
    ("r2_timer_worse_normal", ("FINDINGS.md",),
     lambda r: (f"worse than unmanaged charging on "
                f"{pct(r2(r, 'normal_life', 'timer_below_unmanaged_share'))} of feeders")),
    ("r2_timer_span", ("FINDINGS.md",),
     lambda r: "{} to {} of feeders".format(
         pct(min(v["timer_below_unmanaged_share"] for v in g(r, "saturation_under_thermal_limits").values())),
         pct(max(v["timer_below_unmanaged_share"] for v in g(r, "saturation_under_thermal_limits").values())))),
    # v1.2.0: coordination that sees heat pump load (track 4.8, pre-registered)
    ("h48_mech_aware", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: pct(g(r, "h1_aware_coordination_mechanism", "median_share_ev_energy_in_hp_peak_hours",
                     "aware_feeder"), 1) + " of winter EV energy"),
    ("h48_losers", ("FINDINGS.md", "FALSIFICATION.md"),
     lambda r: "from {} to {}".format(
         pct(g(r, "h1_aware_coordination_predictions", "share_losing_blind")),
         pct(g(r, "h1_aware_coordination_predictions", "share_losing_aware_feeder")))),
    ("h48_aware_median", ("FINDINGS.md",),
     lambda r: f"leaves the median at {h48(r, 'aware_feeder_vs_unmanaged', 'median_diff'):+.1f} points"),
    ("h48_x_gain", ("FINDINGS.md",),
     lambda r: f"gains it on {pct(h48(r, 'aware_transformer_vs_unmanaged', 'share_positive'))}"),
    ("h48_x_gain_fx", ("FALSIFICATION.md",),
     lambda r: (f"a per-transformer fill gains on "
                f"{pct(h48(r, 'aware_transformer_vs_unmanaged', 'share_positive'))} and costs "
                f"{nonzero_or_none(h48(r, 'aware_transformer_vs_unmanaged', 'share_negative'))}")),
    ("h48_x_lose", ("FINDINGS.md",),
     lambda r: ("costs no feeder any heat pump capacity"
                if h48(r, "aware_transformer_vs_unmanaged", "share_negative") == 0 else
                f"costs {pct(h48(r, 'aware_transformer_vs_unmanaged', 'share_negative'))} of "
                f"feeders some heat pump capacity")),
    ("h48_x_median", ("FINDINGS.md",),
     lambda r: "by {:+.1f} points (95% CI {:.1f} to {:.1f}, p = {:.1e})".format(
         *(h48(r, "aware_transformer_vs_unmanaged", k)
           for k in ("median_diff", "ci_low", "ci_high", "p_value")))),
    ("h48_x_mde", ("FINDINGS.md",),
     lambda r: f"{h48(r, 'aware_transformer_vs_unmanaged', 'mde_units'):.1f}-point minimum detectable effect"),
    ("h48_dc_unmanaged", ("FINDINGS.md",),
     lambda r: (f"frees a median {g(r, 'transformer_coordination_point_load_headroom', 'aware_transformer_vs_unmanaged', 'median_diff'):+.0f} kW"
                " of firm point-load headroom")),
    ("h48_dc_vs_blind", ("FINDINGS.md",),
     lambda r: "the median change is {}: {} of feeders gain and {} lose".format(
         "zero" if g(r, "transformer_coordination_point_load_headroom", "aware_transformer_vs_blind",
                     "median_diff") == 0
         else f"{g(r, 'transformer_coordination_point_load_headroom', 'aware_transformer_vs_blind', 'median_diff'):+.0f} kW",
         pct(g(r, "transformer_coordination_point_load_headroom", "aware_transformer_vs_blind", "share_positive")),
         pct(g(r, "transformer_coordination_point_load_headroom", "aware_transformer_vs_blind", "share_negative")))),
    ("h48_predictions_failed", ("FINDINGS.md",), lambda r: h48_predictions(r)[0]),
    ("h48_predictions_held", ("FINDINGS.md",), lambda r: h48_predictions(r)[-1]),
    ("h48_readme", ("README.md",),
     lambda r: (f"lifts it on {pct(h48(r, 'aware_transformer_vs_unmanaged', 'share_positive'))} of "
                f"feeders and lowers it on "
                f"{nonzero_or_none(h48(r, 'aware_transformer_vs_unmanaged', 'share_negative'))}")),
    ("h48_readme_row", ("README.md",),
     lambda r: (f"| median {h48(r, 'aware_transformer_vs_unmanaged', 'median_diff'):+.1f} points; "
                f"{pct(h48(r, 'aware_transformer_vs_unmanaged', 'share_positive'))} of feeders "
                f"gain, {nonzero_or_none(h48(r, 'aware_transformer_vs_unmanaged', 'share_negative'))}"
                f" lose |")),
    # v1.2.0: one NREL SMART-DS feeder (track V.3)
    ("v3_readme", ("README.md",),
     lambda r: (f"({v3(r, 'protocol', 'share_unmanaged', 'median'):.1f}% against "
                f"{v3c(r, 'protocol', 'synthetic_share_unmanaged', 'median'):.1f}% at more than 5% "
                f"of service transformers)")),
    ("v3_readme_row", ("README.md",),
     lambda r: (f"| {v3(r, 'protocol', 'share_unmanaged', 'median'):.1f}% vs "
                f"{v3c(r, 'protocol', 'synthetic_share_unmanaged', 'median'):.1f}% |")),
    ("v3_levels", ("FINDINGS.md",),
     lambda r: ("first violation at {:.1f}% adoption and the 5% criterion at {:.1f}% (medians of "
                "{} draws)").format(v3(r, "protocol", "first_unmanaged", "median"),
                                    v3(r, "protocol", "share_unmanaged", "median"),
                                    r["smartds_ev_saturation"]["inputs"]["n_draws"])),
    ("v3_pctile", ("FINDINGS.md",),
     lambda r: f"the second at the {v3c(r, 'protocol', 'share_unmanaged_percentile'):.0f}th percentile"),
    ("v3_climate_pctile", ("FINDINGS.md",),
     lambda r: f"sits at the {v3c(r, 'climate', 'share_unmanaged_percentile'):.0f}th percentile"),
    ("v3_native", ("FINDINGS.md",),
     lambda r: ("no limit is reached by 100% adoption"
                if v3(r, "native", "share_unmanaged", "median") >= 100.0 else
                f"the 5% criterion is reached at {v3(r, 'native', 'share_unmanaged', 'median'):.1f}%")),
    ("v3_customers", ("FINDINGS.md",),
     lambda r: f"{g(r, 'smartds_structure', 'customers'):,} customers"),
    ("v3_maxarea", ("FINDINGS.md",),
     lambda r: (f"its most loaded transformer sits at "
                f"{pct(g(r, 'smartds_before_any_ev', 'protocol', 'max_service_area_loading'))} of "
                f"nameplate")),
    ("v3_kva", ("FINDINGS.md",),
     lambda r: ("installs more transformer kVA per customer than any synthetic feeder"
                if g(r, "smartds_structure", "percentile_in_population",
                     "installed_service_kva_per_customer") >= 100.0
                else "installs less transformer kVA per customer than some synthetic feeders")),
    ("v3_directions", ("FINDINGS.md",),
     lambda r: ("in all three runs" if all(
         v3(r, m, "timer_below_unmanaged") and v3(r, m, "staggered_above_timer")
         for m, _ in V3_RUNS) else "not in every run")),
    ("v3_test", ("FINDINGS.md",),
     lambda r: ("On this one feeder the test is met"
                if v3c(r, "claim_13_falsification_test", "met")
                else "On this one feeder the test is not met")),
    # v1.2.0: the EV model and the COP curve against US and Canadian field data (V.1)
    ("us_peak_share", ("FINDINGS.md",),
     lambda r: (f"close to the {pct(us(r, 'field', 'peak_share_of_session_kw_no_tou'), 1)} of charger "
                f"power the US EV Project measured")),
    ("us_peak_hour", ("FINDINGS.md",),
     lambda r: (f"falls in the {us(r, 'peak_hour_unmanaged', 'winter_day')}:00 hour of the winter "
                f"design day against the project's {us(r, 'field', 'weekday_peak_hour_no_tou')}:00 hour")),
    ("us_connected", ("FINDINGS.md",),
     lambda r: f"the EV Project's {us(r, 'field', 'connected_hours_mean'):.1f} hours per event"),
    ("us_fx_row", ("FALSIFICATION.md",),
     lambda r: (f"peaks in the {us(r, 'peak_hour_unmanaged', 'winter_day')}:00 hour at "
                f"{pct(us(r, 'peak_share_of_session_kw_unmanaged'), 1)} of charger power; EV Project "
                f"homes without a TOU rate peaked in the {us(r, 'field', 'weekday_peak_hour_no_tou')}:00 "
                f"hour at {pct(us(r, 'field', 'peak_share_of_session_kw_no_tou'), 1)}")),
    ("us_lit", ("LITERATURE.md",),
     lambda r: (f"{pct(us(r, 'peak_share_of_session_kw_unmanaged'), 1)} of charger power, against the "
                f"{us(r, 'field', 'weekday_peak_hour_no_tou')}:00 hour and "
                f"{pct(us(r, 'field', 'peak_share_of_session_kw_no_tou'), 1)}")),
    ("hp_cop_cold", ("FINDINGS.md",),
     lambda r: (f"measured a COP of {cop(r, '-21.1C', 'measured_cop'):.1f} where the model gives "
                f"{cop(r, '-21.1C', 'model_cop'):.2f}")),
    ("hp_cop_mild", ("FINDINGS.md",),
     lambda r: (f"measured {cop(r, '+4.9C', 'measured_cop'):.1f} where the model gives "
                f"{cop(r, '+4.9C', 'model_cop'):.2f}")),
    ("hp_cop_fx", ("FALSIFICATION.md",),
     lambda r: (f"at -21.1°C the model gives {cop(r, '-21.1C', 'model_cop'):.2f} where a Canadian "
                f"test house measured {cop(r, '-21.1C', 'measured_cop'):.1f}; at +4.9°C, "
                f"{cop(r, '+4.9C', 'model_cop'):.2f} against {cop(r, '+4.9C', 'measured_cop'):.1f}")),
    ("hp_cop_lit", ("LITERATURE.md",),
     lambda r: (f"{cop(r, '+4.9C', 'model_cop'):.2f} against {cop(r, '+4.9C', 'measured_cop'):.1f} at "
                f"+4.9°C and {cop(r, '-21.1C', 'model_cop'):.2f} against "
                f"{cop(r, '-21.1C', 'measured_cop'):.1f} at -21.1°C")),
    # v1.2.0: the midnight boundary fix (FALSIFICATION.md error 19)
    ("fx19_stag", ("FALSIFICATION.md",),
     lambda r: (f"from 25.9% to "
                f"{g(r, 'staggered_vs_single_boundary_tou', 'median_saturation_staggered_pct'):.1f}% and "
                f"the median paired gain from +6.4 to "
                f"{g(r, 'staggering_capacity_gain', 'median_diff'):+.1f} points")),
    ("fx19_rb", ("FALSIFICATION.md",),
     lambda r: f"from +10.5 to {g(r, 'robustness_by_variant', 'base', 'stagger_gain_median'):+.1f} points"),
    ("fx19_v2", ("FALSIFICATION.md",),
     lambda r: (f"beats the timer on {v2_summary(r)['staggered_above_timer']} of "
                f"{v2_summary(r)['circuits_with_ev_test']} circuits instead of 4 of 5")),
]

# findings-table rows: (result name, label that must precede it in the README table row)
LABELS = [
    ("dc_hosting_capacity_mw", "modeled"),
    ("ev_saturation_median_by_strategy", "modeled"),
    ("staggered_vs_single_boundary_tou", "modeled"),
    ("real_feeder_before_any_ev", "modeled"),
    ("real_feeder_ev_saturation", "modeled"),
    ("real_vs_synthetic_ev_saturation", "modeled"),
    ("h1_spillover_to_point_load_headroom", "modeled"),
    ("h2_panel_regression", "modeled"),
    ("breakeven_elec_price_by_zone", "modeled"),
    ("generation_completion_probability", "measured"),
    ("lbnl_project_type_counts", "measured"),
    ("saturation_under_thermal_limits", "modeled"),
    ("smartds_vs_synthetic", "modeled"),
    ("h1_aware_coordination_heat_pump_capacity", "modeled"),
]

REQUIRED = {
    "LITERATURE.md": [
        "absence is not proof", "Not yet searched", "Jones, Vining, Lave",
        "Kauschke et al. (2025)", "Wilson, Munankarmi", "IEEE C57.91",
        "Program Notice 26-2", "Electric Nation", "Low Carbon London",
        "Round 4", "Schey, Scoffield & Smart (2012)", "Hilshey, Hines", "Gibb, Rosenow",
        "Palmintier", "is not verified here",
    ],
    "README.md": [
        "independent personal project",
        "independent personal work, done on my own time",
        "not connected to my employer",
        "uses no employer data, information or resources",
        "uses only public data",
        "Edmunds et al. (2021)", "Damianakis et al. (2023)",
        "Gillingham & Palmer (2014)", "Synapse",
        "arXiv 2510.11476", "arXiv 2604.05376", "arXiv 2609.03030",
        "steady-state", "synthetic feeder population",
        "blocked on data that is not publicly reachable", "secondary outcome", "primary one (heat pump capacity)",
        "Jones et al. (2022)", "Kauschke et al. (2025)", "Wilson et al. (2024)",
        "IEEE C57.91", "sensitivity bound", "against natural gas",
        "not for the reason the pre-registration gave",
        "first-violation levels describe the synthetic population",
        "the public models bracket every saturation level",
        "a position on a pending regulatory proceeding",
        "Schey, Scoffield & Smart (2012)", "Hilshey et al. (2013)", "normal-life",
        "pre-registered follow-up",
    ],
    "FINDINGS.md": [
        "Edmunds et al. (2021)", "Damianakis et al. (2023)",
        "Scope conditions", "steady-state", "not a population-weighted national average",
        "identity", "BLOCKED", "nameplate", "pre-registered primary outcome",
        "secondary outcome", "Jones et al. (2022)", "Kauschke et al. (2025)",
        "Wilson et al. (2024)", "IEEE C57.91", "sensitivity bound", "against natural gas",
        "the pre-registered explanation was wrong", "post-hoc", "by design",
        "a property of the synthetic population",
        "Seven public circuits are not a sample of US feeders",
        "ended the federal rebate for switching from gas", "Low Carbon London",
        "Electric Nation",
        "less reliably than on the synthetic population",
        "takes no position in those or any other pending proceedings",
        "Schey, Scoffield & Smart, 2012", "Hilshey et al. (2013)",
        "PREREGISTRATION.md, addendum 2", "the explanation was not supported as stated",
        "SMART-DS is itself synthetic", "the public models bracket",
        "conservative planning number",
    ],
    BRIEF: ["synthetic feeder population", "measured", "position on any pending regulatory"
            " proceeding"],
    "FALSIFICATION.md": [
        "Rescoped in place", "nameplate-limit number", "Errors caught before publication",
        "the pre-registered mechanism did not", "does not transfer",
        "the synthetic levels are optimistic", "falsification test",
        "SMART-DS is itself synthetic", "Found during v1.2.0",
    ],
}

FORBIDDEN = [
    r"\bfirst to\b", r"\bnovel finding\b", r"\bfor the first time\b", r"\bwe discovered\b",
    r"\bproves?\b", r"\bguaranteed?\b", r"\bunprecedented\b", r"\bdefinitively\b",
    r"\bfills? (a|the) gap\b",
]


def check(readme: Path | None = None, findings: Path | None = None,
          results: dict | None = None, falsification: Path | None = None,
          literature: Path | None = None, brief: Path | None = None) -> list[str]:
    docs = {"README.md": readme or ROOT / "README.md",
            "FINDINGS.md": findings or ROOT / "FINDINGS.md",
            "FALSIFICATION.md": falsification or ROOT / "FALSIFICATION.md",
            "LITERATURE.md": literature or ROOT / "LITERATURE.md",
            BRIEF: brief or ROOT / BRIEF,
            POSITIONING: ROOT / POSITIONING}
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

    try:
        for row in v2_table_rows(res):
            if norm(row) not in text["FALSIFICATION.md"]:
                errors.append(f"[figure] v2_table: row not found in FALSIFICATION.md: {row}")
    except (KeyError, TypeError, IndexError) as exc:
        errors.append(f"[figure] v2_table: cannot recompute from results ({exc!r})")

    for fn_rows, label in ((r2_table_rows, "r2_table"), (v3_table_rows, "v3_table")):
        try:
            for row in fn_rows(res):
                if norm(row) not in text["FALSIFICATION.md"]:
                    errors.append(f"[figure] {label}: row not found in FALSIFICATION.md: {row}")
        except (KeyError, TypeError, IndexError) as exc:
            errors.append(f"[figure] {label}: cannot recompute from results ({exc!r})")

    # track R.2 changes only the transformer test: its nameplate column must be chapter 1's
    # and chapter 2's numbers exactly
    try:
        pairs = ((r2(res, "nameplate", "ev_unmanaged_median"),
                  g(res, "ev_saturation_median_by_strategy", "unmanaged")),
                 (r2(res, "nameplate", "ev_tou_timer_median"),
                  g(res, "ev_saturation_median_by_strategy", "tou_timer")),
                 (r2(res, "nameplate", "hp_median"),
                  g(res, "saturation_alone_vs_stacked", "hp_alone_median")))
        for a, b in pairs:
            if a != b:
                errors.append(f"[consistency] R.2 nameplate column {a} != chapter value {b}")
    except (KeyError, TypeError) as exc:
        errors.append(f"[consistency] R.2: cannot compare ({exc!r})")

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
