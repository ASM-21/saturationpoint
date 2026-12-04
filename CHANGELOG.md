# Changelog

Numbers live in `results/` and are quoted, checked, in README.md, FINDINGS.md and
FALSIFICATION.md; this file only says what changed and where to look.

## Unreleased

## 1.3.0 (4 December 2026)

New track 5.6 (pre-registered, PREREGISTRATION.md addendum 3): chapter 5's two EV
programs re-run with only part of the enrolled fleet responding, anchored on measured
residential demand response realisation from the phantomload repository
(`data/derived/dr_realisation_residential.json`, `tools/build_dr_realisation.py`).
FINDINGS.md claim 11 gains a paragraph; FALSIFICATION.md gains a row; figure
`ch5_delivered_flexibility.png`. Every earlier chapter 5 result is unchanged, and the
full-response column reproduces tracks 5.1 and 5.2 exactly (tests pin both).

## 1.2.0 (15 October 2026), tags `v1.2.0` and `findings-2026-10`

Three new tracks, literature round 4, and a bug that had been in every earlier tag. Every
result outside the staggered TOU comparisons reproduced byte for byte under the new code
before the bug was fixed.

Changed claims
- Claim 1: the nameplate limit now sits beside the IEEE C57.91 thermal limits (track R.2),
  and nameplate is called a conservative planning number.
- Claim 2: US field evidence for the timer effect (the EV Project's spike at a midnight
  boundary; Hilshey et al. on transformer aging) and the timer direction under the thermal
  limits.
- Claim 4: the COP curve is checked against a Canadian cold-climate test house.
- Claim 6: track 4.8, pre-registered before its code existed, did not support the post-hoc
  explanation of the heat pump null as stated; coordinating per service transformer is
  what reaches the primary outcome.
- Claim 7: the staggering numbers changed with the fix below.
- Claim 12: the timer direction holds under every transformer criterion.
- Claim 13: track V.3 met, on one NREL SMART-DS feeder, the falsification test set for
  this claim in v1.1.0; the public models now bracket the synthetic levels.
- Scope conditions: the EV model is set beside the US EV Project's home-charging data, and
  R.2 is named as an alternative saturation criterion.

Added
- Track R.2 (`thermal_check.py`, `shared/thermal.py`): the C57.91 Clause 7 thermal model,
  a normal-life and a gassing criterion, and a parameter sweep.
- Track 4.8 (`ch4_combined.track_4_8`, `evsessions.valley_fill_grouped`), with its
  predictions committed in PREREGISTRATION.md (addendum 2) before the code, and the
  outcome recorded after it ran.
- Track V.3 (`xval/smartds.py`, `fetch_data.py --smartds`): one SMART-DS feeder, every
  file checked against a pinned sha256 manifest.
- Track V.1 results `ev_model_vs_us_field_data` and `hp_model_vs_field_cop`.
- LITERATURE.md round 4.
- Claims guard: the R.2 and V.3 tables are rebuilt cell by cell, and R.2's nameplate
  column must equal chapters 1 and 2.

Fixed
- A TOU boundary before noon (the staggered group at 00:00) was read as "any time after
  midnight", so that group charged on arrival; the staggered-tariff helper had the same
  reading (FALSIFICATION.md error 19). Results in tracks 6.2, R.1, V.2 and V.3 changed.
- Figures are pinned to the DejaVu Sans font that ships with matplotlib, so their bytes no
  longer depend on the fonts a machine has installed; the two titles the wider font
  pushed past the figure edge now fit, and the track 4.8 labels no longer overlap.
- `run_meta.json` keeps one entry per results file, so a partial run no longer erases the
  record of how the others were produced.
- README's status section describes the published repository instead of a local build.

## 1.1.1 (8 October 2026), tags `v1.1.1` and `findings-2026-10`

The searches the October literature review had left undone (LITERATURE.md, round 3), and
release hardening. No headline number changed.

Changed claims
- Claim 4: a Department of Energy program notice effective 29 May 2026 ended the federal
  rebate for switching from gas, so track 2.5 now labels that rebate as the design that
  applied until May 2026 and adds the regime from June 2026; no federal incentive closes
  the gas gap. The model's cold-zone seasonal COP is set against Minnesota field data.
- Claim 8: FERC's show-cause orders are attributed to their own section 206 dockets, and
  the repo states it takes no position on pending proceedings (also in the README).
- Claim 11: the managed-charging cost assumption is set against the incentive Brattle
  proposed for a utility program.
- Scope conditions: the home-charging model is measured against Low Carbon London and
  Electric Nation (new V.1 result `ev_model_vs_field_trials`).

Added
- `tools/check_ships.py --history` applies the ship rules to every file version and
  commit message a push would publish; verify_all.sh and CI use it.
- CI on Python 3.10, 3.12 and 3.13; `run_meta.json` records library versions, and
  `requirements-results.txt` pins the versions behind the committed results.
- Circuit scripts containing a shell command are refused before OpenDSS compiles them.
- CONTRIBUTING.md item 1 points to two small SMART-DS feeders for testing an adapter.

Fixed
- pandapower moved from the `dev` extra to the core dependencies: chapter 6 imports it.

## 1.1.0 (8 October 2026), tag `v1.1.0`

A post-results literature review and a check against public utility-derived feeder
models, implemented. LITERATURE.md records what each search found and what it changed.

Changed claims
- Claim 1: the first-violation EV saturation is now labeled a property of the synthetic
  population (track V.2), and the 120%-of-nameplate case is a sensitivity bound rather than
  a planning limit, because IEEE C57.91 sets above-nameplate loading thermally.
- Claim 2: framed as a replication of Jones et al. (2022); track 1.9 asks how much
  randomized delay removes the timer peak.
- Claim 4: the payback result is stated against natural gas; track 2.9 adds propane, fuel
  oil and resistance heat.
- Claim 6: a post-hoc diagnostic in track 4.3 shows why the pre-registered heat pump
  outcome is null.
- Claim 7: staggered boundaries are credited to Kauschke et al. (2025) as a published
  tariff design.
- Claim 8: the H2 direction survives every balancing convention and branch-rating rule
  (track 6.1b), but the pre-registered mechanism did not; the asymmetry sits at buses
  without generation. PREREGISTRATION.md has a dated addendum.
- Claim 9: the LBNL file reproduces LBNL's own published headline.
- New claim 13: representativeness, from tracks V.1 (published benchmarks) and V.2 (seven
  public OpenDSS circuits).

Added
- Tracks 1.9, 2.9, 6.1b, V.1 and V.2; the 4.3 mechanism diagnostic; the LBNL replication
  in 3.6; 400 A and 600 A trunk-limit variants in the robustness sweep (R.1).
- `scripts/fetch_data.py --feeders` (feeder models at a pinned commit, not redistributed),
  the `validation` extra for the OpenDSS bindings, `data/derived/README.md` with per-file
  data terms, and a figure comparing the public circuits with the synthetic population.
- Claims-guard checks for every new number, the real-feeder table cell by cell, the new
  caveats, and overclaiming language in LITERATURE.md.

Fixed
- The chapter 2 box plot had stopped rendering under current matplotlib, and the run
  printed a warning and kept the 1.0.0 image. It renders again, and a figure that fails
  to render now fails the run instead of leaving a stale copy behind.
- Nine errors found during the revision, listed as items 10 to 18 in FALSIFICATION.md
  section 4.

Unchanged
- Every number in the 1.0.0 results reproduces unchanged. The robustness sweep gains two
  variants, so its direction counts are now out of ten instead of eight.

## 1.0.0 (September 2026), tag `findings-2026-09`

First release: chapters 1-6 on a synthetic population of 300 feeders, the analyst-choice
robustness sweep (R.1) and the falsification record.
