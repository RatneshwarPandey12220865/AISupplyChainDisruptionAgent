"""One test per guardrail rule: the policy that decides whether a plan runs without a human."""
import pytest

from app.agents.guardrails import evaluate_guardrails
from app.config import settings


def plan(kind="alt_supplier", cost=500.0, reliability=0.9, confidence=0.9):
    option = {"kind": kind, "total_cost": cost, "reliability": reliability}
    return {"option": option, "confidence": confidence}


def test_cheap_confident_reliable_plan_auto_executes():
    assert evaluate_guardrails(plan(), {}, "medium") == ("auto_execute", [])


def test_wait_option_is_monitored_never_executed():
    assert evaluate_guardrails(plan(kind="wait", cost=0, reliability=None), {"vip_affected": True}, "critical") == (
        "monitor", [])


def test_cost_at_the_limit_is_allowed_but_above_escalates():
    assert evaluate_guardrails(plan(cost=settings.auto_approve_limit), {}, "low")[0] == "auto_execute"
    route, reasons = evaluate_guardrails(plan(cost=settings.auto_approve_limit + 1), {}, "low")
    assert route == "escalate" and "exceeds auto-approve limit" in reasons[0]


@pytest.mark.parametrize(
    ("kwargs", "impact", "severity", "expected"),
    [
        ({}, {"vip_affected": True}, "low", "VIP customer orders affected"),
        ({}, {}, "critical", "Critical severity disruption"),
        ({"reliability": 0.5}, {}, "low", "Supplier reliability 0.50 below"),
        ({"confidence": 0.2}, {}, "low", "Agent confidence 0.20 is low"),
    ],
)
def test_each_rule_escalates_with_a_reason(kwargs, impact, severity, expected):
    route, reasons = evaluate_guardrails(plan(**kwargs), impact, severity)
    assert route == "escalate"
    assert any(r.startswith(expected) for r in reasons)


def test_all_failed_rules_are_reported_together():
    _, reasons = evaluate_guardrails(plan(cost=1e6, reliability=0.1, confidence=0.1), {"vip_affected": True}, "critical")
    assert len(reasons) == 5


@pytest.mark.parametrize("kwargs", [{"confidence": None}, {"reliability": None}])
def test_missing_scores_fail_closed(kwargs):
    route, reasons = evaluate_guardrails(plan(**kwargs), {}, "low")
    assert route == "escalate"
    assert reasons and ("missing" in reasons[0] or "unknown" in reasons[0])


def test_option_without_a_reliability_field_is_not_penalised():
    recommendation = {"option": {"kind": "expedite", "total_cost": 100.0}, "confidence": 0.9}
    assert evaluate_guardrails(recommendation, {}, "low") == ("auto_execute", [])
