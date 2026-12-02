# Pre-registration: H1 and H2

Written before the full-population tests were run. Two small pilots were run first to
check that the code paths executed (H1 on 10 feeders, H2 on 120 siting draws); their
numbers are recorded at the bottom so nobody has to take the ordering on faith, and
nothing below was changed after seeing them except where marked.

## H1 (track 4.3): cross-load spillover of EV management

Claim under test. Managing residential EV charging (feeder-coordinated valley filling)
raises the feeder's remaining hosting capacity for the OTHER load types, heat pumps and a
firm point load, relative to the same feeder with the same EV penetration charging
unmanaged.

Unit and pairing. One observation per feeder in the shared 300-feeder population; each
feeder is its own control (same homes, same adoption ranks, same weather, same EVs, only
the charging schedule differs).

Primary outcome. Change in heat pump saturation penetration (percentage points of
gas-heated homes converted) at 20% EV penetration.
Secondary outcome. Change in firm point-load headroom (kW) at the reference node.

Test. Two-sided Wilcoxon signed-rank on the paired differences, alpha = 0.05. Median
difference reported with a 2,000-resample bootstrap 95% interval.

Power. Minimum detectable effect fixed in standardized units before the data:
d_z = (z_0.975 + z_0.80) / sqrt(n * 3/pi), which for n = 300 is 0.166. It is converted
to percentage points with the observed standard deviation of the paired differences and
reported next to every p-value, so a null reads as "no effect larger than X detectable".

Falsification. Track 4.7 re-runs the identical test at each feeder's own adversarial
worst-case load mix (4.5). Track 6.3 re-runs it with the flexibility implemented as a TOU
rate with a randomized start and 60% driver response instead of a central controller. A
spillover that survives 4.3 and fails 6.3 is reported as "exists only under central
control", not as support for H1.

Change after pilot (disclosed): the EV penetration for the test moved from 30% to 20%
because at 30% EV plus the background heat pump load most feeders were already over a
limit before any heat pump was added, which makes every paired difference zero and the
test uninformative rather than negative. The share of feeders already violated at the
co-occurrence scenario is reported as its own result (4.1).

## H2 (track 6.1): load versus generation in network-upgrade cost allocation

Claim under test. Under DFAX-threshold, MW-impact pro-rata cost allocation, a large load
and a generator of the same MW at the same bus are allocated different network upgrade
costs, because a new generator is balanced against the load fleet and a new load against
the generation fleet.

Primary estimate. Coefficient on a load indicator in
log(cost per MW) ~ load + log(MW) + area fixed effects, cluster-robust by bus, over
siting draws that trigger any upgrade. Reported ONLY with its 95% confidence interval;
tools/check_claims.py fails the build if the coefficient is ever quoted without it.
Secondary. Paired Wilcoxon on same-bus, same-MW pairs.

Scope, fixed in advance. IEEE 118-bus test system with assumed ratings and upgrade unit
costs. A significant coefficient here is evidence about the allocation mechanism, not
about any real system's costs. The empirical version is BLOCKED (no public large-load
interconnection cost data exists).

## Pilot numbers (recorded, not used for inference)

H1 pilot, 10 feeders, 30% EV: median heat pump spillover +0.98 points, p = 0.031;
point-load spillover +311 kW, p = 0.004.
H2 pilot, 120 draws: coefficient 0.41 log points, 95% CI 0.20 to 0.63.

## Addendum, 7 October 2026 (after results and the second literature review)

Nothing above has been edited. Two mechanism tests were added after the results existed.
They are labeled post-hoc wherever they are reported, and neither changes a
pre-registered estimate.

H2. The pre-registered estimate replicates exactly: track 6.1b, run under the
pre-registered counterparty convention, reproduces track 6.1's coefficient. The reason
this document gave for it did not survive. Re-estimated with the new MW balanced against
the load fleet, the generation fleet or the single slack bus, conventions under which a
load is the exact mirror image of a same-bus generator, the coefficient stays positive.
The asymmetry concentrates at buses without generation, where a new load adds to flows
the base dispatch already imports. FINDINGS.md claim 8 reports the direction as
pre-registered and the mechanism as corrected.

H1. The primary outcome was null at the median. The second literature review proposed a
mechanism (valley filling moves EV energy into the overnight hours when heat pump load
peaks), and a post-hoc diagnostic in track 4.3 tests it. FINDINGS.md claim 6 reports it.
It explains the null; it does not change the pre-registered result.

## Addendum 2, 14 October 2026 (written before track 4.8's code existed)

Nothing above has been edited. Claim 6 explains H1's null primary outcome after the fact:
the feeder-level coordinator never sees heat pump load, so it moves EV energy into the
overnight hours when heat pumps peak. Track 4.8 turns that explanation into a test, and the
test is fixed here, in its own commit, before the code for it was written.

Design. The same 300 feeders, 20% EV penetration, vehicles and adoption order as track 4.3.
Four schedules: unmanaged (U); the blind feeder-level valley fill of 4.3 (B); a
heat-pump-aware feeder-level valley fill (A), which fills the valleys of existing load plus
the heat pumps present at the penetration being tested; and the same heat-pump-aware fill
run per service transformer, each vehicle filling the valleys of its own transformer's load
(T). The primary outcome, test, alpha and minimum detectable effect are H1's.

Predictions.
- P1. Under A, a smaller share of feeders loses heat pump capacity relative to U than under
  B (10% under B), and the share of winter-day EV energy in the six highest heat pump hours
  falls below its unmanaged level (10.4%).
- P2. Under A, the median paired change in heat pump capacity relative to U is positive and
  the signed-rank test rejects at alpha 0.05.
- P3. T gains heat pump capacity on at least as many feeders as A.

How each outcome will be read. If P1 fails, claim 6's mechanism is not supported and claim
6 is corrected. If P1 holds and P2 fails, coordinator blindness explains the feeders that
lose capacity, the median null is explained by how little unmanaged charging overlaps the
hours that bind heat pumps, and claim 6 says that. If P1 and P2 both hold, a coordinator
that sees heat pump load reaches the pre-registered primary outcome, and claim 6 says so
without changing H1's pre-registered result.

Reported without a prediction: T's firm point-load headroom against B's, which prices
coordinating per transformer instead of at the feeder head.

## Outcome of addendum 2, 15 October 2026 (written after track 4.8 ran)

Nothing above has been edited. Track 4.8 ran on all 300 feeders with the code committed
after addendum 2, and each prediction was scored by the rule written there
(`results/ch4.json`, result h1_aware_coordination_predictions).

- P1 failed. Its first half held: under A, 8% of feeders lose heat pump capacity relative
  to U, against 10% under B. Its second half did not: under A, 27.4% of winter-day EV
  energy still falls in the six highest heat pump hours, above the unmanaged 10.4%.
- P2 failed. The median paired change under A is +0.0 points, though the signed-rank test
  rejects, as it did for B.
- P3 held. T gains heat pump capacity on 57% of feeders and loses it on none; A gains on
  36%.

Under the reading rule above, claim 6's mechanism is not supported and claim 6 is
corrected: FINDINGS.md now says the heat pump null is mostly about coordinating at the
feeder head instead of at the service transformer, with the coordinator's blindness to
heat pump load accounting for part of it. H1's pre-registered result is unchanged.

## Addendum 3, 1 December 2026 (written before track 5.6's code existed)

Nothing above has been edited. Chapter 5 prices managed charging and a randomized-start
TOU rate with every enrolled vehicle obeying. The author's phantomload repository
(https://github.com/ASM-21/phantomload) measures how much enrolled retail demand response
shows up in the hour of the utility's annual peak, from EIA-861. Track 5.6 uses that
measurement to discount chapter 5, and the test is fixed here, in its own commit, before
the code for it was written.

Design. The same 300 feeders, the same 10% EV and 10% heat pump scenario, vehicles,
adoption order and program costs as tracks 5.1 and 5.2. A responder share s is swept over
0.0 to 1.0 in steps of 0.1, plus three anchors from phantomload's residential sector
(EIA-861 actual over potential peak savings, 2013 to 2024): the mean of the annual ratios
(0.429), the lowest year (0.343, 2016) and the highest (0.510, 2022). A vehicle is a
responder or not for both design days. Non-responders charge on arrival. Responders follow
the program: for the randomized start, exactly as `tou_random` with `responder_share = s`;
for managed charging, responders valley-fill around the existing load plus the
non-responders' charging, so the coordinator is assumed to see the vehicles it does not
control. Program costs are paid per enrolled vehicle whether or not it responds. At
s = 1.0 both programs reproduce track 5.1 exactly, and a test pins that.

Assumption, stated wherever the result is. Residential realisation in phantomload is a
system-peak-hour ratio across all residential programs, mostly air-conditioner and water
heater control, not EV programs. Track 5.6 reads it as the share of enrolled vehicles that
follow the signal on the design day. That mapping is the claim's main limitation.

Primary outcome. The retained fraction of each program's mean firm headroom gain,
gain(s) / gain(1.0), at s = 0.429, with a 2,000-resample bootstrap 95% interval over
feeders.

Predictions.
- P1. Managed charging derates proportionally: its retained fraction at s = 0.429 lies
  within 0.10 of 0.429.
- P2. The randomized start derates less than proportionally, because partial response
  also thins the rebound it creates: the lower end of its 95% interval at s = 0.429 is
  above 0.429.
- P3. The 5.2 cost ordering (randomized start cheaper per kW-firm-year than managed
  charging) holds at all three anchors.

How each outcome will be read. A failed P1 or P2 is reported with its direction, and
FINDINGS.md claim 11 says which program the measured realisation discounts more. A failed
P3 means claim 11's ordering is conditional on full response and claim 11 says so.

Reported without a prediction: the lowest s at which managed charging releases more firm
headroom than the randomized start at full response, and the share of feeders whose gain
is positive at s = 1.0 and still positive at s = 0.429.

## Outcome of addendum 3, 1 December 2026 (written after track 5.6 ran)

Nothing above has been edited. Track 5.6 ran on all 300 feeders with the code committed
after addendum 3, and each prediction was scored by the rule written there
(`results/ch5.json`, result delivered_flexibility_predictions).

- P1 failed. Managed charging keeps 30.5% of its full-response gain at s = 0.429, 12.4
  points below proportional, so it derates faster than its response share.
- P2 failed. The randomized start keeps 43.4%, about proportional; its 95% interval runs
  from 17.3% to 69.9%, so its lower end is not above 0.429.
- P3 held. The randomized start is cheaper per kW-firm-year at all three anchors.

Under the reading rule above, FINDINGS.md claim 11 now says that the measured realisation
discounts managed charging more than the randomized start, and that its ordering holds.
