"""Collector records per-command failures without aborting; fatal only on unreachable cluster."""

from unittest.mock import patch

import pytest

from k8s_upgrader.collector import collect, run_command


def test_run_command_records_nonzero_exit():
    with patch("k8s_upgrader.collector.subprocess.run") as m:
        m.return_value = type("P", (), {"returncode": 1, "stdout": "", "stderr": "not found"})()
        r = run_command("psp", ["get", "psp"])
    assert r.exit_code == 1
    assert not r.ok
    assert "not found" in r.stderr


def test_collect_records_failure_but_continues():
    def fake_run(cmd, **kwargs):
        # fail top-nodes only
        if "top" in cmd:
            return type("P", (), {"returncode": 1, "stdout": "", "stderr": "metrics not available"})()
        return type("P", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()

    with (
        patch("k8s_upgrader.collector.shutil.which", return_value="/usr/bin/kubectl"),
        patch("k8s_upgrader.collector.subprocess.run", side_effect=fake_run),
    ):
        ev = collect("1.36", "1.37")

    top = ev.get("top-nodes")
    assert top is not None and not top.ok
    assert any("top-nodes" in e for e in ev.collection_errors)
    assert ev.get("version").ok  # other commands still ran


def test_collect_raises_when_cluster_unreachable():
    def fake_run(cmd, **kwargs):
        return type("P", (), {"returncode": 1, "stdout": "", "stderr": "connection refused"})()

    with (
        patch("k8s_upgrader.collector.shutil.which", return_value="/usr/bin/kubectl"),
        patch("k8s_upgrader.collector.subprocess.run", side_effect=fake_run),
        pytest.raises(RuntimeError, match="unreachable"),
    ):
        collect("1.36", "1.37")
