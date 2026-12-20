"""The budget alerts must measure real usage, not usage net of the account's credits."""

from pathlib import Path

TEMPLATE = (Path(__file__).parents[2] / "template.yaml").read_text(encoding="utf-8")
BUDGET = TEMPLATE.split("MonthlyBudget:")[1].split("\nOutputs:")[0]


def test_credits_do_not_hide_spend_from_the_alerts():
    assert "CostTypes: {IncludeCredit: false}" in BUDGET


def test_alerts_at_the_agreed_amounts():
    for kind, dollars in (("ACTUAL", 5), ("ACTUAL", 10), ("ACTUAL", 15), ("FORECASTED", 15)):
        line = next(line for line in BUDGET.splitlines()
                    if f"NotificationType: {kind}" in line and line.rstrip().endswith(f"Threshold: {dollars}}}"))
        assert "GREATER_THAN" in line
