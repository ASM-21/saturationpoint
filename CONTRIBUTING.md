# Contributing

The most useful thing a stranger can do is try to break a number. Each item below has a
starting file and a finish line. Every result carries its provenance in results/*.json,
and `python tools/check_claims.py` tells you whether the prose still matches.

1. Run the saturation metric on NREL's SMART-DS feeders.
   Start: `src/saturationpoint/xval/real_feeders.py` (`CircuitDef`, `track_v2`) and
   `src/saturationpoint/validation.py`.
   Finish: SMART-DS (data.openei.org, submission 2981; CC-BY-4.0) is the strongest
   public benchmark and was not reachable from the build environment. Take every 12.47 kV
   SMART-DS feeder (SFO and GSO), compute the V.1 statistics on them, add a `CircuitDef`
   per feeder for a random sample of 30 to 50, run `python scripts/run_all.py realfeeders`,
   and report whether their EV saturation and binding-constraint shares fall inside the
   synthetic population's interquartile range. Track V.2 did this for seven EPRI and IEEE
   circuits and it changed a headline; a few dozen more feeders would say whether that
   change generalizes. Add the CC-BY attribution to NOTICE. To test a SMART-DS adapter
   before downloading the full set, NREL's DISCO repository vendors two small SMART-DS
   feeders (29 and 188 loads, under `tests/data/smart-ds/substations`); they are too small
   to count toward the sample.

2. Attack the H1 spillover.
   Start: `ch4_combined.track_4_3`, `ch6_policy.track_6_3`.
   Finish: a charging schedule a real aggregator could run (transformer-aware, or
   day-ahead with forecast error) that makes the point-load spillover vanish or reverse;
   or a heat-pump-aware coordinator that turns the null heat pump outcome positive, which
   would test the post-hoc mechanism in claim 6 directly.

3. Unblock chapter 3.1 with ERCOT large-load data.
   Start: `ch3_dc.track_3_1`.
   Finish: ERCOT's monthly Large Load Interconnection Status Update to its Technical
   Advisory Committee classifies large-load projects by study stage; a table built from a
   run of those reports, with request and energization dates, is what the Kaplan-Meier
   machinery in `shared/queue.py` needs.

4. Replace the assumed branch ratings in chapter 6, and test claim 8's prediction.
   Start: `shared/costalloc.build_118`, `ch6_policy.track_6_1b`.
   Finish: H2 re-estimated with ratings and upgrade costs from a published planning case.
   Claim 8 predicts the load-versus-generator asymmetry is positive where a bus imports in
   the base case and can reverse at an export-constrained generation hub; a case with
   such hubs can falsify that.

5. Swap the COP model for measured field data.
   Start: `shared/loads.hp_cop`, `hp_capacity_ratio`.
   Finish: realized seasonal COP (track 2.2) recomputed with a field-measured
   temperature-COP curve (NEEP, NRCan and Minnesota CEE cold-climate field studies were
   not searched in the literature review) and the change reported by zone.

6. Stress the residential arrival assumption.
   Start: `shared/evsessions.EVParams`.
   Finish: an arrival-time distribution from an openly licensed home-charging dataset in
   place of the assumed normal(18:00, 2h), and 1.1/1.2 re-run.

7. Add a mid-line regulator.
   Start: `shared/powerflow.py`.
   Finish: a regulator element in the chain solver, the rejected long feeders re-admitted,
   and the headline distributions re-run on the less-biased population.

Setup: `pip install -e ".[dev]" && pytest -q && python tools/check_claims.py`.
Every change that moves a published number must update README/FINDINGS in the same
commit; the claims guard will not let it through otherwise.
