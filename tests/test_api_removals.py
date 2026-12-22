"""Removed-API objects in evidence → CRITICAL findings with all six fields."""

from k8s_upgrader.api_removals import scan
from k8s_upgrader.models import CommandResult, Evidence

PSP_EVIDENCE_YAML = """\
apiVersion: v1
items:
- apiVersion: policy/v1beta1
  kind: PodSecurityPolicy
  metadata:
    name: restricted
    namespace: kube-system
spec: {}
kind: List
"""

CRONJOB_EVIDENCE_YAML = """\
apiVersion: v1
items:
- apiVersion: batch/v1beta1
  kind: CronJob
  metadata:
    name: backup
    namespace: default
spec: {}
kind: List
"""


def make_evidence(src: str, tgt: str, name: str, stdout: str) -> Evidence:
    ev = Evidence(source_version=src, target_version=tgt)
    ev.commands.append(CommandResult(name=name, command="kubectl get x", exit_code=0, stdout=stdout))
    return ev


def test_psp_removed_in_125_is_critical():
    ev = make_evidence("1.24", "1.25", "psp", PSP_EVIDENCE_YAML)
    findings = scan(ev)
    assert len(findings) == 1
    f = findings[0]
    assert f.severity == "CRITICAL"
    assert f.area == "APIs"
    assert f.namespace == "kube-system"
    assert f.object == "restricted"
    assert f.kind == "PodSecurityPolicy"
    assert f.api_version == "policy/v1beta1"
    assert "1.25" in f.detail
    assert f.remediation
    assert f.classification == "Verified Issues"


def test_cronjob_batch_v1beta1_critical_on_125_target():
    ev = make_evidence("1.24", "1.25", "cronjobs", CRONJOB_EVIDENCE_YAML)
    findings = scan(ev)
    assert any(f.severity == "CRITICAL" and f.kind == "CronJob" for f in findings)


def test_no_finding_when_already_on_safe_api():
    safe = PSP_EVIDENCE_YAML.replace("policy/v1beta1", "policy/v1")
    ev = make_evidence("1.24", "1.25", "psp", safe)
    # policy/v1 PodSecurityPolicy does not exist, but scanner keys off api+kind match
    # — policy/v1 is not in the table for PSP removal at 1.25 with kind match on v1
    findings = [f for f in scan(ev) if f.severity == "CRITICAL"]
    assert findings == []


def test_unparseable_versions_yield_unknown_risk():
    ev = Evidence(source_version="banana", target_version="1.37")
    findings = scan(ev)
    assert findings and findings[0].classification == "Unknown Risks"


def test_target_below_removal_version_no_critical():
    ev = make_evidence("1.23", "1.24", "psp", PSP_EVIDENCE_YAML)
    assert [f for f in scan(ev) if f.severity == "CRITICAL"] == []
