from dataclasses import dataclass


@dataclass(frozen=True)
class CorpusEntry:
    """One example of how the persona answered: what they saw (`context`) and what they wrote (`reply`)."""

    source: str  # "export" or the stem of an extra export file
    msg_id: int
    context: str
    reply: str
