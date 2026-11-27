def parse_chance(arg: str | None) -> float | None:
    """`/mimic_chance 5` → 0.05. Accepts 0–100 (percent); anything else → None."""
    if arg is None:
        return None
    try:
        percent = float(arg.strip().rstrip("%"))
    except ValueError:
        return None
    if not 0 <= percent <= 100:
        return None
    return percent / 100


def status_text(enabled: bool, model: str, chance: float, used: int, limit: int, stored: int) -> str:
    return "\n".join([
        f"MimicBot: {'увімкнено ✅' if enabled else 'вимкнено ⛔'}",
        f"Модель: {model}",
        f"Випадкові відповіді: {chance * 100:g}%",
        f"Запити до LLM сьогодні: {used}/{limit}",
        f"Повідомлень збережено: {stored}",
    ])
