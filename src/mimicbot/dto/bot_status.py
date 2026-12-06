from dataclasses import dataclass


@dataclass(frozen=True)
class BotStatus:
    enabled: bool
    model: str
    chance: float
    used: int
    limit: int
    stored: int
    context_replies: bool
