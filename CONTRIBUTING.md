# Contributing

The most useful thing a stranger can do is try to break a number. Each item below has a
starting file and a finish line. Every result carries its provenance in results/*.json,
and `python tools/check_claims.py` tells you whether the prose still matches.

1. Run the saturation metric on more of NREL's SMART-DS feeders.
   Start: `src/saturationpoint/xval/smartds.py` (`prepare`, `track_v3`) and
   `src/saturationpoint/xval/real_feeders.py` (`CircuitDef`, `track_v2`).
   Finish: track V.3 ran the one SMART-DS feeder reachable from the build environment, an
   Austin feeder vendored on GitHub, because the OEDI data lake (data.openei.org,
   submission 2981; CC-BY-4.0) was not reachable. It landed inside the synthetic
   population's interquartile range, the opposite of the seven utility-derived circuits.
   Take a random sample of 30 to 50 12.47 kV SMART-DS feeders from OEDI (SFO, GSO and
   AUS), run each through `prepare` and the V.2 protocol, and report where their
   5%-criterion levels fall against the synthetic interquartile range; that says which way
   claim 13's bracket leans. Add the CC-BY attribution to NOTICE. NREL's DISCO repository
   vendors two small SMART-DS feeders (29 and 188 loads, under
   `tests/data/smart-ds/substations`) for testing an adapter; they are too small to count
   toward the sample.

2. Attack the H1 spillover.
   Start: `ch4_combined.track_4_3`, `ch4_combined.track_4_8`, `ch6_policy.track_6_3`.
   Finish: a charging schedule a real aggregator could run that makes the point-load
   spillover vanish or reverse. Track 4.8's per-transformer valley fill assumes perfect
   knowledge of each transformer's load; the same fill on a day-ahead forecast with
   realistic error, or a per-transformer limit enforced by a simple charger cap, is the
   next test, and running H1 on the public circuits of track V.2 is the one after.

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
   temperature-COP curve and the change reported by zone. Track V.1 checks the current
   curve at two points against a Canadian test house (it is optimistic at -21.1°C), and
   LITERATURE.md rounds 3 and 4 list the field studies found; NEEP's dataset was not
   retrieved.

6. Stress the residential arrival assumption.
   Start: `shared/evsessions.EVParams`.
   Finish: an arrival-time distribution from an openly licensed home-charging dataset in
   place of the assumed normal(18:00, 2h), and 1.1/1.2 re-run. Track V.1 sets the
   resulting demand beside the EV Project's published Nashville and San Francisco
   profiles, but the arrival times themselves are still assumed.

7. Add a mid-line regulator.
   Start: `shared/powerflow.py`.
   Finish: a regulator element in the chain solver, the rejected long feeders re-admitted,
   and the headline distributions re-run on the less-biased population.

Setup: `pip install -e ".[dev]" && pytest -q && python tools/check_claims.py`.
Every change that moves a published number must update README/FINDINGS in the same
commit; the claims guard will not let it through otherwise.
