"""Whether a model is in use, for the page. Two different questions:

setting_from(env): is a model switched on in this deployment? Asked before any recipe exists, for the
privacy notice. When it cannot be told, the answer is "on", so the notice is shown.

in_use(...): what happened to one recipe. "rules_only" only when a model was asked and every one of
those steps ended on the rules alone (model unavailable or rate limited), which is a normal state.
"""

from collections.abc import Iterable, Mapping

OFF, ON, RULES_ONLY = "off", "on", "rules_only"

# The settings that can send her words to a model, and the value that does
MODEL_SETTINGS = {"LABELLER": "rules_plus_model", "JOINER": "model", "SECOND_OPINION": "model",
                  "AGENT": "model", "TRANSLATOR": "model", "VISION": "model"}


def setting_from(env: Mapping[str, str]) -> str:
    values = {name: env.get(name) for name in MODEL_SETTINGS}
    if any(value is None for value in values.values()):
        return ON  # unsure: show the notice
    return ON if any(values[name].strip().lower() == on for name, on in MODEL_SETTINGS.items()) else OFF


def _labeller_asked(status: str | None) -> bool:
    return bool(status) and status.startswith("rules_plus_model")


def in_use(setting: str, labeller_statuses: Iterable[str | None], join_status: str | None,
           agent_status: str | None = None, translate_status: str | None = None) -> str:
    """A recipe's own record wins over the setting, which may have changed since."""
    asked: list[bool] = []  # one per model step that was asked: did it answer?
    for status in labeller_statuses:
        if _labeller_asked(status):
            asked.append(not status.endswith(":model_unavailable"))
    if join_status in {"ok", "unavailable"}:
        asked.append(join_status == "ok")
    if agent_status in {"ok", "no_plan", "unavailable"}:
        asked.append(agent_status == "ok")
    if translate_status in {"ok", "partly", "unavailable"}:
        asked.append(translate_status != "unavailable")
    if not asked:
        return OFF if setting == OFF else ON
    return ON if any(asked) else RULES_ONLY
