# SaturationPoint: falsification record

Every attempt made to break the results, what it tried, and what happened. Four kinds:
attacks on the analyst's choices (section 1, including the transformer limit stated as a
temperature), attacks on the model built into the chapters (section 2), checks against
public feeder models (section 3), and the bugs that testing and re-auditing caught before
publication (section 4). Numbers are recomputed from `results/` by
`tools/check_claims.py`.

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
| Staggering gain | +8.2 points | +2.6 to +20.4 points | the population draw |

> **Rescoped in place:** the README's 22.5% EV saturation is a nameplate-limit number.
> Allowing 120% of nameplate more than doubles it, so the headline states the limit it
> assumes; after the literature review the 120% case is called a sensitivity bound,
> because IEEE C57.91 sets above-nameplate loading thermally rather than as a percentage,
> and track R.2 below states the limit that way. The 3.1 MW point-load figure is for a
> load 60% of the way down the trunk; sited at the substation the same feeders host about
> three times as much, and a 400 A trunk cap cuts the median to 2.5 MW. The staggering
> gain is the least stable level: on a resampled population it is +2.6 points, still
> positive but on only 60% of feeders.

The trunk-limit variants leave every EV number unchanged: no primary branch reaches 400 A
before a service transformer or the voltage floor binds.

### The transformer limit as a temperature (track R.2)

IEEE C57.91 limits winding hottest-spot temperature and the insulation aging it causes,
not loading as a percentage of nameplate, so track R.2 re-runs the EV and heat pump
headlines on all 300 feeders with the service-transformer test stated that way: the
standard's Clause 7 thermal model with assumed parameters (`shared/thermal.py`), driven by
each station's hourly air temperature on its two design days, each day repeated to its
daily steady state. The normal-life criterion holds a day's insulation aging to a normal
day's and the hottest spot to 120°C; the gassing criterion holds only the hottest spot, to
the 140°C above which the standard warns of gas bubbles in the oil. Lines and voltage are
tested exactly as everywhere else. Medians on 300 feeders:

| Transformer limit | EV, unmanaged | EV, single-boundary timer | Heat pumps | Timer worse than unmanaged on | No EV limit by 100% adoption on | A transformer binds EV on |
|-------------------|---------------|---------------------------|------------|------------------------------|---------------------------------|---------------------------|
| Nameplate kVA (the headline) | 22.5% | 15.2% | 21.8% | 63% | 7% | 84% |
| Flat 120% of nameplate | 54.4% | 29.2% | 33.3% | 77% | 20% | 65% |
| C57.91 normal life | 78.7% | 47.8% | 38.6% | 67% | 38% | 37% |
| C57.91 gassing limit | 97.8% | 54.4% | 40.1% | 68% | 49% | 14% |

The last column counts only the feeders that reach a limit below 100% adoption.

> **Rescoped in place:** claim 1 now calls the nameplate level a conservative planning
> number and gives the thermal level beside it. Where a transformer still binds under the
> normal-life criterion it is carrying a median 1.50 per unit in winter and 1.21 in summer
> at saturation, and as the transformer limit relaxes, voltage takes over as the binding
> constraint. The timer direction of claim 2 holds under every transformer criterion.

The thermal parameters are analyst choices of their own: with the oil time constant at 2 h
or 4 h and the loss ratio at 2 or 9, the normal-life EV median runs 69.0% to 86.3% and the
heat pump median 37.5% to 39.8%. Air temperature stands in for the warmer surroundings of
a pad-mounted unit, which would lower every thermal level, and no transformer is assumed
to be aged already.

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
| 4.3 | the H1 null on heat pumps has no mechanism | valley filling moves winter EV energy into the heat pump peak hours (10.4% to 38.5%) | mechanism supported post-hoc; track 4.8 tested it |
| 4.6 | the vectorized evaluator has a coding error | an independent per-hour recomputation agrees to 9e-10 | held (after the fix in section 4) |
| 4.7 | H1 only holds at a benign load mix | at each feeder's worst-case mix 16% of feeders still gain heat pump capacity | held in a smaller minority |
| 4.8 | the H1 null is the coordinator's blindness to heat pump load (pre-registered) | a feeder-level fill that sees heat pumps cuts the feeders that lose from 10% to 8% but still puts 27.4% of winter EV energy in their peak hours; a per-transformer fill gains on 57% and costs none | explanation not supported as stated; claim 6 corrected |
| 5.5 | the flexibility ranking restates the cost assumptions | stable when managed charging costs half or double or heat pump control half; flips when the randomized start costs 10x | scoped |
| 5.6 | chapter 5 holds when only some enrolled vehicles respond (pre-registered) | at phantomload's measured residential realisation of 42.9%, managed charging keeps 31% of its firm headroom gain (95% CI 14% to 49%) and costs $64.3 per kW-firm-year against $5.8 for the randomized start | ordering held; both shape predictions failed |
| 6.1b | H2 is an artifact of the balancing convention | positive under all four conventions (0.28 to 0.50 log points) and every branch-rating rule | direction held; the pre-registered mechanism did not |
| 6.3 | H1 needs a central controller | as a randomized-start TOU rate, 27% of feeders still gain | held in a smaller minority |
| V.1 | the home-charging model's timing is unlike US homes | unmanaged, the fleet peaks in the 19:00 hour at 20.5% of charger power; EV Project homes without a TOU rate peaked in the 20:00 hour at 19.7% | held; the check found error 19 in section 4 |
| V.1 | the heat pump COP curve is optimistic in deep cold | at -21.1°C the model gives 1.77 where a Canadian test house measured 1.5; at +4.9°C, 3.01 against 3.0 | scoped: cold-zone heat pump load is if anything understated |

## 3. Public feeder models (tracks V.2 and V.3)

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
| EPRI Ckt24 (34.5 kV) | 3,890 | 44 service areas over nameplate; 1 customer node below 0.95 pu | undefined | 46.1% | 26.6% | 86.5% |
| EPRI Ckt5 | 1,372 | 20 service areas over nameplate; 15 customer nodes below 0.95 pu | undefined | 2.7% | 5.7% | 17.6% |
| EPRI J1 | 1,384 | within every limit; most loaded service area at 95.3% of nameplate | 0.6% | 47.5% | 26.2% | 71.3% |
| EPRI M1 | 1,467 | 1 service area over nameplate | undefined | 25.6% | 15.0% | 45.7% |
| IEEE 8500-node | 1,177 | 83 customer nodes below 0.95 pu | undefined | 0.4% | 2.0% | 3.9% |
| EPRI Ckt7 | not in the model (833 load points) | a rated primary line at 149%; 1,229 customer nodes below 0.95 pu | not run (loads aggregated at service transformers) |  |  |  |
| EPRI K1 (13.2 kV) | 570 | 23 service areas over nameplate | not run (several customers per load) |  |  |  |
| Synthetic zone 4, median (66 feeders) |  | every limit at 95% or less (the population's screen) | 19.8% | 63.6% | 38.3% | 68.5% |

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
the synthetic interquartile range of 36.5% to 100%, so next to these circuits the
synthetic levels are optimistic under either criterion. The strategy directions were
scored per circuit on the medians: the single-boundary timer saturates below unmanaged
charging on 3 of 5 circuits, against 89% of synthetic zone 4 feeders under the same
criterion, and staggering beats the timer on 5 of 5, against 94%. The timer direction
fails on Ckt5 and IEEE 8500, the two circuits where unmanaged charging takes customers
below 0.95 pu almost at once. Claims 2 and 7 are therefore stated for the synthetic
population, with claim 13 giving the check on public feeder models.

### One NREL SMART-DS feeder (track V.3)

FINDINGS.md set a falsification test for claim 13 in v1.1.0: the claim is falsified, in
the direction of making the synthetic levels usable, if the saturation metric run on
SMART-DS feeders lands inside the synthetic population's interquartile range. SMART-DS is
itself synthetic: NREL generated its feeders to match utility statistics and calls them
realistic but not real, so the feeder below is kept out of V.2's seven-circuit tallies.
NREL's data lake is not reachable from the build environment; one Austin feeder (1,010
customers, 379 service transformers) and an August 2018 slice of its load shapes are,
vendored by a public GitHub repository and fetched at a pinned commit with every file's
sha256 checked. Track V.3 runs V.2's protocol on it three ways: with the reference
station's household profile, as V.2 does; with Houston's, the one station in the set in
Austin's climate zone; and on the feeder's own load shapes over its coincident-peak day,
summer only. Each load is first set to its own value at the feeder's coincident August
peak, because SMART-DS gives every load its own annual peak (the loads sum to about twice
the coincident peak). Medians of 12 draws:

| Run | Before any EV | First violation | 5% criterion: unmanaged | timer | staggered | Synthetic comparator, 5% criterion interquartile range | Percentile in it |
|-----|---------------|-----------------|-------------------------|-------|-----------|--------------------------------------------------------|------------------|
| Baltimore profile (the V.2 protocol) | within every limit; most loaded service area at 70.6% of nameplate | 33.6% | 56.2% | 28.9% | none by 100% | synthetic zone 4 feeders: 36.5% to 100% | 47th |
| Houston profile (Austin's climate zone) | within every limit; most loaded service area at 70.6% of nameplate | 26.4% | 78.1% | 47.1% | none by 100% | synthetic zone 2 feeders: 37.2% to 100% | 49th |
| its own August load shapes, summer only | within every limit; most loaded service area at 80.0% of nameplate | 61.1% | none by 100% | 95.1% | none by 100% | synthetic zone 2 feeders: 37.2% to 100% | 88th |

> **Rescoped in place:** the test is met on the one feeder tested. The protocol run's 5%
> level (56.2%) sits at the 47th percentile of the synthetic zone 4 feeders, and its
> first-violation level (33.6%) is inside their interquartile range too. Claim 13 no
> longer calls the synthetic levels optimistic without qualification: the utility-derived
> test circuits saturate far below them and this SMART-DS feeder near their middle, so the
> public models bracket them. One feeder is not the dataset; CONTRIBUTING.md item 1 is the
> larger test.

The two kinds of public model differ most in how heavily their service transformers are
loaded. The SMART-DS feeder installs 17.4 kVA of service transformer per customer, more
than any synthetic feeder, and its most loaded transformer is at 71% of nameplate at the
allocated peak (80% on its own load shapes), while four of the utility-derived circuits
run transformers above nameplate before any EV. The repository that vendors the feeder
says its model files are byte-identical to NREL's; that is not verified here, and neither
is the clock of the load shapes (a 35,040-step year with no daylight-saving shift), which
matters only to the native run.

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
    and counted: 12 of 9,228 power flows, on J1 and the 8500-node feeder.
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

Found during v1.2.0 (present in every earlier tag; none was published):

19. A TOU boundary at 00:00 was read as "any time after 00:00", so the last of the four
    staggered groups (boundaries at 21:00, 22:00, 23:00 and midnight) started charging on
    arrival, which made one group in four unmanaged in every staggered result (tracks 6.2,
    R.1, V.2 and V.3). Checking the EV model against the US EV Project's midnight-TOU data
    caught it: a fleet on a midnight timer peaked in the same hour as unmanaged charging.
    A boundary before noon is now read as the next morning's. On the synthetic population
    the staggered median moved from 25.9% to 25.8% and the median paired gain from +6.4 to
    +7.4 points; on the robustness sweep's base it moved from +10.5 to +8.2 points. On the
    public circuits staggering now beats the timer on 5 of 5 circuits instead of 4 of 5,
    and the staggered medians rose on all five. The helper that builds staggered tariffs
    had the same reading and priced that group's whole day off-peak; no result used it,
    and it is fixed too.
