# SaturationPoint: findings

Version 1.0.0, tag `findings-2026-09`. Every number below is recomputed from
`results/*.json` by `tools/check_claims.py`, and the build fails if the prose drifts.
Each claim says whether its number is measured (computed directly from a public dataset)
or modeled (the output of a model this repo implements, run on synthetic feeders).

## Scope conditions (apply to every claim)

- The feeders are a synthetic feeder population of 300 feeders: 12.47 kV radial trunks,
  half behind a regulated substation and half behind an explicit source impedance, sampled
  from a stated parameter box and kept only if feasible at today's load. Draws that fail
  are mostly long, high-impedance feeders a real utility would fix with a mid-line
  regulator the model does not have, so the population skews short.
- "Saturation" means a steady-state limit: branch ampacity, service-transformer nameplate,
  or service voltage below ANSI Range A (0.95 pu). It never means protection, transformer
  aging, flicker, unbalance, or dynamic and ride-through behaviour.
- Time resolution is hourly over two real TMY3 design days per feeder (the station's
  coldest and hottest day). Claim 3 measures what that hides.
- EV charging energy and power distributions come from ACN-Data, which is workplace and
  campus charging; home arrival times are an assumption, stress-tested in claim 3.
- Money numbers use stated average prices, not a population-weighted national average,
  and every assumption sits in the `inputs` field of the result that uses it.

## The argument

**1. The distributed loads saturate feeders at modest adoption, and on different
equipment than the point load.** (modeled) With unmanaged charging and transformers held
to nameplate, the median feeder hits its first steady-state limit at 22.5% EV adoption
(52.9% if transformers may carry 120% of nameplate, the analyst choice that moves this
number most; see FALSIFICATION.md); heat pumps alone saturate the median
feeder at 21.8% of gas-heated homes, but by climate zone the spread runs from 100.0% (zone 1, no
heating load to add) down to 0.4% (zone 7). Service transformers bind first for both. A
concentrated point load behaves differently: sited 60% of the way down the trunk, the
median feeder hosts 3.1 MW firm (1.9 MW to 9.1 MW across siting and the other analyst
choices), the
90th percentile 9.8 MW, the largest 12.8 MW, and voltage, not current, binds on 79% of
feeders. Only 10% of feeders can host 10 MW and 0% can host 25 MW. This is also the
validity check chapter 4 depends on: data centers of the size in the trade press do not
interconnect at distribution, so the point load in chapter 4 is scoped to what a feeder
can physically carry, and the large-load question moves to the transmission model of
claim 8.

**2. A single-boundary TOU timer makes EV saturation worse, and that result is about
synchronization, not about TOU.** (modeled) With every driver obeying one off-peak
boundary, median saturation falls from 22.5% to 15.2%; the timer is worse than doing
nothing on 63% of feeders, and at 40% adoption the feeder peak is 1.14x the unmanaged
peak. Feeder-level valley filling is best at the median (38.2%) but is worse than
unmanaged on 13% of feeders, because it flattens the feeder head without seeing the
service transformer it lands on. Falsification (1.8) breaks the synchronization: with 30%
of drivers responding the timer peak drops to 0.97x unmanaged, and a one-hour spread in
timer settings takes it to about parity. The rebound peak is real where response is
near-universal and synchronized and disappears quickly otherwise. Prior work already
shows the effect (see LITERATURE.md); this is corroboration on a feeder population.

**3. The hourly model understates the synchronized peak, so claim 2 is conservative.**
(modeled) An independent 1-minute discrete-event simulator (1.7) finds the TOU-timer
spike is 1.20x its own hourly average, against 1.10x for unmanaged charging. The
correction runs in the direction of claim 2.

**4. Heat pump payback is a price question before it is a climate question, and grid
impact tracks design temperature, not climate zone.** (modeled) At the assumed $0.165/kWh
and $1.45/therm, heat pumps never pay back on operating cost in zones 4 through 7. The
reason is visible in the breakeven electricity price: $0.179/kWh in zone 3, $0.144/kWh in
zone 5 and $0.120/kWh in zone 7. Across feeders, heat pump saturation tracks the station's
99% design temperature (Spearman 0.83) somewhat more closely than its heating degree days
(-0.74), and most feeders are already winter-binding at zero heat pumps. The early-replacement ratio of
3.11 in track 2.6 is an identity (full cost over incremental cost), not a finding; the
zone-varying payback gap in years is what the track reports. A method note from the
degree-day cross-check (2.7): the hourly and daily min/max methods differ by 1.26x in
Phoenix on the same TMY3 file, more than the two independent data sources disagree.

**5. Loads co-occur without always interacting, but the tail interacts hard.** (modeled)
Most of the time the two distributed loads stress different equipment in different
seasons, so the median feeder loses little of one load's capacity when the other is
present at half its own capacity; heat pumps saturate first on 57% of feeders. The tail is
where interaction lives: at the 90th percentile a heat pump fleet loses 71% of its
standalone capacity to that EV background. Grown together, the two loads saturate the
median feeder at 8.2% adoption of each, against 11.0% if they did not interact at all (the
lower of the two standalone limits). At the fixed co-occurrence scenario used in chapters 4 and 5
(20% EV and 20% heat pumps), 69% of feeders are already over a limit before anything else
is added, and 71% have under 0.25 MW of point-load headroom left. The two-load part of
this is a replication of Edmunds et al. (2021) and Damianakis et al. (2023).

**6. H1: managing EV charging frees capacity for the other loads, strongly for firm point
load and only in a minority of feeders for heat pumps.** (modeled; pre-registered in
PREREGISTRATION.md) At 20% EV adoption, valley-filled instead of unmanaged, firm
point-load headroom rises by a median +331 kW (95% CI 220 to 403 kW), above the
pre-registered minimum detectable effect of 318 kW. For heat pumps the typical feeder
does not change (median +0.0 points, 95% CI 0.0 to 0.0); the effect is concentrated: 36%
of feeders gain, 10% lose, the rest are unchanged, and the signed-rank test on the
changes gives p = 9.5e-09 against a minimum detectable effect of 3.5 points. Two
falsifications: at each feeder's own adversarial worst-case mix (4.7) the heat pump
spillover stays at median +0.0 points with 16% of feeders gaining, and with the
flexibility delivered as a TOU rate with a randomized start and 60% response instead of a
central controller (6.3) it stays at median +0.0 points with 27% of feeders gaining. The
spillover survives both, in a smaller minority of feeders. Heat pump capacity was the
pre-registered primary outcome and point-load headroom the secondary outcome, so the
strong result here is on the secondary outcome and is reported that way. The independent recomputation
of the stacked evaluator (4.6) agrees to 9e-10.

**7. A rate-design change with no hardware beats a single boundary and beats doing
nothing.** (modeled) Staggering the off-peak start across four customer groups, same
prices, raises median EV saturation from 15.2% (single boundary) to 25.9%, above the
unmanaged 22.5%, and cuts the feeder peak below the unmanaged one. The median paired gain
is +6.4 points, significant and above its minimum detectable effect (track 6.2); it is
the least stable level in the robustness sweep, +2.6 points on a resampled population. Prior
work already motivates de-synchronizing the signal; the population-level number is what
this track adds.

**8. H2: under distribution-factor cost allocation a load is allocated more upgrade cost
per MW than a generator of the same size at the same bus.** (modeled; pre-registered) On
the IEEE 118-bus test system, the load coefficient in log(cost per MW) is 0.43 log points
(95% CI 0.27 to 0.60), clustered by bus, with MW and area controls: roughly 1.5x. The
mechanism is the counterparty: a new generator is balanced against the load fleet, a new
load against the generation fleet. The network, its ratings and its unit costs are
assumed, so this is a claim about the allocation mechanism and not about any real
system's costs; the empirical version is BLOCKED because no public dataset of allocated
large-load interconnection costs exists.

**9. Announced large-load pipelines should be read through measured queue attrition.**
(measured) Of generation interconnection requests submitted 2010-2019, 6.3% reached
operation within five years (competing-risks estimate, withdrawal as the competing
event). Applying that rate to a load pipeline is an analogy across industries, and every
plausible adjustment (1.5x or 2x the withdrawal hazard, track 3.8) makes the expected
online capacity smaller, never larger.

**10. Flexibility at the distribution level is paid for in long curtailment windows.**
(modeled) A point load that can drop 30% of its nameplate whenever the feeder needs it can
be sized 1/(1 - 0.3) = 1.43x larger (an identity), but at that nameplate it must curtail
in about 14 of the 24 hours of each design day, because distribution peaks are broad. That
is the steady-state feeder version of the flexible-connection results in arXiv 2510.11476
and arXiv 2604.05376, and it leaves the ride-through question of arXiv 2609.03030
untouched.

**11. In one currency, the cheapest flexibility is a randomized start, and naive heat pump
pre-heating removes capacity.** (modeled) At 10% EV and 10% heat pump adoption, scored as
firm point-load headroom released per feeder (population mean, because most feeders do
not change and every median is zero): feeder-coordinated managed charging releases
+395 kW, a TOU rate with a randomized start +256 kW, and a 2-hour heat pump pre-heat
-102 kW, because moving heat into the hours before the winter peak lands it on the
morning load. At assumed program costs that is $2.5 per kW-year for the randomized start
against $19.6 per kW-year for managed charging. The ordering survives halving or doubling
any one program's cost and flips only when the randomized start costs ten times more
(track 5.5). The two currencies agree on the population ranking but name the same best
intervention on only 52% of feeders that have a strict winner under both, so a
feeder-level program choice depends on the metric.

**12. Every headline direction survives every analyst choice; the levels do not.** (modeled)
Flipping the transformer loading limit, the voltage floor, the siting of the point load,
the daily EV energy and the population seed moves the quoted levels a long way (see the
spans in FALSIFICATION.md) but never reverses a direction the argument relies on.

## Blocked

Four tracks are BLOCKED and carry no number: 1.5 (utility EV forecasts vs adoption), 3.1
(large-load vs generation queue timing: 0 of 36,441 LBNL rows are load requests), 3.2 and
3.7 (announced data center capacity vs forecasts), and the empirical half of 6.1. Each
record in results/ states what data would unblock it.

## Falsification criterion for the whole program

The program's lead result (claim 6) is falsified if a charging schedule a real aggregator
could run, on real feeders, removes the point-load spillover. CONTRIBUTING.md item 2 is
that test.
