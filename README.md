# SaturationPoint

**How much new electrified load can a distribution feeder take, which load breaks it
first, and who pays when it does?** SaturationPoint puts EV charging, heat pumps and a
data-center-scale point load on the same synthetic feeder population of 300 feeders, at
the same time, and measures one thing consistently for all three: the adoption level at
which the feeder first hits a steady-state limit. Then it asks what flexibility is worth
in that one currency, how network-upgrade cost allocation treats a load differently from
a generator, and how much of the answer survives on public utility-derived feeder models.

The 30-second version: the strategy comparisons are the more robust results, and the
levels are optimistic. On the synthetic population a single-boundary TOU timer makes EV
saturation worse than doing nothing (median 15.2% against 22.5% unmanaged, worse on 63% of
feeders), and staggering the off-peak start across four groups at the same prices lifts it
to 25.9%. The 22.5% is a nameplate-limit number for a screened synthetic population (52.9%
at 120% of nameplate on the robustness sweep's 100 feeders, a sensitivity bound). Public
utility-derived circuits start much closer to their limits: 6 of 7 are already over a
steady-state limit at their own allocated peak before any EV, and on the one that is not
(EPRI J1) the first violation comes at 0.6% adoption. Counted at more than 5% of service
transformers overloaded, the five real circuits that model individual customers saturate
at 0.4% to 47.5% against a synthetic median of 63.6%, and the timer direction holds on 3
of 5 circuits and the staggering direction on 4 of 5. The median synthetic feeder hosts
3.1 MW of firm point load 60% of the way down the trunk and none hosts 25 MW (0%; the
largest takes 12.8 MW), so data centers are a transmission question. Managing EV charging
frees a median +331 kW of firm point-load headroom; that was the pre-registered secondary
outcome, and the primary one (heat pump capacity) is unchanged on the median feeder. Under
distribution-factor cost allocation a load draws 0.43 log points more upgrade cost per MW
than a same-size generator at the same bus (95% CI 0.27 to 0.60), under every balancing
convention tried, though not for the reason the pre-registration gave.

> This is an independent personal project. It is not affiliated with, sponsored by,
> endorsed by, or produced on behalf of PPL Electric Utilities or any other employer,
> was not produced on employer time or systems, and uses only public data plus clearly
> labeled models. It contains no non-public, proprietary, customer or utility-internal
> data.

## Findings

Each row names the result it comes from; `results/*.json` carries the number, its
provenance, its scope and every assumption behind it. Measured means computed directly
from a public dataset; modeled means the output of a model implemented here.

| # | Finding | Number | Provenance | Result |
|---|---------|--------|------------|--------|
| 1 | Largest firm point load the median synthetic feeder hosts (no feeder hosts 25 MW) | 3.1 MW | modeled | `dc_hosting_capacity_mw` |
| 2 | Median EV saturation on the synthetic population: unmanaged vs single-boundary TOU timer | 22.5% vs 15.2% | modeled | `ev_saturation_median_by_strategy` |
| 3 | Staggered off-peak starts (same prices) vs single boundary | 25.9% vs 15.2% | modeled | `staggered_vs_single_boundary_tou` |
| 4 | Public utility-derived circuits over a steady-state limit at their own allocated peak, before any EV | 6 of 7 | modeled | `real_feeder_before_any_ev` |
| 5 | First-violation EV saturation on the one real circuit within every limit (EPRI J1, median of 12 draws) vs the synthetic zone 4 median | 0.6% vs 19.8% | modeled | `real_feeder_ev_saturation` |
| 6 | EV saturation at more than 5% of service transformers: five real circuits vs the synthetic zone 4 median | 0.4% to 47.5% vs 63.6% | modeled | `real_vs_synthetic_ev_saturation` |
| 7 | Managing EV charging frees firm point-load headroom (H1, secondary outcome) | +331 kW median | modeled | `h1_spillover_to_point_load_headroom` |
| 8 | Load vs same-size generator, upgrade cost per MW (H2) | 0.43 log points, 95% CI 0.27 to 0.60 | modeled | `h2_panel_regression` |
| 9 | Breakeven electricity price for a heat pump against natural gas, zone 5 | $0.144/kWh | modeled | `breakeven_elec_price_by_zone` |
| 10 | 2010-19 generation requests online within five years | 6.3% | measured | `generation_completion_probability` |
| 11 | Load requests in the LBNL queue dataset (none by design; it covers power plants) | 0 of 36,441 | measured | `lbnl_project_type_counts` |

Rows 4 to 6 are the real-feeder check (FINDINGS.md claim 13). The first-violation level in
row 2 does not transfer to real circuits, which run service transformers above nameplate
at peak; under the 5%-of-transformers criterion every real circuit saturates below the
synthetic median, two of them inside the synthetic interquartile range, so the synthetic
levels are optimistic. The strategy directions in rows 2 and 3 hold on most of the real
circuits, less reliably than on the synthetic feeders. Row 7 is H1's secondary outcome.
Its pre-registered primary outcome, heat pump capacity, is weaker: the typical feeder does
not change (median +0.0 points) and the effect sits in a minority of feeders; a post-hoc
diagnostic shows why (FINDINGS.md claim 6). At the fixed co-occurrence scenario of 20% EV
and 20% heat pumps, 69% of feeders are already over a limit, which is why chapter 5 prices
flexibility at 10% of each. Row 9 is about natural gas: against propane, fuel oil or
resistance heat the same heat pumps pay back in every climate zone. The numbered argument,
scope conditions and falsifications are in [FINDINGS.md](FINDINGS.md); every attempt to
break them is in [FALSIFICATION.md](FALSIFICATION.md).

![EV saturation by charging strategy](figures/ch1_saturation_ecdf.png)
![Point-load hosting capacity](figures/ch3_dc_hosting_ecdf.png)
![H1 paired comparison](figures/ch4_h1_paired.png)
![Staggered TOU](figures/ch6_staggered_tou.png)
![Public circuits vs the synthetic population](figures/v2_real_vs_synthetic.png)

## Where this sits in the literature

Much of this is established, and the repo is framed accordingly. EV plus heat pump hosting
capacity on real LV networks is Edmunds et al. (2021) and Damianakis et al. (2023); the
two-load baseline here replicates them on a US synthetic population. The TOU rebound peak
is shown by Powell et al. (2022), in field data by Bailey et al. (2024), and on 10 US
feeders by Jones et al. (2022), which claim 2 replicates. Staggered TOU boundaries are a
published tariff design (Kauschke et al. (2025)); claim 7 measures them at US population
scale. The home-charging model is checked against two UK field trials, Low Carbon London
and Electric Nation (track V.1). Heat pump savings by displaced fuel follow Wilson et al.
(2024), and replacement timing follows Synapse ("Switch on the Savings") and Gillingham &
Palmer (2014). Above-nameplate transformer loading is set thermally by IEEE C57.91, which
is why the 120% case is a sensitivity bound and not a planning limit. Flexible large-load
interconnection is arXiv 2510.11476 and arXiv 2604.05376, and ride-through as a binding
constraint is arXiv 2609.03030, which this steady-state tooling cannot see; FERC's 18 June
2026 show-cause orders on large-load interconnection make chapter 6 current. What the
three post-results search rounds found, what each changed, which searches came back empty
and which were never run are in [LITERATURE.md](LITERATURE.md).

> **Not claimed:** that any result here is the first of its kind, that the synthetic
> feeders or seven public test circuits stand in for any real utility's system, that the
> chapter 6 cost levels describe real interconnection costs, or that anything here is a
> position on a pending regulatory proceeding. A literature search is not proof of
> absence.

## Why you can trust the numbers (and where not to)

- Every published number lives in a result record that states whether it is measured,
  modeled, assumed or blocked (`src/saturationpoint/provenance.py`); a record labeled
  measured must name its dataset, and a blocked one must state its blocker.
- `tools/check_claims.py` recomputes every figure quoted in this README, FINDINGS.md and
  FALSIFICATION.md from `results/`, checks each table row's provenance label against the
  record, and fails if the employer disclaimer, a prior-art attribution or a load-bearing
  caveat is deleted, or if overclaiming language appears outside the Not-claimed
  blockquote (LITERATURE.md included). The tests feed it deliberately broken documents to
  show it can fail.
- The population was checked against real feeders, and the check changed the headline.
  Track V.1 compares it with published feeder benchmarks; track V.2 runs the same metric
  on seven public utility-derived circuits in OpenDSS. V.2 rescoped the first-violation
  level to the synthetic population, and the rescope is marked where it happened.
- The fast radial power flow is checked against pandapower's Newton-Raphson solver on
  population feeders, and the stacked evaluator against an independently written per-hour
  recomputation (agreement to about 1e-9).
- Testing caught real bugs before publication: feeder-level valley filling was delivering
  about 6% less energy than the other strategies (and looking better for it), transformer
  sizing without standard ratings made the first EV on the worst transformer the
  saturation point, and a fixed co-occurrence scenario was silently turning conditional
  medians into zeros. The October 2026 revision caught nine more. All are listed in
  FALSIFICATION.md section 4.
- Every headline was re-run with each analyst choice it rests on flipped (transformer
  loading limit, voltage floor, siting, EV energy, population seed, trunk planning limit).
  Every direction held in 10 of 10 variants; the levels moved, and FALSIFICATION.md gives
  the spans next to the base-case numbers quoted here.
- H1 and H2 were pre-registered (PREREGISTRATION.md), including one disclosed change after
  a pilot. Two later mechanism tests are labeled post-hoc, and one of them showed the
  pre-registered explanation for H2 was wrong.
- Where not to trust it: steady-state only; hourly (claim 3 in FINDINGS.md sizes the
  error); no mid-line regulators, so the population skews short; first-violation levels
  describe the synthetic population, not real feeders, and every saturation level is
  optimistic next to the public circuits (claim 13); ACN-Data is workplace charging, so
  home arrival times are assumed; money numbers rest on stated average prices.

## Data

All public. The small files committed under `data/derived/` are reductions of third-party
datasets and keep their upstream terms, listed file by file in
[data/derived/README.md](data/derived/README.md) and NOTICE; the Apache-2.0 licence covers
the code only. They are TMY3 hourly weather for 19 stations (NREL/OpenStudio-HPXML,
BSD-3-Clause), the Berkeley Lab "Queued Up" interconnection queue through 2024 (36,441
requests, via a GitHub mirror), distributional summaries of 49,864 charging sessions from
ACN-Data (Lee, Li & Low, 2019; session rows are not redistributed, and the summaries carry
ACN-Data's terms: educational and research use only), and FiveThirtyEight daily weather
(CC BY 4.0) as an independent degree-day check. Track V.2's feeder models (the EPRI test
circuits and IEEE 8500-node, BSD-3-Clause) are fetched at a pinned commit and not
redistributed. `scripts/fetch_data.py` rebuilds everything from upstream.

## Reproduce

```bash
pip install -e ".[dev]"
python scripts/run_all.py all          # chapters 1-6 and V.1, ~10 minutes on one core;
                                       # --limit 40 for a fast pass
python scripts/run_all.py robustness   # analyst-choice re-run behind FALSIFICATION.md (~4 min)
pip install -e ".[validation]"         # OpenDSS bindings for track V.2
python scripts/fetch_data.py --feeders # public feeder models, pinned commit
python scripts/run_all.py realfeeders  # track V.2 on those circuits (~7 min on two cores)
pytest -q                              # the test suite
python tools/check_claims.py           # prose vs results
./verify_all.sh                        # tests, guard and ship check in a throwaway venv
```

The committed results were produced with the versions in `requirements-results.txt`
(Python 3.13); with them a clean clone reproduces every file in `results/` byte for byte.
A full rerun of chapters 1-6 and V.1 on Python 3.10 with older numpy, scipy, matplotlib
and pandapower matched every result to within 1e-9, all but one value bit for bit; only
the figure files' bytes changed. CI runs the tests on Python 3.10, 3.12 and 3.13.

`all` never runs `robustness` or `realfeeders`, so a machine without the feeder models
cannot overwrite the committed V.2 results.

## Layout

```
src/saturationpoint/
  shared/            feeders, power flow, loads, EV sessions, saturation metric,
                     queue survival, stats, tariffs, cost allocation, figures
  ch1_ev.py          EV charging (tracks 1.1-1.9)
  ch2_hp.py          heat pumps (2.1-2.9)
  ch3_dc.py          data-center-scale point load (3.1-3.8)
  ch4_combined.py    three loads together, H1 (4.1-4.7)
  ch5_flex.py        flexibility in one currency (5.1-5.5)
  ch6_policy.py      cost allocation H2, rate design, closing falsification (6.1-6.3, 6.1b)
  robustness.py      every headline re-run across the analyst choices it rests on (R.1)
  validation.py      the population against published feeder benchmarks (V.1)
  xval/              independent cross-checks (pandapower bridge, 1-minute EV simulator,
                     independent stacking recomputation) and real_feeders.py, the
                     saturation metric on public OpenDSS circuits (V.2)
scripts/             fetch_data.py, build_derived.py, run_all.py
tools/               check_claims.py, check_ships.py
results/  figures/   generated; every number in the prose comes from results/
```

## Status and the one blocker

Version 1.1.1, built, tested and tagged `v1.1.1` and `findings-2026-10` locally
(`v1.0.0` and `findings-2026-09` mark the first release; CHANGELOG.md lists the changes). It is not yet on GitHub because
the build environment has no git credentials; the repository is committed with the
correct author identity and needs only a push to https://github.com/ASM-21/saturationpoint.
Four research tracks are blocked on data that is not publicly reachable; each is listed
in FINDINGS.md with what would unblock it.

## Citation and licence

Cite via [CITATION.cff](CITATION.cff) (Andrew Morrissey, ORCID 0009-0004-8758-2687).
Code is Apache-2.0 (LICENSE); third-party data keeps its own terms (NOTICE and
data/derived/README.md). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md) lists seven
scoped first tasks.
