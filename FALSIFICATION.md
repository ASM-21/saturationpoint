# SaturationPoint: falsification record

Every attempt made to break the results, what it tried, and what happened. Three kinds:
attacks on the analyst's choices (section 1), attacks on the model built into the
chapters (section 2), and the bugs that testing and re-auditing caught before publication
(section 3). Numbers are recomputed from `results/` by `tools/check_claims.py`.

## 1. Analyst choices (track R.1)

Each README headline was recomputed with every choice below flipped, on the same 100
feeders (the resampled variant draws its own 100): transformers allowed to 120% of
nameplate, the ANSI Range B voltage floor (0.917 pu), the point load sited at the
substation end or the far end of the trunk, daily EV energy of 8 or 14 kWh instead of 11,
and a population drawn with a different seed.

Directions: every one held in 8 of 8 variants. The TOU timer saturates below unmanaged
charging, no feeder hosts a 25 MW firm point load, managed charging frees firm point-load
headroom (H1), and staggered boundaries beat a single boundary.

Levels: they move, and the README's base-case numbers should be read with these spans.

| Headline | Base (100 feeders) | Range across variants | Choice that moves it most |
|----------|--------------------|-----------------------|---------------------------|
| EV saturation, unmanaged | 22.8% | 19.7% to 52.9% | transformer loading limit |
| EV saturation, TOU timer | 13.9% | 13.9% to 26.5% | transformer loading limit |
| Firm point load, median | 3.3 MW | 1.9 MW to 9.1 MW | where the load is sited |
| H1 point-load spillover | +253 kW | +132 kW to +439 kW | siting and transformer limit |
| Staggering gain | +10.5 points | +2.6 to +18.0 points | the population draw |

> **Rescoped in place:** the README's 22.5% EV saturation is a nameplate-limit number.
> Allowing the 120% short-term loading many utilities plan to more than doubles it, so
> the headline now states the limit it assumes. The 3.1 MW point-load figure is for a
> load 60% of the way down the trunk; sited at the substation the same feeders host about
> three times as much. The staggering gain is the least stable level: on a resampled
> population it is +2.6 points, still positive but on only 56% of feeders.

## 2. Model falsifications inside the chapters

| Track | Tried to break | Result | Verdict |
|-------|----------------|--------|---------|
| 1.7 | hourly resolution hides the synchronized spike | the 1-minute timer peak is 1.20x its hourly average | held, and claim 2 is conservative |
| 1.8 | the rebound peak needs every driver to obey the timer | at 30% response the timer peak is 0.97x unmanaged | scoped: synchronization, not TOU |
| 2.7 | TMY3 degree days are wrong | the method choice (1.26x in Phoenix) outweighs the source disagreement | methodology note |
| 2.8 | payback ranking is an artifact of assumptions | Kendall tau 1.00 under envelope changes, 0.52 under cheap electricity | held: the ranking is a price question |
| 3.8 | load withdraws faster than generation | 2x the withdrawal hazard takes 12.5 GW to 9.1 GW online in five years | held in direction |
| 4.6 | the vectorized evaluator has a coding error | an independent per-hour recomputation agrees to 9e-10 | held (after the fix in section 3) |
| 4.7 | H1 only holds at a benign load mix | at each feeder's worst-case mix 16% of feeders still gain heat pump capacity | held in a smaller minority |
| 5.5 | the flexibility ranking restates the cost assumptions | stable under 2x swings, flips at 10x | scoped |
| 6.3 | H1 needs a central controller | as a randomized-start TOU rate, 27% of feeders still gain | held in a smaller minority |

## 3. Errors caught before publication

Each of these would have shipped a wrong number if the checks had not existed.

1. Valley filling delivered about 6% less energy than the other strategies when a
   vehicle's window was too short for its need, which made managed charging look better
   than it is. Caught by an energy-conservation test.
2. Level 1 chargers paired with the ACN energy tail asked for 80+ hours of charging; the
   unmanaged path wrapped and doubled its power while valley filling stopped at departure.
   Daily energy is now capped at what the charger can deliver, for every strategy.
3. Transformers sized continuously to their own peak had zero diversity headroom, so the
   first EV on the worst transformer was the saturation point. Sizing now snaps to
   standard kVA ratings, as a planner would.
4. A fixed 30%/30% co-occurrence scenario left most feeders already over a limit, so every
   conditional median was zero. The scenario, the interaction design (4.1) and the
   chapter 5 aggregate were all changed, and the share already over a limit is now its own
   reported number.
5. The first stacking cross-check (4.6) reported a relative difference of 2e8: the
   independent script clamped voltage utilization at zero while the evaluator correctly
   lets it go negative above 1.0 pu. Both fixed, and a test now requires the check to see
   at least one negative-utilization feeder.
6. The degree-day cross-check compared an hourly method against daily normals and
   reported the method gap as data disagreement.
7. The climate-zone rule used 3,600 instead of 4,500 as the zone 3 cooling threshold,
   which put Baltimore and Wilmington in zone 3.
8. Track 3.4 first reported a flexibility uplift that was an identity plus a column-name
   bug; it now reports the identity as one and measures the curtailment hours it costs.
9. Two claims-guard injection tests passed for the wrong reason: the phrase they deleted
   was wrapped across a markdown line, so the deletion never happened. The tests now
   delete whitespace-insensitively, the same fix the guard itself needed earlier.
