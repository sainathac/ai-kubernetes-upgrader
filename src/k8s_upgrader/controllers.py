"""Known-controller catalog matcher (from the source prompt's list)."""

from __future__ import annotations

import re

import yaml

from .models import Evidence, Finding

KNOWN: list[tuple[str, str]] = [
    ("cert-manager", "cert-manager"),
    ("ingress-nginx", "ingress-nginx"),
    ("external-dns", "external-dns"),
    ("cluster-autoscaler", "cluster-autoscaler"),
    ("metrics-server", "metrics-server"),
    ("kube-prometheus-stack", "kube-prometheus-stack"),
    ("prometheus-operator", "prometheus-operator"),
    ("argo-cd", "argo-cd"),
    ("flux", "flux"),
    ("crossplane", "crossplane"),
    ("istio", "istio"),
    ("linkerd", "linkerd"),
    ("gatekeeper", "gatekeeper"),
    ("kyverno", "kyverno"),
    ("velero", "velero"),
    ("karpenter", "karpenter"),
    ("aws-load-balancer-controller", "aws-load-balancer-controller"),
    ("ebs-csi-driver", "ebs-csi-driver"),
    ("efs-csi-driver", "efs-csi-driver"),
    ("cilium", "cilium"),
    ("calico", "calico"),
    ("antrea", "antrea"),
]


def _deploy_items(text: str) -> list[dict]:
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return []
    if not isinstance(doc, dict):
        return []
    return [i for i in (doc.get("items") or []) if isinstance(i, dict)]


def analyze(evidence: Evidence) -> list[Finding]:
    findings: list[Finding] = []
    found: set[str] = set()

    for cmd in ("deployments", "statefulsets", "daemonsets"):
        for item in _deploy_items(evidence.stdout(cmd)):
            meta = item.get("metadata") or {}
            name = str(meta.get("name", "")).lower()
            ns = str(meta.get("namespace", ""))
            spec = item.get("spec") or {}
            template = spec.get("template") or {}
            images = [
                c.get("image", "")
                for c in (template.get("spec") or {}).get("containers", [])
                if isinstance(c, dict)
            ]
            haystack = name + " " + " ".join(images).lower()
            for label, pattern in KNOWN:
                if label in found:
                    continue
                if re.search(re.escape(pattern), haystack):
                    found.add(label)
                    findings.append(
                        Finding(
                            severity="INFO",
                            area="Controllers",
                            namespace=ns,
                            object=str(meta.get("name", "")),
                            kind=item.get("kind", "Deployment"),
                            detail=f"Detected controller: {label}. Verify its supported Kubernetes versions "
                            "against the target before upgrading.",
                            remediation=f"Check {label} release notes / compatibility matrix for {evidence.target_version}.",
                            classification="Probable Issues",
                        )
                    )
    return findings
