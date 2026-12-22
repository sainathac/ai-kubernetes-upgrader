"""End-to-end CLI with mocked kubectl + LLM; exit codes per contract."""

import json
from pathlib import Path
from unittest.mock import patch

from k8s_upgrader.cli import main
from k8s_upgrader.models import CommandResult, Evidence

VALID_REPLY = """\
UPGRADE DECISION:
APPROVED

READINESS SCORE:
95/100

CONFIDENCE:
80%
"""


def _fake_collect(src, tgt, context=None):
    ev = Evidence(source_version=src, target_version=tgt, context=context or "")
    for name in ("version", "cluster-info", "top-nodes"):
        ev.commands.append(
            CommandResult(name=name, command=f"kubectl {name}", exit_code=0, stdout="ok")
        )
    return ev


def test_cli_happy_path_writes_report(tmp_path: Path):
    out = tmp_path / "run"
    with patch("k8s_upgrader.cli.collect", side_effect=_fake_collect), \
         patch("k8s_upgrader.cli.generate_report", return_value=VALID_REPLY) as gen:
        code = main(["--source", "1.36", "--target", "1.37", "--output", str(out)])
    assert code == 0
    assert (out / "report.md").read_text() == VALID_REPLY
    assert (out / "evidence.json").exists()
    findings = json.loads((out / "verified_findings.json").read_text())
    assert isinstance(findings, list)
    assert gen.call_count == 1


def test_cli_missing_args_exits_nonzero():
    try:
        main([])
    except SystemExit as e:
        assert e.code != 0
    else:
        raise AssertionError("expected SystemExit")


def test_cli_cluster_down_exits_2_without_llm(tmp_path: Path):
    with patch("k8s_upgrader.cli.collect", side_effect=RuntimeError("cluster unreachable: x")), \
         patch("k8s_upgrader.cli.generate_report") as gen:
        code = main(["--source", "1.36", "--target", "1.37", "--output", str(tmp_path / "r")])
    assert code == 2
    gen.assert_not_called()


def test_cli_llm_failure_exits_3(tmp_path: Path):
    from k8s_upgrader.llm import LLMError

    with patch("k8s_upgrader.cli.collect", side_effect=_fake_collect), \
         patch("k8s_upgrader.cli.generate_report", side_effect=LLMError("boom")):
        code = main(["--source", "1.36", "--target", "1.37", "--output", str(tmp_path / "r")])
    assert code == 3
