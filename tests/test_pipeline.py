"""The pipeline must not fail quietly: a figure that cannot be drawn fails the run, and a
third-party circuit script that could run a shell command is refused before compiling."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run_all():
    spec = importlib.util.spec_from_file_location("run_all", ROOT / "scripts" / "run_all.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_failed_figure_is_recorded_and_returns_none():
    ra = _run_all()

    def broken():
        raise ValueError("keyword renamed upstream")

    assert ra._fig(broken) is None
    assert ra.FIGURE_FAILURES and "keyword renamed upstream" in ra.FIGURE_FAILURES[-1]


def test_run_meta_records_the_environment():
    env = _run_all()._environment()
    assert env["python"] and env["numpy"] and "pandapower" in env


def test_circuit_scripts_with_shell_commands_are_refused(tmp_path):
    from saturationpoint.xval.real_feeders import refuse_shell_commands

    (tmp_path / "Master.dss").write_text("clear\nnew circuit.x basekv=12.47\n")
    refuse_shell_commands(tmp_path)                       # clean folder passes
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "Run.DSS").write_text("compile master.dss\n  DOScmd rm -rf /\n")
    with pytest.raises(RuntimeError, match="DOScmd"):
        refuse_shell_commands(tmp_path)


def test_runtime_dependencies_cover_chapter_6():
    # costalloc imports pandapower at run time, so it cannot live in an optional extra
    text = (ROOT / "pyproject.toml").read_text()
    deps = text.split("dependencies = [", 1)[1].split("]", 1)[0]
    assert "pandapower" in deps
