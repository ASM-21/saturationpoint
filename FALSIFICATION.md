# SaturationPoint: falsification record

Every attempt made to break the results, what it tried, and what happened. Four kinds:
attacks on the analyst's choices (section 1), attacks on the model built into the
chapters (section 2), a check against public utility-derived feeder models (section 3),
and the bugs that testing and re-auditing caught before publication (section 4). Numbers
are recomputed from `results/` by `tools/check_claims.py`.

## 1. Analyst choices (track R.1)

Each README headline was recomputed with every choice below flipped, on the same 100
feeders (the resampled variant draws its own 100): transformers allowed to 120% of
nameplate, the ANSI Range B voltage floor (0.917 pu), the point load sited at the
substation end or the far end of the trunk, daily EV energy of 8 or 14 kWh instead of 11,
a population drawn with a different seed, and (added after the literature review) every
primary branch capped at the 400 A and 600 A trunk planning limits.

Directions: every one held in 10 of 10 variants. The TOU timer saturates below unmanaged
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
> Allowing 120% of nameplate more than doubles it, so the headline states the limit it
> assumes; after the literature review the 120% case is called a sensitivity bound,
> because IEEE C57.91 sets above-nameplate loading thermally rather than as a percentage.
> The 3.1 MW point-load figure is for a load 60% of the way down the trunk; sited at the
> substation the same feeders host about three times as much, and a 400 A trunk cap cuts
> the median to 2.5 MW. The staggering gain is the least stable level: on a resampled
> population it is +2.6 points, still positive but on only 56% of feeders.

The trunk-limit variants leave every EV number unchanged: no primary branch reaches 400 A
before a service transformer or the voltage floor binds.

## 2. Model falsifications inside the chapters

| Track | Tried to break | Result | Verdict |
|-------|----------------|--------|---------|
| 1.7 | hourly resolution hides the synchronized spike | the 1-minute timer peak is 1.20x its hourly average | held, and claim 2 is conservative |
| 1.8 | the rebound peak needs every driver to obey the timer | at 30% response the timer peak is 0.97x unmanaged | scoped: synchronization, not TOU |
| 1.9 | a short random delay fixes the timer peak | a 600 s delay removes 87% of the switch-on step but leaves the peak at 1.19x unmanaged | scoped: the plateau needs a spread of about 3 hours |
| 2.7 | TMY3 degree days are wrong | the method choice (1.26x in Phoenix) outweighs the source disagreement | methodology note |
| 2.8 | payback ranking is an artifact of assumptions | Kendall tau 1.00 under envelope changes, 0.52 under cheap electricity | held: the ranking is a price question |
| 2.9 | "never pays back in cold zones" is about heat pumps | against propane, fuel oil or resistance heat the heat pump pays back in every zone | rescoped to natural gas |
| 3.8 | load withdraws faster than generation | 2x the withdrawal hazard takes 12.5 GW to 9.1 GW online in five years | held in direction |
| 4.3 | the H1 null on heat pumps has no mechanism | valley filling moves winter EV energy into the heat pump peak hours (10.4% to 38.5%) | mechanism supported, post-hoc |
| 4.6 | the vectorized evaluator has a coding error | an independent per-hour recomputation agrees to 9e-10 | held (after the fix in section 4) |
| 4.7 | H1 only holds at a benign load mix | at each feeder's worst-case mix 16% of feeders still gain heat pump capacity | held in a smaller minority |
| 5.5 | the flexibility ranking restates the cost assumptions | stable when managed charging costs half or double or heat pump control half; flips when the randomized start costs 10x | scoped |
| 6.1b | H2 is an artifact of the balancing convention | positive under all four conventions (0.28 to 0.50 log points) and every branch-rating rule | direction held; the pre-registered mechanism did not |
| 6.3 | H1 needs a central controller | as a randomized-start TOU rate, 27% of feeders still gain | held in a smaller minority |

## 3. Public utility-derived feeder models (track V.2)

The synthetic population's representativeness was the largest open question after the
first release. Track V.1 compares the population with published benchmarks. Track V.2
runs the same saturation metric in OpenDSS on seven public circuits: EPRI Ckt5, Ckt7,
Ckt24, J1, K1 and M1 and the IEEE 8500-node feeder, fetched at a pinned commit. Each
circuit keeps its own allocated loads, shaped by this repo's household profile at one
reference station (Baltimore-Washington, climate zone 4), and receives this repo's EV
fleet. The five circuits that model individual customers are run under unmanaged
charging, the single-boundary timer and four staggered boundaries, over 12 independent
draws, checking the 12 highest-demand hours of the two design days (the synthetic
evaluator checks all 48, so this can only raise the real-circuit levels). Within a draw
every strategy gets the same vehicles in the same adoption order. A service area below is
the set of service transformers sharing one secondary network; on most circuits it is a
single transformer.

| Circuit | Customers | Before any EV, at its own allocated peak | First violation | 5% criterion: unmanaged | timer | staggered |
|---------|-----------|------------------------------------------|-----------------|-------------------------|-------|-----------|
| EPRI Ckt24 (34.5 kV) | 3,890 | 44 service areas over nameplate; 1 customer node below 0.95 pu | undefined | 46.1% | 26.6% | 74.8% |
| EPRI Ckt5 | 1,372 | 20 service areas over nameplate; 15 customer nodes below 0.95 pu | undefined | 2.7% | 5.7% | 9.8% |
| EPRI J1 | 1,384 | within every limit; most loaded service area at 95.3% of nameplate | 0.6% | 47.5% | 26.2% | 68.6% |
| EPRI M1 | 1,467 | 1 service area over nameplate | undefined | 25.6% | 15.0% | 40.4% |
| IEEE 8500-node | 1,177 | 83 customer nodes below 0.95 pu | undefined | 0.4% | 2.0% | 0.8% |
| EPRI Ckt7 | not in the model (833 load points) | a rated primary line at 149%; 1,229 customer nodes below 0.95 pu | not run (loads aggregated at service transformers) | | | |
| EPRI K1 (13.2 kV) | 570 | 23 service areas over nameplate | not run (several customers per load) | | | |
| Synthetic zone 4, median (66 feeders) | | every limit at 95% or less (the population's screen) | 19.8% | 63.6% | 38.3% | 69.8% |

Medians over the 12 draws; the minimum and maximum of every cell are in
`results/realfeeders.json`.

> **Rescoped in place:** the first-violation EV saturation of claim 1 does not transfer.
> The circuits are not like the population: 6 of 7 are already over a steady-state limit
> at their own allocated peak, and none would pass the population's screen, so the
> first-violation level is undefined on six of them. On EPRI J1 it is 0.6% adoption
> (median of 12 draws, range 0.0% to 3.9%), against a synthetic zone 4 median of 19.8%.
> Claim 1's 22.5% is now labeled a property of the synthetic population.

Counted at more than 5% of service transformers overloaded, every circuit that models
individual customers still saturates below the synthetic zone 4 median, two of them inside
the synthetic interquartile range of 36.5% to 100%, so the synthetic levels are optimistic
under either criterion. The strategy directions were scored per circuit on the medians:
the single-boundary timer saturates below unmanaged charging on 3 of 5 circuits, against
89% of synthetic zone 4 feeders under the same criterion, and staggering beats the timer
on 4 of 5, against 95%. The timer direction fails on Ckt5 and IEEE 8500, the two circuits
where unmanaged charging takes customers below 0.95 pu almost at once and every strategy's
median is below 10%. Claims 2 and 7 are therefore stated for the synthetic population,
with claim 13 giving the real-circuit check.

## 4. Errors caught before publication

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

Found during the October 2026 revision:

10. The H2 mechanism written into the pre-registration was wrong. Track 6.1b re-estimated
    the coefficient under balancing conventions that make a load the exact mirror of a
    same-bus generator, and it stayed positive; the asymmetry sits at buses without
    generation. The pre-registered direction stands, and FINDINGS.md claim 8 carries the
    corrected explanation.
11. EPRI Ckt7 serves customers from three-phase banks of single-phase units sharing one
    secondary bus, and counting each unit as its own service transformer assigns a whole
    bank's customers to whichever unit is reached first. Service areas are now connected
    secondary networks rated at the summed kVA of their transformers.
12. The primary graph was first built from lines and transformers only. Ckt5 and the IEEE
    8500-node feeder each have a series reactor between the source and the substation,
    which disconnected the graph and put their primary reach at zero. Every
    power-delivery element is now an edge, zero-length unless it is a line.
13. EPRI M1 gives line lengths with no unit, which read as zero length; its line codes are
    annotated "ohms per 1000 ft", so its lengths are read as kft.
14. The IEEE 8500-node trunk is 397 kcmil ACSR left at OpenDSS's default 400 A rating,
    which reads as 139.6% loading at the circuit's own peak. Lines at exactly 400 A are
    now treated as unrated: their loading is reported but is not a limit.
15. One draw on one circuit is noise: across the 12 draws, J1's 5%-criterion level spans
    4.3% to 85.2%. Every real-circuit number is a median over 12 draws, with its range in
    the results, and each random component (EV ownership order, charger and session
    draws, stagger groups) has its own seeded stream, so adding a strategy cannot
    reshuffle another's draws.
16. The first full V.2 run crashed when regulators and capacitors failed to settle within
    OpenDSS's control-iteration limit at some load levels. Those power flows are now
    solved with the controls held at their settings from the circuit's own peak solution,
    and counted: 5 of 8,929 power flows, on J1 and the 8500-node feeder.
17. The tiny circuit written for the topology tests came out with four unitless lines
    instead of one: OpenDSS resets a line's length unit when impedances follow `units=`.
    The failing test caught it. In the real circuits other than M1, the unitless lines are
    switch and connector stubs no longer than 0.001 length units, plus Ckt24's 1-unit tie
    to an equivalent load for its substation's other feeders; all are read as zero length.
18. V.2 first counted EPRI Ckt7's load points as customers, which put its installed
    transformer kVA per customer above every synthetic feeder. The model gives one load
    per transformer drop and sets no customer count, and the derived Ckt7 value behind
    V.1's lower benchmark bound (3.4 kVA per customer, from Postigo Marcos et al. 2017)
    implies several customers per load. Ckt7's customer statistics are now left empty, and
    claim 13 counts five of the six circuits that carry a customer count.
