# SaturationPoint

**How much new electrified load can a distribution feeder take, which load breaks it
first, and who pays when it does?** SaturationPoint puts EV charging, heat pumps and a
data-center-scale point load on the same synthetic feeder population of 300 feeders, at
the same time, and measures one thing consistently for all three: the adoption level at
which the feeder first hits a steady-state limit. Then it asks what flexibility is worth
in that one currency, how network-upgrade cost allocation treats a load differently from
a generator, and how much of the answer survives on public feeder models.

The 30-second version: the strategy comparisons are the more robust results, and the
levels move a long way with two things, the transformer limit and the feeders. On the
synthetic population a single-boundary TOU timer makes EV saturation worse than doing
nothing (median 15.2% against 22.5% unmanaged, worse on 63% of feeders), and staggering
the off-peak start across four groups at the same prices lifts it to 25.8%. The 22.5%
holds service transformers to nameplate; held instead to the IEEE C57.91 normal-life
temperature and aging limits, the median feeder reaches 78.7%. Public feeder models
bracket the synthetic levels: 6 of 7 utility-derived circuits are already over a
steady-state limit at their own allocated peak before any EV, and on the one that is not
(EPRI J1) the first violation comes at 0.6% adoption, while one NREL SMART-DS feeder lands
near the synthetic median (56.2% against 63.6% at more than 5% of service transformers).
The median synthetic feeder hosts 3.1 MW of firm point load 60% of the way down the trunk
and none hosts 25 MW (0%; the largest takes 12.8 MW), so data centers are a transmission
question. Managing EV charging frees a median +331 kW of firm point-load headroom; that
was the pre-registered secondary outcome, and the primary one (heat pump capacity) is
unchanged on the median feeder unless charging is coordinated per service transformer,
which a pre-registered follow-up found lifts it on 57% of feeders and lowers it on none.
Under distribution-factor cost allocation a load draws 0.43 log points more upgrade cost
per MW than a same-size generator at the same bus (95% CI 0.27 to 0.60), under every
balancing convention tried, though not for the reason the pre-registration gave.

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
| 3 | Staggered off-peak starts (same prices) vs single boundary | 25.8% vs 15.2% | modeled | `staggered_vs_single_boundary_tou` |
| 4 | Median unmanaged EV saturation with service transformers held to the IEEE C57.91 normal-life limits vs nameplate | 78.7% vs 22.5% | modeled | `saturation_under_thermal_limits` |
| 5 | Public utility-derived circuits over a steady-state limit at their own allocated peak, before any EV | 6 of 7 | modeled | `real_feeder_before_any_ev` |
| 6 | First-violation EV saturation on the one real circuit within every limit (EPRI J1, median of 12 draws) vs the synthetic zone 4 median | 0.6% vs 19.8% | modeled | `real_feeder_ev_saturation` |
| 7 | EV saturation at more than 5% of service transformers: five real circuits vs the synthetic zone 4 median | 0.4% to 47.5% vs 63.6% | modeled | `real_vs_synthetic_ev_saturation` |
| 8 | The same on one NREL SMART-DS feeder (median of 12 draws) vs the synthetic zone 4 median | 56.2% vs 63.6% | modeled | `smartds_vs_synthetic` |
| 9 | Managing EV charging frees firm point-load headroom (H1, secondary outcome) | +331 kW median | modeled | `h1_spillover_to_point_load_headroom` |
| 10 | Heat pump capacity when EV charging is valley-filled per service transformer instead of left unmanaged (H1's primary outcome, pre-registered follow-up 4.8) | median +1.4 points; 57% of feeders gain, none lose | modeled | `h1_aware_coordination_heat_pump_capacity` |
| 11 | Load vs same-size generator, upgrade cost per MW (H2) | 0.43 log points, 95% CI 0.27 to 0.60 | modeled | `h2_panel_regression` |
| 12 | Breakeven electricity price for a heat pump against natural gas, zone 5 | $0.144/kWh | modeled | `breakeven_elec_price_by_zone` |
| 13 | 2010-19 generation requests online within five years | 6.3% | measured | `generation_completion_probability` |
| 14 | Load requests in the LBNL queue dataset (none by design; it covers power plants) | 0 of 36,441 | measured | `lbnl_project_type_counts` |

Rows 5 to 8 are the check against public feeder models (FINDINGS.md claim 13). The
first-violation level in row 2 does not transfer to the utility-derived circuits, which
run service transformers above nameplate at peak: under the 5%-of-transformers criterion
they saturate at 0.4% to 47.5% against a synthetic median of 63.6%, two of them inside the
synthetic interquartile range. The one SMART-DS feeder, generated by NREL to match utility
statistics, sits near the synthetic median, so the public models bracket the synthetic
levels rather than sitting on one side of them. The timer direction holds on 3 of 5 of
the utility-derived circuits and the staggering direction on 5 of 5, and both hold on the
SMART-DS feeder. Row 4 restates claim 1's transformer limit as the temperature and aging
limits of IEEE C57.91 (track R.2): every other level in this README is a nameplate number
and, by that measure, conservative. Row 9 is H1's secondary outcome. Its pre-registered
primary outcome, heat pump capacity, does not move on the median feeder (median +0.0
points) when charging is coordinated at the feeder head; row 10 is the pre-registered
follow-up that found where it does move (FINDINGS.md claim 6). At the fixed co-occurrence
scenario of 20% EV and 20% heat pumps, 69% of feeders are already over a limit, which is
why chapter 5 prices flexibility at 10% of each. Row 12 is about natural gas: against
propane, fuel oil or resistance heat the same heat pumps pay back in every climate zone.
The numbered argument, scope conditions and falsifications are in
[FINDINGS.md](FINDINGS.md); every attempt to break them is in
[FALSIFICATION.md](FALSIFICATION.md).

![EV saturation by charging strategy](figures/ch1_saturation_ecdf.png)
![Transformer limit as a temperature](figures/r2_thermal_limits.png)
![Point-load hosting capacity](figures/ch3_dc_hosting_ecdf.png)
![H1 paired comparison](figures/ch4_h1_paired.png)
![Where coordination happens](figures/ch4_h1_aware.png)
![Staggered TOU](figures/ch6_staggered_tou.png)
![Public circuits vs the synthetic population](figures/v2_real_vs_synthetic.png)
![One SMART-DS feeder vs the synthetic population](figures/v3_smartds_vs_synthetic.png)

## Where this sits in the literature

Much of this is established, and the repo is framed accordingly. EV plus heat pump hosting
capacity on real LV networks is Edmunds et al. (2021) and Damianakis et al. (2023); the
two-load baseline here replicates them on a US synthetic population. The TOU rebound peak
is shown by Powell et al. (2022), in field data by Bailey et al. (2024), and on 10 US
feeders by Jones et al. (2022), which claim 2 replicates; US home-charging data from Idaho
National Laboratory's EV Project show the spike at a midnight boundary (Schey, Scoffield &
Smart (2012)), and Hilshey et al. (2013) show holding charging until after midnight
raising transformer aging. Staggered TOU boundaries are a published tariff design
(Kauschke et al. (2025)); claim 7 measures them at US population scale. The home-charging
model is checked against two UK field trials, Low Carbon London and Electric Nation, and
the EV Project (track V.1). Heat pump savings by displaced fuel follow Wilson et al.
(2024), and replacement timing follows Synapse ("Switch on the Savings") and Gillingham &
Palmer (2014). Above-nameplate transformer loading is set thermally by IEEE C57.91, which
is why the 120% case is only a sensitivity bound and track R.2 states the limit as a
temperature instead. Flexible large-load interconnection is arXiv 2510.11476 and arXiv
2604.05376, and ride-through as a binding constraint is arXiv 2609.03030, which this
steady-state tooling cannot see; FERC's 18 June 2026 show-cause orders on large-load
interconnection make chapter 6 current. What the four post-results search rounds found,
what each changed, which searches came back empty and which were never run are in
[LITERATURE.md](LITERATURE.md).

> **Not claimed:** that any result here is the first of its kind, that the synthetic
> feeders, seven public test circuits or one SMART-DS feeder stand in for any real
> utility's system, that the chapter 6 cost levels describe real interconnection costs,
> or that anything here is a position on a pending regulatory proceeding. A literature
> search is not proof of absence.

## Why you can trust the numbers (and where not to)

- Every published number lives in a result record that states whether it is measured,
  modeled, assumed or blocked (`src/saturationpoint/provenance.py`); a record labeled
  measured must name its dataset, and a blocked one must state its blocker.
- `tools/check_claims.py` recomputes every figure quoted in this README, FINDINGS.md and
  FALSIFICATION.md from `results/`, rebuilds their tables cell by cell, checks each table
  row's provenance label against the record, and fails if the employer disclaimer, a
  prior-art attribution or a load-bearing caveat is deleted, or if overclaiming language
  appears outside the Not-claimed blockquote (LITERATURE.md included). The tests feed it
  deliberately broken documents to show it can fail.
- The population was checked against public feeder models, and the checks changed the
  headline twice. Track V.1 compares it with published feeder benchmarks and field data;
  track V.2 runs the same metric on seven public utility-derived circuits in OpenDSS, and
  track V.3 on one NREL SMART-DS feeder. V.2 rescoped the first-violation level to the
  synthetic population; V.3 met the falsification test FINDINGS.md had set for that
  rescope. Both changes are marked where they happened.
- The fast radial power flow is checked against pandapower's Newton-Raphson solver on
  population feeders, and the stacked evaluator against an independently written per-hour
  recomputation (agreement to about 1e-9).
- Testing caught real bugs before publication: feeder-level valley filling was delivering
  about 6% less energy than the other strategies (and looking better for it), transformer
  sizing without standard ratings made the first EV on the worst transformer the
  saturation point, and a fixed co-occurrence scenario was silently turning conditional
  medians into zeros. The October 2026 revisions caught ten more, the last one by checking
  the EV model against US field data: a midnight TOU boundary was read as "any time after
  midnight", which left one of the four staggered groups unmanaged. All are listed in
  FALSIFICATION.md section 4.
- Every headline was re-run with each analyst choice it rests on flipped (transformer
  loading limit, voltage floor, siting, EV energy, population seed, trunk planning limit).
  Every direction held in 10 of 10 variants; the levels moved, and FALSIFICATION.md gives
  the spans next to the base-case numbers quoted here. Track R.2 then restated the
  transformer limit as a C57.91 temperature, and the timer direction held under it too.
- H1 and H2 were pre-registered (PREREGISTRATION.md), including one disclosed change after
  a pilot. Of the three later mechanism tests, two are labeled post-hoc and one, track
  4.8, was pre-registered in its own commit before its code existed. One post-hoc test
  showed the pre-registered explanation for H2 was wrong, and track 4.8 did not support
  the post-hoc explanation of H1's null primary outcome as stated.
- Where not to trust it: steady-state only; hourly (claim 3 in FINDINGS.md sizes the
  error); no mid-line regulators, so the population skews short; first-violation levels
  describe the synthetic population, not real feeders, and the public models bracket
  every saturation level, the utility-derived circuits far below it and one SMART-DS
  feeder near its middle (claim 13); levels are nameplate numbers, conservative next to
  the transformers' thermal limits (track R.2); ACN-Data is workplace charging, so home
  arrival times are assumed, though checked against UK and US field data; money numbers
  rest on stated average prices.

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
redistributed. Track V.3's SMART-DS feeder (NREL, CC BY 4.0) is fetched from a public
GitHub repository that vendors it, because NREL's data lake is not reachable from the
build environment, at a pinned commit with every file's sha256 checked, and is not
redistributed either. `scripts/fetch_data.py` rebuilds everything from upstream.

## Reproduce

```bash
pip install -e ".[dev]"
python scripts/run_all.py all          # chapters 1-6, R.2 and V.1, ~16 minutes on one
                                       # core; --limit 40 for a fast pass
python scripts/run_all.py robustness   # analyst-choice re-run behind FALSIFICATION.md (~4 min)
pip install -e ".[validation]"         # OpenDSS bindings for tracks V.2 and V.3
python scripts/fetch_data.py --feeders --smartds   # public feeder models, pinned commits
python scripts/run_all.py realfeeders  # track V.2 on those circuits (~7 min on two cores)
python scripts/run_all.py smartds      # track V.3 on the SMART-DS feeder (~2 min)
pytest -q                              # the test suite
python tools/check_claims.py           # prose vs results
./verify_all.sh                        # tests, guard and ship check in a throwaway venv
```

The committed results were produced with the versions in `requirements-results.txt`
(Python 3.13); with them a clean clone reproduces every file in `results/` byte for byte,
apart from `run_meta.json`, which records when and how each file was produced, and every
figure too, now that the figures are pinned to the font that ships with matplotlib. For
v1.1.1, a full rerun of chapters 1-6 and V.1 on Python 3.10 with older numpy, scipy,
matplotlib and pandapower matched every result to within 1e-9, all but one value bit for
bit. CI runs the tests on Python 3.10, 3.12 and 3.13.

`all` never runs `robustness`, `realfeeders` or `smartds`, so a machine without the
feeder models cannot overwrite the committed V.2 and V.3 results.

## Layout

```
src/saturationpoint/
  shared/            feeders, power flow, loads, EV sessions, saturation metric,
                     transformer thermal model, queue survival, stats, tariffs,
                     cost allocation, figures
  ch1_ev.py          EV charging (tracks 1.1-1.9)
  ch2_hp.py          heat pumps (2.1-2.9)
  ch3_dc.py          data-center-scale point load (3.1-3.8)
  ch4_combined.py    three loads together, H1 (4.1-4.8)
  ch5_flex.py        flexibility in one currency (5.1-5.5)
  ch6_policy.py      cost allocation H2, rate design, closing falsification (6.1-6.3, 6.1b)
  robustness.py      every headline re-run across the analyst choices it rests on (R.1)
  thermal_check.py   the transformer limit as a C57.91 temperature (R.2)
  validation.py      the population against published benchmarks and field data (V.1)
  xval/              independent cross-checks (pandapower bridge, 1-minute EV simulator,
                     independent stacking recomputation), real_feeders.py (the saturation
                     metric on public OpenDSS circuits, V.2) and smartds.py (V.3)
scripts/             fetch_data.py, build_derived.py, run_all.py
tools/               check_claims.py, check_ships.py
results/  figures/   generated; every number in the prose comes from results/
```

## Status and the one blocker

Version 1.2.0, built, tested and tagged `v1.2.0` and `findings-2026-10` locally (`v1.0.0`
and `findings-2026-09` mark the first release; CHANGELOG.md lists the changes). It is not
yet on GitHub because the build environment has no git credentials; the repository is
committed with the correct author identity and needs only a push to
https://github.com/ASM-21/saturationpoint. Four research tracks are blocked on data that
is not publicly reachable; each is listed in FINDINGS.md with what would unblock it.

## Citation and licence

Cite via [CITATION.cff](CITATION.cff) (Andrew Morrissey, ORCID 0009-0004-8758-2687).
Code is Apache-2.0 (LICENSE); third-party data keeps its own terms (NOTICE and
data/derived/README.md). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md) lists seven
scoped first tasks.
