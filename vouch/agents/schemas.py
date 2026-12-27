"""The shape each answer must have. The AI service enforces it; the hub still checks."""


def _object(**properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties)}


def _array(items: dict) -> dict:
    return {"type": "array", "items": items}


def _text(*allowed: str) -> dict:
    return {"type": "string", "enum": list(allowed)} if allowed else {"type": "string"}


CITATIONS = _array(_object(line_id=_text(), quote=_text()))


def triage() -> dict:
    return _object(timeline=CITATIONS)


def root_cause(settings: list[str]) -> dict:
    return _object(cause_setting=_text(*settings), evidence=CITATIONS)


def verifier(settings: list[str]) -> dict:
    change = _object(setting=_text(*settings), value=_text())
    return _object(verdict=_text("agree", "disagree"), fix=_array(change))


def plan(skills: list[str], names: list[str]) -> dict:
    choice = _object(skill=_text(*skills), name=_text(*names), reason=_text())
    return _object(choices=_array(choice))


def report(names: list[str]) -> dict:
    review = _object(agent=_text(*names), value={"type": "integer"}, reason=_text())
    return _object(text=_text(), reviews=_array(review))
