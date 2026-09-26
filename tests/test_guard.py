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
    broken = drop(README, "PPL Electric Utilities", "an unnamed company")
    errs = run(tmp_path, readme=broken)
    assert any("PPL Electric Utilities" in e for e in errs)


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
    broken = drop(README, "no git credentials", "some constraints")
    assert any("no git credentials" in e for e in run(tmp_path, readme=broken))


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


def _ship_repo(tmp_path, email):
    import shutil
    import subprocess
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "check_ships.py", tmp_path / "tools" / "check_ships.py")
    (tmp_path / "README.md").write_text("clean\n")
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True)
    run("git", "init", "-q")
    run("git", "-c", f"user.email={email}", "-c", "user.name=x", "add", "-A")
    run("git", "-c", f"user.email={email}", "-c", "user.name=x", "commit", "-q", "-m", "x")
    return lambda *flags: subprocess.run(["python3", "tools/check_ships.py", *flags],
                                         cwd=tmp_path, capture_output=True, text=True).returncode


def test_ship_check_ignores_contributor_identity_by_default(tmp_path):
    ship = _ship_repo(tmp_path, "contributor@users.noreply.github.com")
    assert ship() == 0                    # CI on a contributor's pull request passes


def test_ship_check_release_mode_rejects_wrong_author(tmp_path):
    ship = _ship_repo(tmp_path, "someone@users.noreply.github.com")
    assert ship("--release") == 1         # a release must carry the maintainer identity
