# Changelog

Numbers live in `results/` and are quoted, checked, in README.md, FINDINGS.md and
FALSIFICATION.md; this file only says what changed and where to look.

## 1.1.0 (8 October 2026), tag `findings-2026-10`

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
