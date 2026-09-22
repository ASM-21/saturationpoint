# Contributing

The most useful thing a stranger can do is try to break a number. Each item below has a
starting file and a finish line. Every result carries its provenance in results/*.json,
and `python tools/check_claims.py` tells you whether the prose still matches.

1. Run the saturation metric on one real feeder model.
   Start: `src/saturationpoint/shared/feeders.py` (`FeederSpec`, `network`).
   Finish: a script that loads one public feeder (IEEE 34/123-bus, or an EPRI test
   circuit converted to a chain) and reports EV, heat pump and point-load saturation next
   to the synthetic population's distribution. Tells us whether the population is
   representative, which nothing in the repo can currently say.

2. Attack the H1 spillover.
   Start: `ch4_combined.track_4_3`, `ch6_policy.track_6_3`.
   Finish: a charging schedule a real aggregator could run (transformer-aware, or
   day-ahead with forecast error) that makes the spillover vanish or reverse.

3. Unblock chapter 3.1 with ERCOT large-load data.
   Start: `ch3_dc.track_3_1`.
   Finish: a reachable, openly licensed table of large-load interconnection requests with
   request and energization dates; the Kaplan-Meier machinery in `shared/queue.py` is
   ready for it.

4. Replace the assumed branch ratings in chapter 6.
   Start: `shared/costalloc.build_118`.
   Finish: H2 re-estimated with ratings and upgrade costs from a published planning case,
   and the coefficient's sensitivity to the rating rule reported.

5. Swap the COP model for measured field data.
   Start: `shared/loads.hp_cop`, `hp_capacity_ratio`.
   Finish: realized seasonal COP (track 2.2) recomputed with a field-measured
   temperature-COP curve and the change reported by zone.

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
