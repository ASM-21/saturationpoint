# SaturationPoint: findings

Version 1.1.1, tag `findings-2026-10` (the first release is `findings-2026-09`). Every
number below is recomputed from `results/*.json` by `tools/check_claims.py`, and the build
fails if the prose drifts. Each claim says whether its number is measured (computed
directly from a public dataset) or modeled (the output of a model this repo implements).
Where the October 2026 literature review or the real-feeder check changed a claim, the
claim says what changed.

## Scope conditions (apply to every claim)

- The feeders are a synthetic feeder population of 300 feeders: 12.47 kV radial trunks,
  half behind a regulated substation and half behind an explicit source impedance, sampled
  from a stated parameter box and kept only if every limit sits at 95% or less at today's
  load. Draws that fail are mostly long, high-impedance feeders a real utility would fix
  with a mid-line regulator the model does not have, so the population skews short.
- The population sits inside published US ranges on customers per feeder, trunk length
  and installed transformer kVA per customer, but it is lighter than the typical
  utility-validated feeder and has more headroom than seven public utility-derived
  circuits, so its saturation levels are optimistic, and first-violation levels are a
  property of the synthetic population rather than of real feeders (claim 13).
- "Saturation" means a steady-state limit: branch ampacity, service-transformer nameplate,
  or service voltage below ANSI Range A (0.95 pu). It never means protection, transformer
  aging, flicker, unbalance, or dynamic and ride-through behaviour.
- Time resolution is hourly over two real TMY3 design days per feeder (the station's
  coldest and hottest day). Claim 3 measures what that hides.
- EV charging energy and power distributions come from ACN-Data, which is workplace and
  campus charging; home arrival times are an assumption, stress-tested in claim 2.
  Measured the way two UK field trials report (track V.1), the model's after-diversity
  peak across 2,000 vehicles is 20.5% of the mean charger rating, inside Low Carbon
  London's under 30%, and vehicles stay plugged in for 13.5 hours on average, in line with
  Electric Nation's over 12. Its sessions are longer and more frequent than Electric
  Nation's UK drivers' (3.0 hours and 4.5 plug-ins a week, against 1.5 hours and about
  three); the model's daily energy is an assumed US figure, and claim 12 varies it.
- Money numbers use stated average prices, not a population-weighted national average,
  and every assumption sits in the `inputs` field of the result that uses it.

## The argument

**1. The distributed loads saturate the synthetic feeders at modest adoption, and on
different equipment than the point load.** (modeled) With unmanaged charging and
transformers held to nameplate, the median feeder hits its first steady-state limit at
22.5% EV adoption. Allowing 120% of nameplate, the analyst choice that moves this number
most, gives 52.9% on the robustness sweep's 100 feeders, but that case is a sensitivity
bound, not a planning limit: IEEE C57.91 sets above-nameplate loading by winding
hottest-spot temperature and loss of life, not by a fixed percentage, and the literature
review found no utility planning rule of that form. Heat pumps alone saturate the median
feeder at 21.8% of gas-heated homes, and by climate zone the spread runs from 100.0% (zone
1, no heating load to add) down to 0.4% (zone 7). Service transformers bind first for
both. A concentrated point load behaves differently: sited 60% of the way down the trunk,
the median feeder hosts 3.1 MW firm (1.9 MW to 9.1 MW across siting and the other analyst
choices, and 2.5 MW if every primary branch is held to a 400 A planning limit), the 90th
percentile 9.8 MW, the largest 12.8 MW, and voltage, not current, binds on 79% of feeders.
Only 10% of feeders can host 10 MW and 0% can host 25 MW, which is what first principles
say: utilities commonly plan a 12.47 kV main trunk for 400 A normal and 600 A emergency
loading, about 8.6 and 13.0 MVA. Data centers of the size in the trade press are a
transmission question, which is why the point load in chapter 4 is scoped to what a feeder
can carry and the large-load question moves to the transmission model of claim 8. Claim 13
shows the 22.5% level does not carry over to real circuits.

**2. A single-boundary TOU timer makes EV saturation worse, and that result is about
synchronization, not about TOU.** (modeled) With every driver obeying one off-peak
boundary, median saturation falls from 22.5% to 15.2%; the timer is worse than doing
nothing on 63% of feeders, and at 40% adoption the feeder peak is 1.14x the unmanaged
peak. This replicates Jones et al. (2022) on a feeder population; they find peaks up to
20% higher on 10 US feeders when most charging starts at the off-peak boundary.
Feeder-level valley filling is best at the median (38.2%) but is worse than unmanaged on
13% of feeders, because it flattens the feeder head without seeing the service transformer
it lands on, consistent with the finding in arXiv 2508.15092 that balancing grouped by
grid asset beats feeder-level control. Falsification (1.8) breaks the synchronization:
with 30% of drivers responding the timer peak drops to 0.97x unmanaged, and spreading
timer settings over a two-hour window centred on the boundary takes it to about parity.
Track 1.9, added after the review found the UK Smart Charge Points Regulations' 600-second
default random delay, asks how much spread is needed at 1-minute resolution: a delay of up
to 600 seconds removes 87% of the switch-on step it was designed for but leaves the peak
at 1.19x unmanaged, still worse on 93% of feeders; a delay of up to an hour leaves it at
1.13x; parity takes a spread of about 3 hours, comparable to a charging session, because
the plateau is the problem, not the ramp. On public utility-derived circuits the timer
direction holds on 3 of 5 (claim 13).

**3. The hourly model understates the synchronized peak, so claim 2 is conservative.**
(modeled) An independent 1-minute discrete-event simulator (1.7) finds the TOU-timer
spike is 1.20x its own hourly average, against 1.10x for unmanaged charging. The
correction runs in the direction of claim 2.

**4. Heat pump payback against natural gas is a price question before it is a climate
question, and grid impact tracks design temperature, not climate zone.** (modeled) At the
assumed $0.165/kWh and $1.45/therm, heat pumps never pay back on operating cost against
natural gas in zones 4 through 7. The reason is visible in the breakeven electricity
price: $0.179/kWh in zone 3, $0.144/kWh in zone 5 and $0.120/kWh in zone 7. Against other
fuels the answer reverses, as Wilson et al. (2024) find on ResStock's national sample:
track 2.9 runs the same homes and hours against propane, fuel oil and resistance heat, and
the heat pump pays back in every zone, in 5.5 years against propane, 5.3 years against
fuel oil and 2.3 years against resistance heat in zone 5. The federal 25C credit ended for
equipment placed in service after 31 December 2025 (P.L. 119-21), and a Department of
Energy program notice effective 29 May 2026 ended the federal rebate for switching from
gas, so no federal incentive closes the gas gap (track 2.5); the rebate still covers
replacing electric resistance heat, which already pays back fastest. Across feeders, heat
pump saturation tracks the station's 99% design temperature (Spearman 0.83) somewhat more
closely than its heating degree days (-0.74), and most feeders are already winter-binding
at zero heat pumps; that is consistent with Waite & Modi (2020) on cold-weather peaks and
with the finding that peak heating demand moves differently from average heating demand.
The model's realized seasonal COP in zones 6 and 7 (2.5 and 2.2) is at or above the 1.8 to
2.3 measured on cold-climate units in Minnesota homes (LITERATURE.md), so cold-zone heat
pump loads are if anything understated. The early-replacement ratio of 3.11 in track 2.6
is an identity (full cost over incremental cost), not a finding; the zone-varying payback
gap in years is what the track reports. A method note from the degree-day cross-check
(2.7): the hourly and daily min/max methods differ by 1.26x in Phoenix on the same TMY3
file, more than the two independent data sources disagree.

**5. Loads co-occur without always interacting, but the tail interacts hard.** (modeled)
Most of the time the two distributed loads stress different equipment in different
seasons, so the median feeder loses little of one load's capacity when the other is
present at half its own capacity; heat pumps saturate first on 57% of feeders. The tail is
where interaction lives: at the 90th percentile a heat pump fleet loses 71% of its
standalone capacity to that EV background. Grown together, the two loads saturate the
median feeder at 8.2% adoption of each, against 11.0% if they did not interact at all (the
lower of the two standalone limits). At the fixed co-occurrence scenario used in chapters
4 and 5 (20% EV and 20% heat pumps), 69% of feeders are already over a limit before
anything else is added, and 71% have under 0.25 MW of point-load headroom left. The
two-load part of this is a replication of Edmunds et al. (2021) and Damianakis et al.
(2023).

**6. H1: managing EV charging frees capacity for the other loads, strongly for firm point
load and only in a minority of feeders for heat pumps, and a post-hoc diagnostic shows
why.** (modeled; pre-registered in PREREGISTRATION.md) At 20% EV adoption, valley-filled
instead of unmanaged, firm point-load headroom rises by a median +331 kW (95% CI 220 to
403 kW), above the pre-registered minimum detectable effect of 318 kW. For heat pumps the
typical feeder does not change (median +0.0 points, 95% CI 0.0 to 0.0); the effect is
concentrated: 36% of feeders gain, 10% lose, the rest are unchanged, and the signed-rank
test on the changes gives p = 9.5e-09 against a minimum detectable effect of 3.5 points.
Two falsifications: at each feeder's own adversarial worst-case mix (4.7) the heat pump
spillover stays at median +0.0 points with 16% of feeders gaining, and with the
flexibility delivered as a TOU rate with a randomized start and 60% response instead of a
central controller (6.3) it stays at median +0.0 points with 27% of feeders gaining. The
spillover survives both, in a smaller minority of feeders. Heat pump capacity was the
pre-registered primary outcome and point-load headroom the secondary outcome, so the
strong result here is on the secondary outcome and is reported that way. Why the primary
is null: the literature review proposed that valley filling moves EV energy into the cold
overnight hours when heat pump load peaks, and a post-hoc diagnostic in 4.3 bears that
out. The share of winter-day EV energy landing in the six hours of highest heat pump load
rises from 10.4% under unmanaged charging to 38.5% under valley filling, and the share of
feeders whose heat pump limit binds overnight goes from 3% to 63%. The coordinator never
sees heat pump load, so it frees the evening and fills the night. The search found no
published quantification of this cross-load spillover. The independent recomputation of
the stacked evaluator (4.6) agrees to 9e-10.

**7. A rate-design change with no hardware beats a single boundary and beats doing
nothing.** (modeled) Staggering the off-peak start across four customer groups, same
prices, raises median EV saturation from 15.2% (single boundary) to 25.9%, above the
unmanaged 22.5%, and cuts the feeder peak below the unmanaged one. The median paired gain
is +6.4 points, significant and above its minimum detectable effect (track 6.2); it is
the least stable level in the robustness sweep, +2.6 points on a resampled population.
Staggered TOU segments are a published tariff design (Kauschke et al. (2025), on an
Australian network); what this track adds is a US population-scale measurement, and
claim 13 re-tests the direction on real circuits.

**8. H2: under distribution-factor cost allocation a load is allocated more upgrade cost
per MW than a generator of the same size at the same bus, but the pre-registered
explanation was wrong.** (modeled; pre-registered) On the IEEE 118-bus test system, the
load coefficient in log(cost per MW) is 0.43 log points (95% CI 0.27 to 0.60), clustered
by bus, with MW and area controls: roughly 1.5x. The pre-registration attributed this to
the counterparty (a new generator is balanced against the load fleet, a new load against
the generation fleet). Track 6.1b tested that by re-estimating under every balancing
convention, including three under which a load is the exact mirror image of a same-bus
generator: the coefficient stays positive throughout, 0.28 to 0.50 log points, and across
every branch-rating rule tried (0.22 to 0.58), so the counterparty is not what produces
it. The asymmetry sits at buses without generation, 0.49 (95% CI 0.34 to 0.64), and is
indistinguishable from zero at the 19 buses that have generation, 0.14 (95% CI -0.48 to
0.76): a new load at a bus that already imports adds to flows the base dispatch already
loads, while a same-bus generator pushes against them. That gives the claim a scope
condition and a falsifiable prediction: it should hold in import-dependent load pockets
and can reverse at export-constrained generation hubs. The network, its ratings and its
unit costs are assumed, so this is a claim about the allocation mechanism and not about
any real system's costs; the empirical version is BLOCKED because no public dataset of
allocated large-load interconnection costs exists. The search found no study comparing the
allocation for a load and a generator at the same bus, and the question is live: FERC's 18
June 2026 show-cause orders under section 206 of the Federal Power Act, which followed its
large-load rulemaking docket (RM26-4-000), require every RTO and ISO to justify or revise
its large-load interconnection rules. This repo takes no position in those or any other
pending proceedings.

**9. Announced large-load pipelines should be read through measured queue attrition.**
(measured) Of generation interconnection requests submitted 2010-2019, 6.3% reached
operation within five years (competing-risks estimate, withdrawal as the competing
event). That is a stricter, time-bounded counterpart of the cumulative share LBNL
publishes, and the same data file reproduces LBNL's own headline for 2000-2019 requests:
12.6% of capacity operational, 77.4% withdrawn and 9.9% still active, against the
published 13%, 77% and 10%. The file has no load requests by design (it covers power
plants seeking interconnection), which is why track 3.1 is blocked. Applying generation
attrition to a load pipeline is an analogy across industries, and every plausible
adjustment (1.5x or 2x the withdrawal hazard, track 3.8) makes the expected online
capacity smaller, never larger.

**10. Flexibility at the distribution level is paid for in long curtailment windows.**
(modeled) A point load that can drop 30% of its nameplate whenever the feeder needs it can
be sized 1/(1 - 0.3) = 1.43x larger (an identity), but at that nameplate it must curtail
in about 14 of the 24 hours of each design day, because distribution peaks are broad. That
is the steady-state feeder version of the flexible-connection results in arXiv 2510.11476
and arXiv 2604.05376, and it leaves the ride-through question of arXiv 2609.03030
untouched. The search found no distribution-level flexible-connection study that reports
curtailment hours; arXiv 2604.20185 is the nearest.

**11. In one currency, the cheapest flexibility is a randomized start, and naive heat pump
pre-heating removes capacity.** (modeled) At 10% EV and 10% heat pump adoption, scored as
firm point-load headroom released per feeder (population mean, because most feeders do not
change and every median is zero): feeder-coordinated managed charging releases +395 kW, a
TOU rate with a randomized start +256 kW, and a 2-hour heat pump pre-heat -102 kW, because
moving heat into the hours before the winter peak lands it on the morning load, the same
rebound UK and Pacific Northwest field trials report. At assumed program costs that is
$2.5 per kW-year for the randomized start against $19.6 per kW-year for managed charging.
The managed-charging assumption ($60 per EV-year) sits near the $50 per vehicle-year
participation incentive Brattle proposed for a utility managed-charging program (2021); no
published cost was found for a randomized-start rate, so the levels are illustrative. The
ordering survives halving or doubling the managed-charging cost and halving the heat pump
control cost, and flips only when the randomized start costs ten times more (track 5.5).
The two currencies agree on the population ranking but name the same best intervention on
only 52% of feeders that have a strict winner under both, so a feeder-level program choice
depends on the metric.

**12. Every headline direction survives every analyst choice; the levels do not.**
(modeled) Flipping the transformer loading limit, the voltage floor, the siting of the
point load, the daily EV energy, the population seed and the trunk planning limit moves
the quoted levels a long way (see the spans in FALSIFICATION.md) but never reverses a
direction the argument relies on.

**13. Checked against real feeders, the synthetic levels are optimistic, the
first-violation level is a property of the synthetic population, and the strategy
directions mostly carry over.** (structure measured, saturation modeled) Track V.1
compares the population with published benchmarks. It sits inside the published ranges for
customers per feeder, trunk length and installed transformer kVA per customer, and inside
the PNNL 12.47 kV taxonomy's range of peak load, but it is lighter than the typical
utility-validated feeder behind NREL's SMART-DS (54% of feeders fall below that range's
4.2 MW lower bound), only 35% of feeders fall inside the derived range of customers per
service transformer, and its first trunk section is rated above the 400-600 A planning
range on 74% of feeders. Track V.2 runs the same metric, with the same EV fleet and
household profile, on seven public utility-derived circuits (EPRI Ckt5, Ckt7, Ckt24, J1,
K1 and M1 and the IEEE 8500-node feeder), each at its own allocated peak. Seven public
circuits are not a sample of US feeders, but they differ from the population in one
direction. They are heavier: five of the six whose models carry a customer count have more
installed service transformer kVA per customer than any synthetic feeder, and all seven
serve allocated peaks at the 66th to 100th percentile of the population. And they run
closer to their limits: 6 of 7 are already over a steady-state limit before any EV
(service transformers above nameplate on four of them, customers below 0.95 pu on four,
and a rated primary line on one), and none would pass the population's screen. IEEE C57.91
allows service transformers above nameplate at peak within thermal limits, so a screen
that keeps every element at 95% of its rating is stricter than the way these circuits are
loaded. The first-violation level is therefore undefined on six of the seven, and on the
seventh, EPRI J1, whose most loaded service area is at 95.3% of nameplate before any EV,
it is 0.6% adoption (median of 12 draws, range 0.0% to 3.9%) against a synthetic zone 4
median of 19.8%. Counted at more than 5% of service transformers overloaded, which ignores
elements already over before any EV, the five circuits that model individual customers all
saturate below the synthetic zone 4 median of 63.6%: J1 at 47.5% and Ckt24 at 46.1% inside
the synthetic interquartile range of 36.5% to 100%, M1 at 25.6% below it, and Ckt5 and
IEEE 8500 at 2.7% and 0.4%, where unmanaged charging takes customers below 0.95 pu almost
at once. The strategy directions carry over, less reliably than on the synthetic
population: under the same criterion the single-boundary timer saturates below unmanaged
charging on 3 of 5 circuits, against 89% of synthetic zone 4 feeders, and staggering beats
the timer on 4 of 5, against 95%. The exceptions are Ckt5 and IEEE 8500, where every
strategy's median is below 10%. Sitting inside published ranges (V.1) did not make the
population representative of these circuits; NREL's SMART-DS feeders are the larger test
(CONTRIBUTING.md item 1).

## Blocked

Four tracks are BLOCKED and carry no number: 1.5 (utility EV forecasts vs adoption), 3.1
(large-load vs generation queue timing: 0 of 36,441 LBNL rows are load requests, by
design), 3.2 and 3.7 (announced data center capacity vs forecasts), and the empirical half
of 6.1. Each record in results/ states what data would unblock it.

## Falsification criterion for the whole program

The program's lead result (claim 6) is falsified if a charging schedule a real aggregator
could run, on real feeders, removes the point-load spillover. CONTRIBUTING.md item 2 is
that test. Claim 13 is falsified, in the direction of making the synthetic levels usable,
if the saturation metric run on SMART-DS feeders (CONTRIBUTING.md item 1) lands inside
the synthetic population's interquartile range.
