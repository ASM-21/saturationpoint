# Literature: what was searched, what was found, what it changed

The search for prior work was run after results existed, on purpose: the point is to find
out which results are already known, not to borrow a framing. Positioning that was already
known at scoping time is listed first; what the post-results search changed follows.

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

## Searched after results

1. TOU timers and the rebound ("shadow") peak.
   Found: Powell, Cezar, Min, Azevedo & Rajagopal (2022), Nature Energy 7:932-945, which
   shows timer-based off-peak charging creating new peaks at high adoption; and Bailey,
   Brown, Myers, Shaffer & Wolak (2024/2025 working paper), a field experiment with a
   Canadian utility finding TOU induces larger simultaneous "shadow peaks" that exceed
   local capacity while central managed charging resolves the coordination problem.
   Changed: tracks 1.1, 1.2 and 6.2 are framed as corroboration of an established result
   on a heterogeneous feeder population, not as a finding. What the search did not turn
   up is the population-level number for the staggered-boundary remedy (6.2) and the
   transformer-blind failure mode of feeder-level valley filling (1.1); those are stated
   as this repo's quantification, with the caveat that a search is not proof of absence.

2. Load versus generation in network-upgrade cost allocation.
   Found: industry explainers on distribution-factor cost allocation (Pearl Street
   Technologies), RMI's 2025 series on large loads driving network upgrades (including
   Virginia examples where a 111 MW load triggered a $28M upgrade and a 77 MW load a
   $140M one), and state commissions adopting a "but for" cost-causation standard for
   large-load tariffs.
   Changed: RMI's examples imply roughly $0.25M to $1.8M per MW, far above the assumed
   unit costs in chapter 6, so chapter 6 claims nothing about cost LEVELS and reports H2
   as a mechanism result on a test system. No located study isolates the counterparty
   asymmetry H2 tests; the mechanics themselves are standard tariff practice.

3. Cross-load spillover (H1).
   Not run as a separate search in this session. Damianakis et al. (2023) is the nearest
   result and may already contain it in a different form; H1 is therefore presented as a
   pre-registered test with its minimum detectable effect, not as a novel effect.

## Numbers from the literature used as inputs

None of the searched papers' numbers are used as model inputs. Every magnitude that
drives a result is listed in the dataclass that owns it (HomeParams, EVParams, Econ,
ProgramCost, costalloc.build_118) and is recorded in the `inputs` field of each result.
