"""Deterministic API removal/deprecation scanner against the bundled table."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .models import Evidence, Finding

DATA_PATH = Path(__file__).parent / "data" / "api_removals.yaml"


def load_table() -> list[dict]:
    with open(DATA_PATH) as f:
        return yaml.safe_load(f)


def parse_version(v: str) -> tuple[int, ...]:
    m = re.match(r"v?(\d+)\.(\d+)", v.strip())
    if not m:
        return ()
    return (int(m.group(1)), int(m.group(2)))


def _iter_api_versions(text: str):
    """Yield (apiVersion, kind, name, namespace) from kubectl -o yaml List output."""
    try:
        docs = yaml.safe_load_all(text)
    except yaml.YAMLError:
        return
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        items = doc.get("items") or [doc]
        for item in items:
            if not isinstance(item, dict):
                continue
            meta = item.get("metadata") or {}
            yield (
                item.get("apiVersion", ""),
                item.get("kind", ""),
                meta.get("name", ""),
                meta.get("namespace", ""),
            )


def scan(evidence: Evidence) -> list[Finding]:
    src = parse_version(evidence.source_version)
    tgt = parse_version(evidence.target_version)
    if not src or not tgt:
        return [
            Finding(
                severity="WARNING",
                area="APIs",
                detail=f"Unparseable version pair {evidence.source_version!r} → {evidence.target_version!r}; "
                "API removal scan skipped.",
                classification="Unknown Risks",
            )
        ]

    table = load_table()
    findings: list[Finding] = []
    seen: set[tuple] = set()

    # Scan every yaml-producing command's stdout for apiVersions in use.
    scan_names = {
        "deployments", "statefulsets", "daemonsets", "jobs", "cronjobs",
        "storageclasses", "persistentvolumes", "persistentvolumeclaims",
        "networkpolicies", "ingresses", "hpas", "pdbs", "psp",
        "priorityclasses", "runtimeclasses", "endpointslices", "leases", "csrs",
        "crds-yaml", "validatingwebhooks", "mutatingwebhooks",
    }

    for name in scan_names:
        text = evidence.stdout(name)
        if not text:
            continue
        for api, kind, obj, ns in _iter_api_versions(text):
            if not api:
                continue
            for row in table:
                if api != row["api"]:
                    continue
                if kind and kind not in row.get("kinds", []):
                    continue
                removed = parse_version(str(row["removed_in"]))
                deprecated = parse_version(str(row.get("deprecated_in", "")))
                key = (api, kind, obj, ns, row["removed_in"])
                if key in seen:
                    continue
                if removed and src < removed <= tgt:
                    seen.add(key)
                    findings.append(
                        Finding(
                            severity="CRITICAL",
                            area="APIs",
                            namespace=ns,
                            object=obj,
                            kind=kind,
                            api_version=api,
                            detail=f"API {api} for {kind} is removed in Kubernetes {row['removed_in']} "
                            f"(source {evidence.source_version} → target {evidence.target_version}). "
                            f"Object will fail after upgrade.",
                            remediation=row.get("migration", "Migrate to the replacement API before upgrading."),
                            classification="Verified Issues",
                        )
                    )
                elif deprecated and src < deprecated <= tgt and not (removed and src < removed <= tgt):
                    seen.add(key)
                    findings.append(
                        Finding(
                            severity="WARNING",
                            area="APIs",
                            namespace=ns,
                            object=obj,
                            kind=kind,
                            api_version=api,
                            detail=f"API {api} for {kind} is deprecated as of {row['deprecated_in']} "
                            f"and scheduled for removal after target {evidence.target_version}.",
                            remediation=row.get("migration", "Plan migration off this API."),
                            classification="Probable Issues",
                        )
                    )
    return findings
