def number_said(value: float | None) -> str:
    return "none" if value is None else f"{round(value, 2):g}"


def counted(number: float, thing: str) -> str:
    return f"{number_said(number)} {thing}{'s' * (number != 1)}"
