"""Report validation: mandated section headers and score ranges."""

from k8s_upgrader.report import validate_report

VALID = """\
UPGRADE DECISION:
CONDITIONAL

SOURCE VERSION:
1.36

TARGET VERSION:
1.37

READINESS SCORE:
82/100

CONFIDENCE:
75%

CRITICAL ISSUES:
- none
"""


def test_valid_report_passes():
    assert validate_report(VALID) == []


def test_missing_readiness_score_fails():
    bad = VALID.replace("READINESS SCORE:\n82/100", "")
    errs = validate_report(bad)
    assert any("READINESS SCORE" in e for e in errs)


def test_missing_upgrade_decision_fails():
    bad = VALID.replace("UPGRADE DECISION:", "")
    errs = validate_report(bad)
    assert any("UPGRADE DECISION" in e for e in errs)


def test_out_of_range_score_fails():
    bad = VALID.replace("82/100", "150/100")
    errs = validate_report(bad)
    assert any("out of range" in e for e in errs)
