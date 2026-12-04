from dataclasses import dataclass


@dataclass(frozen=True)
class CorpusEntry:
    """One example of how Ostap answered: what he saw (`context`) and what he wrote (`reply`)."""

    source: str  # "export" or the stem of an extra export file
    msg_id: int
    context: str
    reply: str
