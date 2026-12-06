from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    """The group member the bot imitates, as the prompts see them."""

    name: str  # how they are called in prompts, e.g. "Sam"
    language: str  # language of the chat, e.g. "Ukrainian"
    names: tuple[str, ...]  # extra name stems that wake the bot ("сем" matches "Семчику"); may be empty
