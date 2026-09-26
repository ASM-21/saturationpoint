# SaturationPoint

**How much new electrified load can a distribution feeder take, which load breaks it
first, and who pays when it does?** SaturationPoint puts EV charging, heat pumps and a
data-center-scale point load on the same synthetic feeder population of 300 feeders, at
the same time, and measures one thing consistently for all three: the adoption level at
which the feeder first hits a steady-state limit. Then it asks what flexibility is worth
in that one currency, and how network-upgrade cost allocation treats a load differently
from a generator.

The 30-second version: at nameplate transformer limits the median feeder saturates at
22.5% EV adoption with unmanaged charging (52.9% if transformers may run at 120% of
nameplate) and 15.2% with a single-boundary TOU timer (worse than doing nothing on 63% of
feeders); staggering the off-peak start across four groups, same prices, lifts it to
25.9%. The median feeder hosts only 3.1 MW of firm point load 60% of the way down the trunk, and
none can host 25 MW
(0%; the largest takes 12.8 MW), so real data centers are a transmission question.
Managing EV charging frees a median +331 kW of firm point-load headroom for other loads;
that was the pre-registered secondary outcome, and the primary one (heat pump capacity) is
unchanged on the median feeder. Under distribution-factor cost allocation a load draws 0.43 log points
more upgrade cost per MW than a same-size generator at the same bus (95% CI 0.27 to 0.60).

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
| 1 | Largest firm point load the median feeder hosts (no feeder hosts 25 MW) | 3.1 MW | modeled | `dc_hosting_capacity_mw` |
| 2 | Median EV saturation: unmanaged vs single-boundary TOU timer | 22.5% vs 15.2% | modeled | `ev_saturation_median_by_strategy` |
| 3 | Staggered off-peak starts (same prices) vs single boundary | 25.9% vs 15.2% | modeled | `staggered_vs_single_boundary_tou` |
| 4 | Managing EV charging frees firm point-load headroom (H1, secondary outcome) | +331 kW median | modeled | `h1_spillover_to_point_load_headroom` |
| 5 | Load vs same-size generator, upgrade cost per MW (H2) | 0.43 log points, 95% CI 0.27 to 0.60 | modeled | `h2_panel_regression` |
| 6 | Breakeven electricity price for a heat pump, zone 5 | $0.144/kWh | modeled | `breakeven_elec_price_by_zone` |
| 7 | 2010-19 generation requests online within five years | 6.3% | measured | `generation_completion_probability` |
| 8 | Load-side requests in the LBNL queue dataset | 0 of 36,441 | measured | `lbnl_project_type_counts` |

Row 4 is H1's secondary outcome. Its pre-registered primary outcome, heat pump capacity,
is weaker: the typical feeder does not change (median +0.0 points) and the effect sits in
a minority of feeders; see FINDINGS.md claim 6. At the fixed co-occurrence scenario of 20% EV and 20%
heat pumps, 69% of feeders are already over a limit, which is why chapter 5 prices
flexibility at 10% of each. The numbered argument, scope conditions and falsifications
are in [FINDINGS.md](FINDINGS.md); every attempt to break them is in
[FALSIFICATION.md](FALSIFICATION.md).

![EV saturation by charging strategy](figures/ch1_saturation_ecdf.png)
![Point-load hosting capacity](figures/ch3_dc_hosting_ecdf.png)
![H1 paired comparison](figures/ch4_h1_paired.png)
![Staggered TOU](figures/ch6_staggered_tou.png)

## Where this sits in the literature

Much of this is established, and the repo is framed accordingly. EV plus heat pump
hosting capacity on real LV networks is Edmunds et al. (2021) and Damianakis et al.
(2023); the two-load baseline here replicates them on a US synthetic population. The TOU
rebound peak is shown by Powell et al. (2022) and in field data by Bailey et al. (2024).
Flexible large-load interconnection is arXiv 2510.11476 and arXiv 2604.05376, and
ride-through as a binding constraint is arXiv 2609.03030, which this steady-state tooling
cannot see. Heat pump replacement timing follows Synapse ("Switch on the Savings") and
Gillingham & Palmer (2014). What the post-results search did not find, and what the repo
therefore presents as its own quantification rather than as discoveries, is listed in
[LITERATURE.md](LITERATURE.md).

> **Not claimed:** that any result here is the first of its kind, that the synthetic
> feeders stand in for any real utility's system, or that the chapter 6 cost levels
> describe real interconnection costs. A literature search is not proof of absence.

## Why you can trust the numbers (and where not to)

- Every published number lives in a result record that states whether it is measured,
  modeled, assumed or blocked (`src/saturationpoint/provenance.py`); a record labeled
  measured must name its dataset, and a blocked one must state its blocker.
- `tools/check_claims.py` recomputes every figure quoted in this README and FINDINGS.md
  from `results/`, checks each table row's provenance label against the record, and fails
  if the employer disclaimer, a prior-art attribution or a load-bearing caveat is deleted,
  or if overclaiming language appears outside the Not-claimed blockquote. The tests feed
  it deliberately broken READMEs to show it can fail.
- The fast radial power flow is checked against pandapower's Newton-Raphson solver on
  population feeders, and the stacked evaluator against an independently written per-hour
  recomputation (agreement to about 1e-9).
- Testing caught real bugs before publication: feeder-level valley filling was delivering
  about 6% less energy than the other strategies (and looking better for it), transformer
  sizing without standard ratings made the first EV on the worst transformer the
  saturation point, and a fixed co-occurrence scenario was silently turning conditional
  medians into zeros. Each fix is documented in the code where it happened.
- Every headline was re-run with each analyst choice it rests on flipped (transformer
  loading limit, voltage floor, siting, EV energy, population seed). Every direction held
  in 8 of 8 variants; the levels moved, and FALSIFICATION.md gives the spans next to the
  base-case numbers quoted here.
- H1 and H2 were pre-registered (PREREGISTRATION.md), including one disclosed change
  after a pilot.
- Where not to trust it: steady-state only; hourly (claim 3 in FINDINGS.md sizes the
  error); no mid-line regulators, so the population skews short; ACN-Data is workplace
  charging, so home arrival times are assumed; money numbers rest on stated average
  prices.

## Data

All public, all reduced to small committed files under `data/derived/` with licences in
NOTICE: TMY3 hourly weather for 19 stations (NREL/OpenStudio-HPXML, BSD-3-Clause), the
Berkeley Lab "Queued Up" interconnection queue through 2024 (36,441 requests, via a
GitHub mirror), distributional summaries of 49,864 charging sessions from ACN-Data (Lee,
Li & Low, 2019; session rows are not redistributed), and FiveThirtyEight daily weather
(CC BY 4.0) as an independent degree-day check. `scripts/fetch_data.py` rebuilds
everything from upstream.

## Reproduce

```bash
pip install -e ".[dev]"
python scripts/run_all.py all          # ~10 minutes on one core; --limit 40 for a fast pass
python scripts/run_all.py robustness   # analyst-choice re-run behind FALSIFICATION.md (~3 min)
pytest -q                              # the test suite
python tools/check_claims.py           # prose vs results
./verify_all.sh                        # all of the above in a throwaway venv
```

## Layout

```
src/saturationpoint/
  shared/            feeders, power flow, loads, EV sessions, saturation metric,
                     queue survival, stats, tariffs, cost allocation, figures
  ch1_ev.py          EV charging (tracks 1.1-1.8)
  ch2_hp.py          heat pumps (2.1-2.8)
  ch3_dc.py          data-center-scale point load (3.1-3.8)
  ch4_combined.py    three loads together, H1 (4.1-4.7)
  ch5_flex.py        flexibility in one currency (5.1-5.5)
  ch6_policy.py      cost allocation H2, rate design, closing falsification (6.1-6.3)
  robustness.py      every headline re-run across the analyst choices it rests on (R.1)
  xval/              independent cross-checks (pandapower bridge, 1-minute EV simulator,
                     independent stacking recomputation)
scripts/             fetch_data.py, build_derived.py, run_all.py
tools/               check_claims.py, check_ships.py
results/  figures/   generated; every number in the prose comes from results/
```

## Status and the one blocker

Built, tested and tagged `findings-2026-09` locally. It is not yet on GitHub because the
build environment has no git credentials; the repository is committed with the correct
author identity and needs only a push to https://github.com/ASM-21/saturationpoint.
Four research tracks are blocked on data that is not publicly reachable; each is listed
in FINDINGS.md with what would unblock it.

## Citation and licence

Cite via [CITATION.cff](CITATION.cff) (Andrew Morrissey, ORCID 0009-0004-8758-2687).
Code is Apache-2.0 (LICENSE); third-party data keeps its own licence (NOTICE).
Contributions: [CONTRIBUTING.md](CONTRIBUTING.md) lists seven scoped first tasks.
