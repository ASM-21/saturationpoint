# Literature: what was searched, what was found, what it changed

Prior work was searched after results existed, on purpose: the point is to find out which
results are already known, not to borrow a framing. There have been four rounds. Round 1
(September 2026) was narrow; round 2 (October 2026) went claim by claim and also looked
for benchmarks the synthetic feeder population could be checked against; round 3 (October
2026) ran the searches round 2 listed as not yet done; round 4 (October 2026) ran the rest
and looked for the thermal limits, field data and feeder models behind the v1.2.0 tracks.
Each entry says what the source shows and what it changed in this repo. A search that
finds nothing is not proof that nothing exists, and the entries at the end say which
searches came back empty and which were never run.

## Known at scoping time

- EV + heat pump hosting capacity on real LV networks: Edmunds et al. (2021), Applied
  Energy; Damianakis et al. (2023), Applied Energy. Both run the two distributed load
  types together and show optimized charging raising combined hosting capacity. Chapter
  4's two-load baseline (4.1) is a replication on a US synthetic population, not new.
- Large-load flexibility and interconnection: arXiv 2510.11476 (flexible connection,
  modest curtailment unlocking substantial capacity), arXiv 2604.05376 (capacity expansion
  with AI training/inference shifting), arXiv 2609.03030 (ride-through co-planning on an
  IEEE 118-bus system, finding VRT capability binds interconnection feasibility). Chapter
  3.4 is the steady-state distribution-feeder version and is explicitly scoped away from
  the ride-through question it cannot see.
- Heat pump replacement timing: Synapse Energy Economics, "Switch on the Savings"
  (failed-equipment vs still-operational replacement), and Gillingham & Palmer (2014) on
  payback thresholds. Track 2.6 replicates that comparison.

## Round 1 (September 2026)

1. TOU timers and the rebound ("shadow") peak. Found Powell, Cezar, Min, Azevedo &
   Rajagopal (2022), Nature Energy 7:932-945, doi:10.1038/s41560-022-01105-7 (timer-based
   off-peak charging creates new peaks at high adoption), and Bailey, Brown, Myers, Shaffer
   & Wolak (2024/2025 working paper), a field experiment with a Canadian utility finding
   TOU induces larger simultaneous "shadow peaks" that exceed local capacity while central
   managed charging resolves the coordination problem. Changed: tracks 1.1, 1.2 and 6.2
   framed as corroboration on a heterogeneous feeder population, not as a finding.
2. Load versus generation in network-upgrade cost allocation. Found industry explainers on
   distribution-factor cost allocation (Pearl Street Technologies), RMI's 2025 series on
   large loads driving network upgrades (Virginia examples where a 111 MW load triggered a
   $28M upgrade and a 77 MW load a $140M one), and state commissions adopting a "but for"
   cost-causation standard. Changed: those examples imply roughly $0.25M to $1.8M per MW,
   far above chapter 6's assumed unit costs, so chapter 6 claims nothing about cost levels
   and reports H2 as a mechanism result on a test system.
3. Cross-load spillover (H1) was not searched in round 1.

## Round 2 (October 2026), claim by claim

**EV saturation and transformer limits (claim 1).**
Muratori (2018), Nature Energy 3:193-201, doi:10.1038/s41560-017-0074-z: uncoordinated
home charging barely moves aggregate demand but reshapes residential load and local
clustering drives distribution upgrades. Jenn & Highleyman (2022), iScience 25:103686,
doi:10.1016/j.isci.2021.103686: on real PG&E circuit data, 443 circuits (nearly 20%) need
upgrades in a 6-million-EV California scenario. Elmallah, Brockway & Callaway (2022),
Environmental Research: Infrastructure and Sustainability 2:045005,
doi:10.1088/2634-4505/ac949c: EV plus residential electrification needs upgrades faster than
PG&E's historical and planned rate. Li & Jenn (2024), PNAS 121(18),
doi:10.1073/pnas.2317599121: upgrades needed on 50% of feeders by 2035 and 67% by 2045.
arXiv 2411.09990 (Arizona, 120 service transformers): small transformers serving 7-9
customers fail to host 4-5 EVs while those serving 5-8 mostly succeed, so service
transformers bind and customers per transformer matters. IEEE C57.91-2025 (the loading
guide): above-nameplate loading is governed by winding hottest-spot temperature and loss
of life, not by a fixed percentage of nameplate.
Changed: (a) the 120%-of-nameplate case is now described as a sensitivity bound, not a
planning-equivalent limit, because no utility planning rule of that form was found and
the standard sets limits thermally; (b) the representativeness check that the review
recommended was built (track V.2), and it rescoped the first-violation headline: see
FINDINGS.md claim 13.

**TOU timers (claim 2) and randomized delays (track 1.9).**
Jones, Vining, Lave, Haines, Neuman, Bennett & Scoffield (2022), Energy Reports
8:8225-8235, doi:10.1016/j.egyr.2022.06.048 (Sandia, NREL and INL, 10 distribution feeders,
2030 adoption): peaks up to 20% higher when most charging starts at the end of on-peak,
and 5% below the no-TOU case when start times are randomized within the off-peak window.
arXiv 2112.04559 (the OptimizEV pilot): a simulated midnight off-peak start "can have
perverse consequences" for aggregate demand. arXiv 2508.15092: on real feeders, TOU moves
the peak outside the window at high enrolment, while grouping by grid asset reduces the
peak in every scenario. The UK Electric Vehicles (Smart Charge Points) Regulations 2021
(SI 2021/1467), regulation 11: charge points apply a random delay of up to 600 seconds by
default and must be capable of up to 1,800 seconds.
Changed: claim 2 is a replication of Jones et al. (2022) on a feeder population, and says
so. The regulation prompted a new track, 1.9, which runs the delay at 1-minute resolution:
a 600-second delay removes most of the switch-on step it was designed for but leaves the
multi-hour charging plateau almost untouched, so the plateau needs a spread comparable to
a charging session. That is stated as this repo's quantification of a known mechanism.

**Staggered off-peak boundaries (claim 7).**
Kauschke et al. (2025), Sustainable Energy, Grids and Networks 42:101682,
doi:10.1016/j.segan.2025.101682 (SA Power Networks): staggered TOU segments cut the
peak-to-valley difference and meet 100% EV demand without overloading the network's
transformers. No US utility pilot of staggered boundaries with identical prices was found.
Changed: claim 7 is no longer described as a remedy this repo proposes; it is a US
population-scale measurement of a published tariff design, re-tested on real feeder
models in V.2.

**H1 cross-load spillover (claim 6).**
No study was found that tests whether managed EV charging raises heat pump hosting
capacity. arXiv 2508.15092 cites a Great Britain study where smart charging cut
reinforcement needs from 28% to 9% of feeders at 100% EV adoption, and finds asset-grouped
balancing beats feeder-level control, which corroborates claim 2's transformer-blindness
finding for feeder-level valley filling. arXiv 2604.20185 (risk-aware hosting capacity for
flexible loads, IEEE 123-bus) is the nearest distribution-level flexible-load study and
does not test spillover.
Changed: the review proposed a mechanism for the null primary outcome (valley filling
moves EV energy into the cold overnight hours when heat pump load peaks). That proposal is
now tested by a post-hoc diagnostic in 4.3, reported as post-hoc, not pre-registered.
Claim 6 says "no published quantification found", not "first".

**Heat pumps (claim 4).**
Wilson, Munankarmi, Less, Reyna & Rothgeb (2024), "Heat pumps for all?", Joule
8(4):1000-1035, doi:10.1016/j.joule.2024.01.022 (ResStock, 550,000 representative
dwellings): bill savings vary widely by existing fuel, climate and equipment, with savings
for most households displacing propane, fuel oil or electric resistance. Waite & Modi
(2020), Joule 4:376-394, doi:10.1016/j.joule.2019.11.011: all-electric heating raises
aggregate peak load about 70% nationally because cold-weather peaks drive capacity.
Ssembatya et al. (2024), Earth's Future, doi:10.1029/2024EF004443: heating electrification
shifts peaking toward winter. "Differential effects of climate change on average and peak
demand for heating and cooling across the contiguous USA" (2023), Communications Earth &
Environment, doi:10.1038/s43247-023-01048-1: trends in peak heating demand are smaller and
less robust than trends in average heating demand. IRS guidance on P.L. 119-21: the 25C
credit ends for property placed in service after 31 December 2025.
Changed: the "never pays back in zones 4-7" result is scoped to natural gas at the stated
prices, and a new track, 2.9, computes payback against propane, fuel oil and resistance
heat on the same homes and hours; against those fuels it pays back in every zone. The
design-temperature finding is now cited as consistent with the peak-versus-average
divergence above rather than presented on its own.

**Point loads on 12.47 kV feeders (claims 1 and 10).**
Short, Electric Power Distribution Handbook: utilities often design the main feeder for
400 A with a 600 A emergency rating, about 8.6 and 13.0 MVA at 12.47 kV. Burlington
Electric Department's 2020 IRP keeps 600 A trunks below 9 MVA in normal operation.
Changed: the robustness sweep gained two variants that cap every primary branch at 400 A
and 600 A, and V.1 reports that the population's first trunk section (530-900 A conductor
ratings) sits above the 400-600 A planning range. No distribution-level flexible-connection
study reporting curtailment hours was found, so claim 10's 14-of-24 hours stays a repo
quantification.

**Queue attrition (claim 9).**
Rand et al., Queued Up: 2025 Edition, LBNL: of capacity requesting interconnection
2000-2019, 13% reached commercial operation by end-2024, 77% withdrew and 10% remained
active. Queued Up: 2026 Edition: 13% of 2000-2020 capacity reached operation by end-2025.
ERCOT's April 2026 legislative update reports about 410 GW of large loads seeking
interconnection, and ERCOT's monthly large-load status reports to TAC are the nearest
public load-queue dataset.
Changed: track 3.6 now recomputes LBNL's own 2000-2019 headline from the same file as an
ingest check (it agrees to within a point on every share), and claim 9 describes the 6.3%
five-year figure as a stricter, time-bounded counterpart of LBNL's cumulative 13%. The
"0 of 36,441 rows are load requests" result is described as expected by design: Queued Up
covers power plants seeking interconnection, so it documents why 3.1 is blocked and is not
a finding.

**H2 cost allocation (claim 8).**
LBNL (January 2026), "Transmission Cost Allocation Practices": PJM splits generator
network-upgrade costs by relative MW impact using DFAX; other RTOs differ. arXiv
2403.14803: no US system re-allocates later network upgrades to generators after
interconnection. RMI, "Large Loads and Network Upgrades": load-driven network upgrades are
often socialized. Concentric Energy Advisors (March 2026) on cost shifts under direct
assignment for large loads. RFF Working Paper 25-21 on generator connection costs as a
barrier. FERC docket RM26-4-000: the Department of Energy's section 403 directive and
advance notice of proposed rulemaking (23 October 2025) and FERC's order of 16 April 2026.
On 18 June 2026 FERC followed with six show-cause orders under section 206 of the Federal
Power Act, one to each RTO and ISO in its own docket, requiring each to justify or revise
its large-load interconnection rules.
No study was found that compares the DFAX-allocated cost per MW of a load and a generator
at the same bus.
Changed: the review predicted the result would be sensitive to the balancing convention,
because a request's DFAX is only defined relative to a sink. Track 6.1b tested that. The
direction survives all four conventions and every rating rule tried, but the
pre-registered mechanism (the counterparty difference) does not: the asymmetry
concentrates at buses without generation. Claim 8 now reports the direction as robust and
the mechanism as corrected.

**Flexibility valuation (claim 11).**
"Domestic demand-side response with heat pumps: controls and tariffs", Building Research &
Information (2018), doi:10.1080/09613218.2018.1442775: in a 76-home UK trial an optimizing
controller cut the evening peak while the morning peak stayed as high as in the control
group. arXiv 1806.07670 (300+ heat-pump buildings): post-event rebound is real but can be
damped by control. NEEA's heat pump water heater demand-response report documents a strong
rebound after a morning shed event. Changed: the negative pre-heat result is cited as
consistent with field-observed rebound. No published cost per kW-year for residential
managed-charging programs was found, so the cost ranking in claim 11 is labeled
illustrative.

## Benchmarks for the synthetic population (track V.1 and V.2)

Palmintier et al. (2021), Electric Power Systems Research 190:106665,
doi:10.1016/j.epsr.2020.106665, and Krishnan et al. (2020), IEEE Transactions on Smart Grid
11(5):4477-4489, doi:10.1109/TSG.2020.2981077 (SMART-DS validation against utility feeders):
typical ranges of customers per feeder, three-phase length and feeder load. Postigo Marcos
et al. (2017), Energies 10(11):1896, doi:10.3390/en10111896, and Schneider et al. (2008),
PNNL-18035 (the PNNL taxonomy feeders): per-feeder statistics for the PNNL and EPRI test
circuits. The EPRI J1, K1, M1, Ckt5, Ckt7 and Ckt24 circuits and the IEEE 8500-node feeder,
as distributed with OpenDSS in dss-extensions/electricdss-tst (BSD-3-Clause), are the real
topologies V.2 runs on. SMART-DS itself (CC-BY-4.0, about 2,700 feeders) is the stronger
benchmark; NREL's copy is not reachable from the build environment, one feeder vendored by
a public repository is (round 4, track V.3), and CONTRIBUTING.md item 1 gives the
protocol for the rest.
Changed: V.1, V.2 and, since v1.2.0, V.3 exist. Some benchmark values are derived
(published totals divided by published counts) and are flagged as derived wherever they
are used.

## Data terms checked in round 2

ACN-Data (Lee, Li & Low, ACM e-Energy 2019, doi:10.1145/3307772.3328313): registration
states the data is for educational and research purposes; the static mirror carries no
licence file and defers to those terms. LBNL Queued Up: no licence text was found on the
pages retrieved. Changed: data/derived/README.md now states, file by file, that the data is
not covered by the code's Apache-2.0 licence, and NOTICE marks the ACN quantiles research
use only. Written confirmation from the ACN-Data maintainers has not been sought yet.

## Round 3 (October 2026): the searches round 2 left undone

**UK EV field trials (claim 2, H1 and the EV model).**
Electric Nation (Western Power Distribution with EA Technology, DriveElectric and others;
about 700 drivers recruited from late 2016, completed 2019, more than a million charging
records; half the participants also trialled the CrowdCharge app): the most popular
plug-in time is 17:00 to 19:00 on weekdays; vehicles stay plugged in for over 12 hours on
average but draw power for only 1.5 hours; the average owner charges about three times a
week; most participants found managed charging acceptable. Low Carbon London (UK Power
Networks), as summarized for Ofgem by G. Strbac (2015): the diversified peak demand per
vehicle was less than 30% of a single vehicle's, and uncontrolled charging produced peaks
broadly coincident with the existing system peak.
Changed: track V.1 now measures the repo's home-charging model the way these trials report
(result ev_model_vs_field_trials). Its after-diversity peak and plugged duration agree
with the trials; its sessions are longer and more frequent than the UK drivers', and
FINDINGS.md says so in the scope conditions. The trials' 12-hour plug-in window against
1.5 hours of charging is the flexibility claims 6, 7 and 11 draw on.

**Cold-climate heat pumps in the field (claim 4 and track 2.2).**
Center for Energy and Environment (Minnesota), ACEEE Summer Study 2018, reporting the
field study of Schoenbauer, Kessler & Kushler (2017), eight homes (the abstract says
seven) monitored for at least 16 months: all-electric cold-climate systems stayed above a
COP of 1 down to about -7°F with resistance booster heat running; annual average COP was
1.9 for all-electric systems, with 1.8 to 2.3 across systems; ductless capacity at -20°F
to -25°F fell to about a fifth of the rating at 5°F; savings came mainly from replacing
propane and electric resistance heat, and paybacks were 5 to 6 years when replacing failed
equipment against over 10 for retrofits. Deetjen, Walsh & Vaishnav (2021), Environmental
Research Letters 16:084024, doi:10.1088/1748-9326/ac10dc (22,000 simulated houses in 55
cities): about a third of single-family homes would benefit financially from a heat pump,
starting with homes heated by resistance, oil or propane.
Changed: the heat pump model already has capacity falloff and resistance backup at COP 1,
which is what the field data show, so no model change. Its realized seasonal COP in zones
6 and 7 (2.5 and 2.2, track 2.2) is at or above the 1.8 to 2.3 measured in Minnesota on
cold-climate units of that era, so cold-zone heat pump loads are if anything understated
and cold-zone paybacks against delivered fuels are if anything optimistic; the direction
of claim 4 is unaffected. Both sources support scoping the payback result to natural gas.

**Managed-charging program costs (claim 11) and system-level TOU.**
The Brattle Group (2021), "Designing Effective EV Managed Charging Programs", modeled for
Salt River Project: a $50 per vehicle-year participation incentive as a level that would
still lower system costs, an assumed avoided peak cost of $82 per kW-year, system cost
savings of $49 to $70 per vehicle-year, and the finding that the utility's existing TOU
rates already capture most of what active managed charging adds at the system level.
Changed: claim 11 now sets its assumed managed-charging cost ($60 per EV-year) against
Brattle's $50 incentive. Claim 2 is unchanged: Brattle's TOU result is about system peak
cost, while claim 2 is about service transformers on a feeder, where a single boundary
synchronizes the fleet. No published cost was found for a randomized-start rate.

**Federal heat pump rebates (track 2.5).**
Department of Energy, Program Notice 26-2, effective 29 May 2026: the program created as
Home Electrification and Appliance Rebates is renamed High-Efficiency Electric Home
Rebates to match the statute, and fuel-switching rebates end; rebates now cover upgrades
from existing electric equipment to more efficient electric equipment, plus new
construction. Launched state programs have three months to comply, and previously approved
reservations can still be paid.
Changed: track 2.5 had modeled an income-qualified rebate for a gas-heated home as current
policy, sourced to secondary reports. It is now labeled as the design that applied until
May 2026, a regime for a gas-heated home from June 2026 with no federal incentive is
added, and claim 4 says no federal incentive closes the gas gap. The rebate still applies
to replacing resistance heat, which track 2.9 finds pays back fastest without it.

## Round 4 (October 2026): thermal limits, US field data and the last open searches

**Transformer thermal limits (claim 1 and track R.2).**
IEEE C57.91 as its own working group compares it with IEC 60076-7 (IEEE Transformers
Committee, "Loading Guide Comparison IEEE-IEC"): normal life expectancy corresponds to a
continuous 110°C hottest spot, or a variable daily profile whose hottest spot stays at or
below 120°C (clause 9.3.1); for distribution transformers, short periods above 110°C are
allowed when the unit runs well below it for longer (8.3.1), many users accept about 4%
loss of life per day in emergencies (8.3.4), a hottest spot above 140°C may cause gassing
(8.2.1), and top-oil temperature alone should not be used as a loading guide (8.3.2). The
aging acceleration factor is exp(15000/383 - 15000/(theta_H + 273)), with a 110°C
reference. IEC 60076-7's recommended thermal characteristics for distribution
transformers, as tabulated by Electricity North West (ENWL002 thermal monitoring report,
Table 2-1): oil exponent 0.8, winding exponent 1.6, oil time constant 180 minutes, winding
time constant 4 minutes; the same report found the IEC values overestimate measured
hot-spot temperature. arXiv 1805.00630 ("A Data-Driven Residential Transformer Overloading
Risk Assessment Method") applies the same Clause 7 equations to residential service
transformers, with n = m = 0.8 and a 24-hour cycle repeated to steady state. A heat-run
test of a 200 kVA naturally cooled distribution unit (Manchester Metropolitan University,
e-space 626748) measured an oil exponent of 0.82, a loss ratio of 9.7 and an oil time
constant of about 4.9 hours. arXiv 1801.01048 summarizes the long-time emergency range as
a hottest spot of 120°C to 140°C with top oil at or below 110°C. Hilshey, Hines, Rezaei &
Dowds (2013), IEEE Transactions on Smart Grid, on 25 kVA units in Vermont and Arizona:
ambient temperature dominates EV-driven transformer aging, and holding Level 2 charging
until after midnight raised aging (from 2.34 to 2.91 times normal in Vermont and from 9.79
to 10.81 in Arizona) rather than lowering it.
Changed: track R.2 implements the Clause 7 model with these exponents and time constant,
sweeps the time constant (2 to 4 hours) and the loss ratio (2 to 9), and re-runs the EV
and heat pump headlines under a normal-life criterion (a day's aging at most a normal
day's, hottest spot at most 120°C) and the 140°C gassing limit. Claim 1 now gives the
thermal level beside nameplate, and the 120% case stays only as the robustness sweep's
bound. The measured 4.9-hour time constant lies beyond the sweep and would raise the
thermal levels further, and ENWL's finding that the IEC values overestimate hot spots
points the same way, so R.2's levels are if anything conservative. Claim 2 now cites
Hilshey et al.'s after-midnight result as the timer effect seen in transformer aging.

**US home-charging timing (claim 2 and the EV model).**
Schey, Scoffield & Smart (2012), "A First Look at the Impact of Electric Vehicle Charging
on the Electric Grid in The EV Project", EVS26, on Idaho National Laboratory data from
2,704 residential Level 2 chargers of Nissan LEAF owners in the fourth quarter of 2011:
without a time-of-use rate (Nashville) weekday home demand rises from about 16:00 and
peaks in the 20:00 hour at a median 0.65 kW per charger; under PG&E's rate with off-peak
from midnight (San Francisco) demand spikes at 00:00 and peaks at 01:00 at 1.05 kW per
charger; vehicles stayed connected 11.5 hours per charging event and drew power for 2.2.
INL's later report on San Diego's experimental EV rates found that drivers plugged in on
arriving home but typically delayed the start of charging until the super off-peak period
began at midnight, which took 78% to 85% of their charging.
Changed: track V.1 now sets the home-charging model beside these data (result
ev_model_vs_us_field_data). Its unmanaged fleet peaks in the 19:00 hour of the winter
design day at 20.5% of charger power, against the 20:00 hour and 19.7% (0.65 kW of the
LEAF's 3.3 kW) in Nashville. The same comparison exposed a bug: a fleet on a midnight
timer peaked with unmanaged charging, because a 00:00 boundary was read as "any time after
midnight" (FALSIFICATION.md section 4, error 19). Claim 2 now cites the field spike at a
midnight boundary as US evidence of the synchronization it describes. The arrival times
stay assumed, so CONTRIBUTING.md item 6 is still open.

**Cold-climate heat pumps (claim 4 and track 2.2).**
Sager, Armstrong & Szadkowski (2013), Natural Resources Canada, a cold-climate air-source
heat pump in a side-by-side test house at the Canadian Centre for Housing Technology: COP
from an average of 1.5 at -21.1°C to 3.0 at +4.9°C, with comfort maintained below -21°C.
Gibb, Rosenow, Lowes & Hewitt (2023), "Coming in from the cold: Heat pump efficiency at
low temperatures", Joule 7(9):1939-1942, doi:10.1016/j.joule.2023.08.005, reviewing seven
field studies of about 550 heat pumps: air-source COP averaged about 2.7 between 41°F and
14°F, standard units held about 2 on the coldest recorded days, and cold-climate units 1.5
to 2 approaching -22°F.
Changed: track V.1 now checks the model's COP curve at the two NRCan temperatures (result
hp_model_vs_field_cop): 3.01 against 3.0 at +4.9°C and 1.77 against 1.5 at -21.1°C. The
model is optimistic only in the deepest cold, the same direction as round 3's Minnesota
comparison, so claim 4 still says cold-zone heat pump loads are if anything understated.

**Coordination at the service transformer (claim 6 and track 4.8).**
Poore, Alden & Ionel (2024), "Coordinated Controls of Residential EV Chargers Considering
High Power Appliances", IEEE ITEC 2024: on a modified IEEE 123-bus circuit, three EVs and
three heat pump water heaters can overload a 15 kVA service transformer around 18:00, and
the paper proposes reducing EV charging while a water heater's resistance element runs;
its transformer-level benefit is described, not quantified. arXiv 2508.15092 (round 2)
found that balancing grouped by grid asset beats feeder-level control.
Changed: track 4.8 was designed before these were read again: it measures what
coordinating EV charging per service transformer does for space-heating heat pump
capacity, which neither paper quantifies, and its result is the asset-level finding of
arXiv 2508.15092 seen through a second load. Claim 6 cites it that way.

**Demand-response program costs (claim 11).**
The Brattle Group (2019), "The National Potential for Load Flexibility" (Hledik, Faruqui,
Lee & Higham): one explicit program cost, for smart thermostats, of $27 per
participant-year for program and equipment plus a $25 incentive, and none for managed
charging or time-of-use rates. Berkeley Lab, "2025 California Demand Response Potential
Study" (Alstone et al., 2017, LBNL-2001113): shed resources are screened against a $200
per kW-year price referent, with per-technology costs in tables that were not reachable.
Berkeley Lab (2021), the program administrator cost of saving peak demand: $153 per kW of
first-year peak savings for efficiency programs in 2014-2018, not for demand response.
Changed: nothing. None gives a cost per kW-year for managed charging or a randomized-start
rate, so claim 11 stays illustrative.

**SMART-DS (claim 13 and track V.3).**
Palmintier, Mateo Domingo, Postigo Marcos, Gomez San Roman, de Cuadra, Gensollen, Elgindy
& Duenas (2020), "SMART-DS Synthetic Electrical Network Data OpenDSS Models for SFO, GSO,
and AUS", Open Energy Data Initiative submission 2981, NREL, Creative Commons Attribution
4.0: synthetic feeders that NREL describes as realistic but not real. NREL's data lake is
not reachable from the build environment. One Austin feeder (P1U,
p1uhs19_1247--p1udt17263) and an August 2018 slice of its load shapes are vendored, with a
sha256 manifest and a note that the model files are byte-identical to NREL's copy, by the
public repository namana-labs/hugging-base.
Changed: track V.3 runs the V.2 protocol on that feeder at a pinned commit, with every
file's hash checked. It met, on one feeder, the falsification test FINDINGS.md set for
claim 13, and claim 13 now says the public models bracket the synthetic levels. The
byte-identity note is the mirror's and is not verified here.

## Searches that found nothing (absence is not proof)

- A published US population-level median EV adoption at first violation across feeders.
- A utility planning rule giving a fixed percentage of nameplate for residential service
  transformers.
- A US utility pilot of staggered TOU boundaries at identical prices.
- Any study testing whether managed EV charging raises heat pump hosting capacity.
- Distribution-level flexible-connection studies reporting curtailment hours.
- Any comparison of DFAX-allocated cost per MW for a load and a same-bus generator.
- A published program cost per kW-year of peak reduction for residential managed charging
  (Brattle gives a per-vehicle incentive and an avoided cost per kW-year; Brattle 2019 and
  Berkeley Lab 2017 and 2021 were searched in round 4), or any cost for a randomized-start
  rate.
- NEEP's cold-climate heat pump field dataset: the searches found program summaries, not
  data.
- A primary US statistic for customers per residential service transformer or installed
  transformer kVA per customer.

## Not yet searched

Each of these could still change a claim: more NREL SMART-DS feeders, which need the OEDI
data lake (claim 13, CONTRIBUTING.md item 1); measured service-transformer loading from
utility smart-meter studies, which would say how close real units run to nameplate at peak
(claim 1 and track R.2); and field results from managed-charging pilots that coordinate at
the service transformer (claim 6 and track 4.8).

## Numbers from the literature used as inputs

Every magnitude that drives a result is listed in the dataclass that owns it (HomeParams,
EVParams, Econ, ProgramCost, ThermalParams, costalloc.build_118, real_feeders.CIRCUITS)
and is recorded in the `inputs` field of each result. Until v1.2.0 none came from the
searched papers. Track R.2's thermal exponents (0.8) and oil time constant (3 hours) now
do: they are IEC 60076-7's recommended values for distribution transformers (round 4),
recorded with their source in the inputs of each R.2 result and swept. The benchmark
ranges and field measurements V.1 compares against are inputs to a comparison, not to a
model.