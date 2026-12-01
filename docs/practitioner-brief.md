# Practitioner brief

On a synthetic feeder population, the results that carry over best are about how new
charging and heating load is coordinated, not about the exact adoption level at which a
feeder fills up. A single off-peak boundary that every enrolled vehicle follows makes
feeder saturation worse than doing nothing, staggering that boundary at the same prices
reverses it, and coordinating at the service transformer instead of the feeder head is
what frees capacity for heat pumps. Every number below is modeled on the synthetic feeder
population except claim 9, which is measured, so read the directions as the transferable
part and the levels as illustrative.

Each entry gives the [FINDINGS.md](../FINDINGS.md) claim, who it is for, what to do
differently and its caveat. Every number here is checked against `results/` by
`tools/check_claims.py`. Nothing here is a position on any pending regulatory proceeding.

## Claim 1: what saturates first

For: distribution planners screening EV and heat pump load growth. Screen service
transformers, not only the trunk, and say whether the transformer limit is nameplate or
the IEEE C57.91 thermal limit: with transformers at nameplate the median feeder saturates
at 22.5% EV adoption, and the thermal criterion moves that level a long way. Treat a firm
point load near the 3.1 MW median hosting level as a feeder question and anything at data
center scale as a transmission question. Caveat: modeled; levels belong to the synthetic
population.

## Claim 2: single-boundary TOU timers

For: rate designers writing EV TOU rates, and EV charging program designers. Avoid one
off-peak start time that every enrolled vehicle's timer follows. Under one boundary the
median saturation level falls from 22.5% to 15.2%, worse than unmanaged charging on 63%
of feeders. A charger's default random delay of a few minutes does not fix it; the spread
has to be about as long as a charging session. Caveat: modeled; the direction held on
most but not all public utility-derived circuits tested.

## Claim 3: hourly models understate the timer peak

For: planners who evaluate TOU programs with hourly load models. Expect hourly results to
understate a synchronized timer peak, and add a sub-hourly correction before approving a
timer-based design. Caveat: from a 1-minute simulator on the same synthetic feeders.

## Claim 4: heat pump payback and grid impact

For: state commission staff and program designers reviewing heat pump programs. Separate
gas-heated customers from propane, fuel oil and resistance customers: against natural gas,
payback hinges on the electricity price (a zone 5 breakeven of $0.144/kWh at the assumed
gas price), while against the other fuels it pays back in every zone. Screen grid impact
by the 99% design temperature rather than by climate zone. Caveat: modeled; prices are
stated assumptions.

## Claim 5: EVs and heat pumps together

For: distribution planners and commission staff reviewing load-growth filings. Study the
two loads together and look at the tail, not only the median feeder: at 20% EV and 20%
heat pump adoption, 69% of synthetic feeders are already over a limit. Caveat: modeled;
this replicates UK low-voltage studies on a US synthetic population.

## Claim 6: where managed charging helps heat pumps

For: EV charging program designers and distribution planners. If managed charging is
meant to make room for heat pumps, coordinate per service transformer. Feeder-head valley
filling frees firm point-load headroom (median +331 kW) but leaves heat pump capacity flat
on the median feeder. Caveat: modeled, and every enrolled vehicle is assumed to obey;
enrolled flexibility is not delivered flexibility (CONNECTIONS.md, seam 2).

## Claim 7: staggered off-peak starts

For: rate designers. Stagger the off-peak start across customer groups at the same
prices; the median saturation level rises to 25.8%, above unmanaged charging. Caveat:
modeled; it is the least stable level in the robustness sweep, and the design is a
published Australian tariff measured here at US population scale.

## Claim 8: load versus generator in cost allocation

For: large-load interconnection staff and commission staff reviewing allocation rules.
Check whether a new large load sits in an import-dependent pocket: on a test system a load
drew 0.43 log points more upgrade cost per MW than a same-size generator at the same bus
(95% CI 0.27 to 0.60), concentrated at buses without generation. Caveat: modeled on the
IEEE 118-bus test system with assumed ratings and costs; a mechanism, not cost levels.

## Claim 9: reading announced pipelines

For: large-load interconnection staff, commission staff reviewing load forecasts, and data
center developers. Discount announced pipelines by measured queue attrition: 6.3% of
2010-2019 generation requests reached operation within five years. Caveat: measured on
generation requests; applying it to load is an analogy, and every plausible adjustment
lowers it.

## Claim 10: flexible connections on a feeder

For: data center developers and large-load interconnection staff. A distribution-level
flexible connection that sizes a load up must plan for long curtailment: about 14 of the
24 hours of each design day at 30% flexibility. Caveat: modeled, steady state only, no
ride-through.

## Claim 11: pricing flexibility programs

For: EV charging program designers and commission staff reviewing program filings. Compare
programs in firm headroom per dollar: a randomized-start TOU rate came out at $2.5 per
kW-year against $19.6 per kW-year for managed charging, and naive heat pump pre-heating
removed capacity. Caveat: program costs are assumptions, so the levels are illustrative,
and the winner on a given feeder depends on the metric.

## Claim 12: directions, not levels

For: anyone reading a saturation study, this one included. Ask for levels under flipped
analyst choices; here directions held and levels moved a long way. Caveat: modeled.

## Claim 13: before borrowing any level

For: distribution planners. Before applying a synthetic or test-feeder saturation level,
check how heavily your own service transformers run at peak, the clearest difference
between the public models. Caveat: seven circuits and one SMART-DS feeder are not a sample
of US feeders.
