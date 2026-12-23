"""The claims guard must pass on the real docs and FAIL on each kind of breakage.

Every injection test starts from the real README/FINDINGS, breaks exactly one thing, and
asserts the guard notices. A guard that cannot fail is decoration.
"""
import re
from pathlib import Path

import pytest

import check_claims as cc

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()
FINDINGS = (ROOT / "FINDINGS.md").read_text()


def drop(text, phrase, repl="earlier work"):
    """Replace a phrase even where markdown wrapped it across a line break."""
    pat = r"\s+".join(re.escape(w) for w in phrase.split())
    out, n = re.subn(pat, repl, text)
    assert n, f"test setup: {phrase!r} not in the document"
    return out


def run(tmp_path, readme=README, findings=FINDINGS):
    r = tmp_path / "README.md"
    f = tmp_path / "FINDINGS.md"
    r.write_text(readme)
    f.write_text(findings)
    return cc.check(r, f)


def test_guard_passes_on_real_docs(tmp_path):
    assert run(tmp_path) == []


def test_fails_when_employer_disclaimer_deleted(tmp_path):
    broken = drop(README, "not connected to my employer", "connected to nothing")
    errs = run(tmp_path, readme=broken)
    assert any("not connected to my employer" in e for e in errs)


def test_fails_when_independence_statement_deleted(tmp_path):
    broken = drop(README, "independent personal project", "project")
    assert any("independent personal project" in e for e in run(tmp_path, readme=broken))


@pytest.mark.parametrize("cite", ["Edmunds et al. (2021)", "Damianakis et al. (2023)",
                                  "arXiv 2609.03030", "Gillingham & Palmer (2014)"])
def test_fails_when_prior_art_attribution_deleted(tmp_path, cite):
    broken = drop(README, cite)
    assert any(cite in e for e in run(tmp_path, readme=broken))


def test_fails_on_overclaim_outside_blockquote(tmp_path):
    broken = README + "\nThis repo is the first to measure cross-load spillover.\n"
    assert any("[forbidden]" in e for e in run(tmp_path, readme=broken))


def test_overclaim_inside_not_claimed_blockquote_is_allowed(tmp_path):
    ok = README + "\n> **Not claimed:** that this is the first to study it.\n"
    assert not any("[forbidden]" in e for e in run(tmp_path, readme=ok))


def test_forbidden_phrase_wrapped_across_lines_still_caught(tmp_path):
    broken = README + "\nThis analysis\nproves that staggering works.\n"
    assert any("[forbidden]" in e for e in run(tmp_path, readme=broken))


def test_required_phrase_wrapped_across_lines_still_matches(tmp_path):
    wrapped = README.replace("independent personal project", "independent personal\nproject")
    assert not any("independent personal project" in e for e in run(tmp_path, readme=wrapped))


def test_fails_when_a_quoted_number_drifts(tmp_path):
    fn = {cid: f for cid, _, f in cc.FIGURES}["dc_median_mw"]
    want = fn(cc.load_results())                       # e.g. "3.1 MW"
    broken = README.replace(want, "9.9 MW")
    assert any("dc_median_mw" in e for e in run(tmp_path, readme=broken))


def _check_with_brief(tmp_path, brief_text):
    b = tmp_path / "brief.md"
    b.write_text(brief_text)
    r, f = tmp_path / "README.md", tmp_path / "FINDINGS.md"
    r.write_text(README)
    f.write_text(FINDINGS)
    return cc.check(r, f, brief=b)


def test_fails_when_a_practitioner_brief_number_drifts(tmp_path):
    brief = (ROOT / cc.BRIEF).read_text()
    want = {cid: f for cid, _, f in cc.FIGURES}["ev_sat_tou_timer"](cc.load_results())
    assert want in brief
    errs = _check_with_brief(tmp_path, brief.replace(want, "99.9%"))
    assert any("ev_sat_tou_timer" in e and cc.BRIEF in e for e in errs)


def test_fails_on_overclaim_in_the_practitioner_brief(tmp_path):
    brief = (ROOT / cc.BRIEF).read_text() + "\nThis proves staggering works.\n"
    assert any("[forbidden]" in e and cc.BRIEF in e for e in _check_with_brief(tmp_path, brief))


def test_fails_when_h2_coefficient_loses_its_interval(tmp_path):
    res = cc.load_results()
    ci = (f"95% CI {cc.g(res, 'h2_panel_regression', 'ci_low'):.2f} to "
          f"{cc.g(res, 'h2_panel_regression', 'ci_high'):.2f}")
    broken = drop(README, ci, "a wide interval")
    errs = run(tmp_path, readme=broken)
    assert any("[h2]" in e or "h2_ci" in e for e in errs)


def test_fails_when_provenance_label_flipped(tmp_path):
    old = "| measured | `generation_completion_probability` |"
    assert old in README
    broken = README.replace(old, "| modeled | `generation_completion_probability` |")
    assert any("[label]" in e for e in run(tmp_path, readme=broken))


def test_fails_when_scope_caveat_deleted(tmp_path):
    broken = drop(FINDINGS, "not a population-weighted national average", "a national figure")
    assert any("national average" in e for e in run(tmp_path, findings=broken))


def test_fails_when_blocker_statement_deleted(tmp_path):
    broken = drop(README, "blocked on data that is not publicly reachable", "pending")
    assert any("blocked on data that is not publicly reachable" in e
               for e in run(tmp_path, readme=broken))


def test_fails_when_the_rescope_is_deleted(tmp_path):
    fals = (ROOT / "FALSIFICATION.md").read_text()
    broken = drop(fals, "Rescoped in place", "Noted")
    f = tmp_path / "FALSIFICATION.md"
    f.write_text(broken)
    r = tmp_path / "README.md"
    r.write_text(README)
    g = tmp_path / "FINDINGS.md"
    g.write_text(FINDINGS)
    assert any("Rescoped in place" in e for e in cc.check(r, g, falsification=f))


def test_fails_when_a_robustness_span_drifts(tmp_path):
    fals = (ROOT / "FALSIFICATION.md").read_text()
    fn = {cid: f for cid, _, f in cc.FIGURES}["rb_ev_span"]
    want = fn(cc.load_results())
    f = tmp_path / "FALSIFICATION.md"
    f.write_text(fals.replace(want, "20.0% to 30.0%"))
    r = tmp_path / "README.md"
    r.write_text(README)
    g = tmp_path / "FINDINGS.md"
    g.write_text(FINDINGS)
    assert any("rb_ev_span" in e for e in cc.check(r, g, falsification=f))


def _ship_repo(tmp_path, email, committer=None):
    import hashlib
    import os
    import shutil
    import subprocess
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "check_ships.py", tmp_path / "tools" / "check_ships.py")
    (tmp_path / "README.md").write_text("clean\n")
    git_env = {**os.environ, "GIT_COMMITTER_EMAIL": committer} if committer else None
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True, env=git_env)
    run("git", "init", "-q")
    run("git", "-c", f"user.email={email}", "-c", "user.name=x", "add", "-A")
    run("git", "-c", f"user.email={email}", "-c", "user.name=x", "commit", "-q", "-m", "x")
    # a stand-in employer, so these tests never write the real one
    env = {**os.environ,
           "CHECK_SHIPS_EMPLOYER_SHA256": hashlib.sha256(b"ACME").hexdigest()}
    return lambda *flags: subprocess.run(["python3", "tools/check_ships.py", *flags],
                                         cwd=tmp_path, capture_output=True, text=True,
                                         env=env).returncode


def test_ship_check_flags_the_employer_anywhere_in_the_tree(tmp_path):
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com")
    assert ship() == 0
    (tmp_path / "README.md").write_text("Not affiliated with ACME.\n")
    assert ship() == 1                    # the README disclaimer is not exempt any more


def test_ship_check_ignores_contributor_identity_by_default(tmp_path):
    ship = _ship_repo(tmp_path, "contributor@users.noreply.github.com")
    assert ship() == 0                    # CI on a contributor's pull request passes


def test_ship_check_release_mode_rejects_wrong_author(tmp_path):
    ship = _ship_repo(tmp_path, "someone@users.noreply.github.com")
    assert ship("--release") == 1         # a release must carry the maintainer identity


def test_ship_check_release_mode_accepts_a_pull_request_merged_on_github(tmp_path):
    # Merging on github.com records the maintainer as author and GitHub as committer;
    # every commit on main since pull request 3 looks like this.
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com", committer="noreply@github.com")
    assert ship("--release") == 0


def test_ship_check_release_mode_rejects_another_committer(tmp_path):
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com", committer="someone@example.com")
    assert ship("--release") == 1



@pytest.mark.parametrize("phrase", ["sensitivity bound", "Jones et al. (2022)",
                                    "Kauschke et al. (2025)", "Wilson et al. (2024)",
                                    "not for the reason the pre-registration gave"])
def test_fails_when_a_literature_review_reframing_is_deleted_from_readme(tmp_path, phrase):
    broken = drop(README, phrase, "something else")
    assert any(phrase in e for e in run(tmp_path, readme=broken))


def test_fails_when_the_h2_mechanism_correction_is_deleted(tmp_path):
    broken = drop(FINDINGS, "the pre-registered explanation was wrong", "as expected")
    assert any("pre-registered explanation was wrong" in e
               for e in run(tmp_path, findings=broken))


def test_fails_when_the_real_feeder_rescope_is_deleted(tmp_path):
    broken = drop(FINDINGS, "a property of the synthetic population", "general")
    assert any("property of the synthetic population" in e
               for e in run(tmp_path, findings=broken))


def test_forbidden_language_in_literature_md_is_caught(tmp_path):
    lit = (ROOT / "LITERATURE.md").read_text() + "\nThis repo is the first to test spillover.\n"
    f = tmp_path / "LITERATURE.md"
    f.write_text(lit)
    r, g_ = tmp_path / "README.md", tmp_path / "FINDINGS.md"
    r.write_text(README)
    g_.write_text(FINDINGS)
    assert any("[forbidden] LITERATURE.md" in e for e in cc.check(r, g_, literature=f))


def test_fails_when_literature_drops_its_absence_caveat(tmp_path):
    lit = drop((ROOT / "LITERATURE.md").read_text(), "absence is not proof", "see above")
    f = tmp_path / "LITERATURE.md"
    f.write_text(lit)
    r, g_ = tmp_path / "README.md", tmp_path / "FINDINGS.md"
    r.write_text(README)
    g_.write_text(FINDINGS)
    assert any("absence is not proof" in e for e in cc.check(r, g_, literature=f))


def _check_with_falsification(tmp_path, fals_text):
    f = tmp_path / "FALSIFICATION.md"
    f.write_text(fals_text)
    r, g_ = tmp_path / "README.md", tmp_path / "FINDINGS.md"
    r.write_text(README)
    g_.write_text(FINDINGS)
    return cc.check(r, g_, falsification=f)


def test_fails_when_a_real_feeder_table_cell_drifts(tmp_path):
    fals = (ROOT / "FALSIFICATION.md").read_text()
    row = next(x for x in cc.v2_table_rows(cc.load_results()) if x.startswith("| EPRI J1 |"))
    cells = row.split(" | ")
    cells[4] = "99.9%"                                  # J1's 5%-criterion level, unmanaged
    tampered = " | ".join(cells)
    assert row in fals
    errs = _check_with_falsification(tmp_path, fals.replace(row, tampered))
    assert any("v2_table" in e for e in errs)


def test_fails_when_the_real_feeder_sample_caveat_is_deleted(tmp_path):
    broken = drop(FINDINGS, "Seven public circuits are not a sample of US feeders",
                  "These circuits are typical")
    assert any("not a sample of US feeders" in e for e in run(tmp_path, findings=broken))


def test_fails_when_the_bracket_caveat_is_deleted_from_readme(tmp_path):
    broken = drop(README, "the public models bracket every saturation level", "all is fine")
    assert any("the public models bracket every saturation level" in e
               for e in run(tmp_path, readme=broken))


def test_fails_when_a_real_feeder_row_label_is_flipped(tmp_path):
    old = "| modeled | `real_feeder_before_any_ev` |"
    assert old in README
    broken = README.replace(old, "| measured | `real_feeder_before_any_ev` |")
    assert any("[label] real_feeder_before_any_ev" in e for e in run(tmp_path, readme=broken))


def test_fails_when_the_real_circuit_direction_count_drifts(tmp_path):
    fn = {cid: f for cid, _, f in cc.FIGURES}["v2_dir_timer"]
    want = fn(cc.load_results())                        # "on 3 of 5 circuits, against ..."
    broken = drop(FINDINGS, want, "on every circuit")
    assert any("v2_dir_timer" in e for e in run(tmp_path, findings=broken))


def test_ship_check_history_mode_finds_what_a_later_commit_deleted(tmp_path):
    import subprocess
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com")
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True)
    ident = ["-c", "user.email=77601626+ASM-21@users.noreply.github.com", "-c", "user.name=x"]
    (tmp_path / "notes.md").write_text("scratch copy at /home/claude/run1\n")
    run("git", *ident, "add", "-A")
    run("git", *ident, "commit", "-q", "-m", "add notes")
    (tmp_path / "notes.md").unlink()
    run("git", *ident, "add", "-A")
    run("git", *ident, "commit", "-q", "-m", "remove notes")
    assert ship() == 0                    # the current tree is clean
    assert ship("--history") == 1         # but a push would publish the old blob


def test_ship_check_history_mode_reads_commit_messages(tmp_path):
    import subprocess
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com")
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True)
    ident = ["-c", "user.email=77601626+ASM-21@users.noreply.github.com", "-c", "user.name=x"]
    (tmp_path / "a.md").write_text("fine\n")
    run("git", *ident, "add", "-A")
    run("git", *ident, "commit", "-q", "-m", "numbers from the ACME planning study")
    assert ship() == 0
    assert ship("--history") == 1


def test_ship_check_history_mode_allows_contributor_signoffs_outside_release(tmp_path):
    import subprocess
    ship = _ship_repo(tmp_path, "77601626+ASM-21@users.noreply.github.com")
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True)
    ident = ["-c", "user.email=77601626+ASM-21@users.noreply.github.com", "-c", "user.name=x"]
    (tmp_path / "b.md").write_text("fine\n")
    run("git", *ident, "add", "-A")
    run("git", *ident, "commit", "-q", "-m", "fix typo\n\nSigned-off-by: A Person <a@b.org>")
    assert ship("--history") == 0                 # CI on a contributor's pull request
    assert ship("--history", "--release") == 1    # a release keeps messages clean


# ---------------------------------------------------------------- v1.2.0 tracks

def test_fails_when_a_thermal_table_cell_drifts(tmp_path):
    fals = (ROOT / "FALSIFICATION.md").read_text()
    row = next(x for x in cc.r2_table_rows(cc.load_results())
               if x.startswith("| C57.91 normal life |"))
    cells = row.split(" | ")
    cells[1] = "99.9%"                                  # the normal-life EV median
    assert row in fals
    errs = _check_with_falsification(tmp_path, fals.replace(row, " | ".join(cells)))
    assert any("r2_table" in e for e in errs)


def test_fails_when_a_smartds_table_cell_drifts(tmp_path):
    fals = (ROOT / "FALSIFICATION.md").read_text()
    row = cc.v3_table_rows(cc.load_results())[0]
    cells = row.split(" | ")
    cells[3] = "12.3%"                                  # the protocol run's 5% level
    assert row in fals
    errs = _check_with_falsification(tmp_path, fals.replace(row, " | ".join(cells)))
    assert any("v3_table" in e for e in errs)


def test_fails_when_the_thermal_nameplate_column_disagrees_with_chapter_1(tmp_path):
    import copy

    res = copy.deepcopy(cc.load_results())
    res["saturation_under_thermal_limits"]["value"]["nameplate"]["ev_unmanaged_median"] += 1.0
    r, f = tmp_path / "README.md", tmp_path / "FINDINGS.md"
    r.write_text(README)
    f.write_text(FINDINGS)
    assert any("[consistency] R.2" in e for e in cc.check(r, f, results=res))


def test_fails_when_the_4_8_outcome_is_misreported(tmp_path):
    want = {cid: f for cid, _, f in cc.FIGURES}["h48_predictions_failed"](cc.load_results())
    broken = drop(FINDINGS, want, "every prediction held")
    assert any("h48_predictions_failed" in e for e in run(tmp_path, findings=broken))


def test_fails_when_the_smartds_test_outcome_is_flipped(tmp_path):
    want = {cid: f for cid, _, f in cc.FIGURES}["v3_test"](cc.load_results())
    broken = drop(FINDINGS, want, "On this one feeder the test is not met")
    assert any("v3_test" in e for e in run(tmp_path, findings=broken))


def test_fails_when_the_4_8_preregistration_pointer_is_deleted(tmp_path):
    broken = drop(FINDINGS, "PREREGISTRATION.md, addendum 2", "the notes")
    assert any("addendum 2" in e for e in run(tmp_path, findings=broken))
