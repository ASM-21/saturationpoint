# Academic positioning

This note places SaturationPoint against the closest published work. Every source named
here is listed, with what it changed in this repository, in
[LITERATURE.md](../LITERATURE.md); nothing is cited that is not there. Claim numbers
refer to [FINDINGS.md](../FINDINGS.md). A literature search is not proof of absence, and
nothing below says any result is the earliest of its kind.

## Closest literature

**Two distributed loads on one network.** Edmunds et al. (2021) and Damianakis et al.
(2023), both in Applied Energy, run EV charging and heat pumps together on real UK
low-voltage networks and show optimized charging raising combined hosting capacity.
Claim 5 replicates that two-load baseline on a US synthetic population.

**Distribution upgrade needs from electrification.** Muratori (2018), Nature Energy
(doi:10.1038/s41560-017-0074-z); Jenn & Highleyman (2022), iScience
(doi:10.1016/j.isci.2021.103686); Elmallah, Brockway & Callaway (2022)
(doi:10.1088/2634-4505/ac949c); and Li & Jenn (2024), PNAS (doi:10.1073/pnas.2317599121)
estimate upgrade needs on real or utility-derived circuits. Claim 1 is the same question
asked as an adoption level at first violation on a population of feeders.

**TOU synchronization.** Powell et al. (2022), Nature Energy
(doi:10.1038/s41560-022-01105-7), and Jones et al. (2022), Energy Reports
(doi:10.1016/j.egyr.2022.06.048), show timer-based off-peak charging creating new peaks;
Schey, Scoffield & Smart (2012) show the spike at a midnight boundary in US home-charging
data, and Hilshey et al. (2013), IEEE Transactions on Smart Grid, show the transformer
aging that follows. Claim 2 replicates Jones et al. on a feeder population. Kauschke et
al. (2025), Sustainable Energy, Grids and Networks (doi:10.1016/j.segan.2025.101682),
publish the staggered-boundary design that claim 7 measures.

**Coordination at the asset.** arXiv 2508.15092 finds balancing grouped by grid asset
beats feeder-level control; Poore, Alden & Ionel (2024) describe transformer-level EV and
water heater coordination without quantifying it.

**Heat pumps.** Wilson et al. (2024), Joule (doi:10.1016/j.joule.2024.01.022), on savings
by displaced fuel, and Waite & Modi (2020), Joule (doi:10.1016/j.joule.2019.11.011), on
cold-weather peaks, frame claim 4.

**Large loads and cost allocation.** arXiv 2510.11476 and arXiv 2604.05376 on flexible
large-load connection, arXiv 2609.03030 on ride-through, and Berkeley Lab's 2026 review
of transmission cost allocation practices frame claims 8 and 10.

**Feeder benchmarks.** Palmintier et al. (2021), Electric Power Systems Research
(doi:10.1016/j.epsr.2020.106665), and Krishnan et al. (2020), IEEE Transactions on Smart
Grid (doi:10.1109/TSG.2020.2981077), supply the SMART-DS validation ranges that claim 13
compares against.

## What this repository adds

- One saturation metric applied consistently to EV charging, heat pumps and a firm point
  load on the same feeders at the same time, so that flexibility can be priced in a
  single currency (claims 1, 5 and 11).
- A pre-registered test of cross-load spillover (H1, claim 6), reported with a null
  primary outcome, a post-hoc explanation that a second pre-registered test did not
  support, and the per-transformer result that test did find. The search found no
  published quantification of this spillover.
- A same-bus comparison of distribution-factor cost allocation for a load and a generator
  (H2, claim 8), with the pre-registered mechanism reported as wrong and a corrected,
  falsifiable scope condition. The search found no study making this comparison.
- A US population-scale measurement of two published or regulated designs, staggered
  boundaries (claim 7) and default randomized delays (claim 2, track 1.9).
- An explicit bracket of synthetic levels against seven public utility-derived circuits
  and one SMART-DS feeder (claim 13), and a claims guard that regenerates every quoted
  figure from committed results.

## Honest limits

- The feeders are synthetic and lighter than typical utility-validated feeders; levels
  are properties of that population, and the public models bracket them rather than
  confirm them.
- Saturation is steady-state only: no protection, flicker, unbalance or dynamic behaviour,
  and hourly resolution apart from the 1-minute check in claim 3.
- Charging distributions come from workplace and campus data, with home arrival times
  assumed.
- H2 runs on a test system with assumed ratings and unit costs, and its empirical version
  is blocked on data that is not public.
- Program costs in claim 11 are assumptions, labeled illustrative.
- The work is single-author and has not been peer reviewed.

## Candidate venues

1. **Applied Energy.** Edmunds et al. and Damianakis et al. published the two-load
   hosting work there; claims 1, 5 and 6 extend that line to a US feeder population.
2. **IEEE Transactions on Smart Grid.** Home of Hilshey et al. and Krishnan et al.; fits
   the service-transformer coordination result (claim 6, track 4.8) with claims 2 and 3.
3. **Sustainable Energy, Grids and Networks.** Kauschke et al. published the staggered
   design there; fits a short paper on claim 7 with the randomized-delay track.
4. **Electric Power Systems Research.** Palmintier et al. published SMART-DS validation
   there; fits the synthetic-versus-public-circuit bracket of claim 13 as a methods paper.
5. **The Electricity Journal.** A policy-facing outlet for claim 8's load-versus-generator
   allocation mechanism and claim 9's attrition reading of large-load pipelines.
