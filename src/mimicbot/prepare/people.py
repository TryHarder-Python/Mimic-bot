import random
from collections import Counter, OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass, field

from mimicbot.dto import ChatMessage
from mimicbot.llm.prompt import format_line
from mimicbot.prepare.corpus import label_persona

MIN_SAMPLE_CHARS = 15
MAX_EXCHANGES = 100


@dataclass
class PersonStats:
    user_id: int
    names: Counter[str] = field(default_factory=Counter)
    count: int = 0
    persona_interactions: int = 0  # replies between this person and the persona, both directions


class _RecentAuthors:
    """Bounded message_id → message map, to resolve reply targets in one streaming pass."""

    def __init__(self, window: int) -> None:
        self.window = window
        self._items: OrderedDict[int, ChatMessage] = OrderedDict()

    def get(self, message_id: int | None) -> ChatMessage | None:
        return self._items.get(message_id) if message_id is not None else None

    def add(self, msg: ChatMessage) -> None:
        self._items[msg.message_id] = msg
        if len(self._items) > self.window:
            self._items.popitem(last=False)


def _other_side(msg: ChatMessage, target: ChatMessage | None, persona_id: int) -> int | None:
    """If `msg` is a reply between the persona and someone else, return that someone's id."""
    if target is None or msg.user_id is None or target.user_id is None:
        return None
    if msg.user_id == persona_id and target.user_id != persona_id:
        return target.user_id
    if target.user_id == persona_id and msg.user_id != persona_id:
        return msg.user_id
    return None


def collect_stats(messages: Iterable[ChatMessage], persona_id: int, window: int = 5000) -> dict[int, PersonStats]:
    stats: dict[int, PersonStats] = {}
    recent = _RecentAuthors(window)
    for msg in messages:
        if msg.user_id is not None:
            person = stats.setdefault(msg.user_id, PersonStats(msg.user_id))
            person.names[msg.name] += 1
            person.count += 1
        other = _other_side(msg, recent.get(msg.reply_to), persona_id)
        if other is not None:
            stats[other].persona_interactions += 1
        recent.add(msg)
    return stats


def select_people(stats: dict[int, PersonStats], persona_id: int, top_n: int = 50) -> list[int]:
    """Everyone who talked with the persona, then the `top_n` most active members."""
    candidates = [s for uid, s in stats.items() if uid is not None and uid != persona_id]
    talked = sorted(
        (s for s in candidates if s.persona_interactions > 0),
        key=lambda s: (-s.persona_interactions, -s.count, s.user_id),
    )
    active = sorted(candidates, key=lambda s: (-s.count, s.user_id))[:top_n]
    return list(dict.fromkeys(s.user_id for s in [*talked, *active]))


def collect_samples(
    messages: Iterable[ChatMessage],
    user_ids: set[int],
    persona_id: int,
    label: str,
    per_user: int = 60,
    seed: int = 0,
) -> dict[int, list[str]]:
    """Per person: every exchange with the persona (up to 100) + a random sample of their
    messages that are at least 15 characters long."""
    rng = random.Random(seed)
    exchanges: dict[int, list[str]] = {uid: [] for uid in user_ids}
    reservoir: dict[int, list[str]] = {uid: [] for uid in user_ids}
    seen: Counter[int] = Counter()
    recent = _RecentAuthors(5000)
    for msg in messages:
        target = recent.get(msg.reply_to)
        other = _other_side(msg, target, persona_id)
        if other in user_ids and len(exchanges[other]) < MAX_EXCHANGES:
            exchanges[other].append(
                format_line(label_persona(msg, persona_id, label), label_persona(target, persona_id, label).name)
            )
        elif msg.user_id in user_ids and len(msg.text) >= MIN_SAMPLE_CHARS:
            uid = msg.user_id
            seen[uid] += 1
            line = format_line(msg)
            if len(reservoir[uid]) < per_user:
                reservoir[uid].append(line)
            else:
                j = rng.randrange(seen[uid])
                if j < per_user:
                    reservoir[uid][j] = line
        recent.add(msg)
    return {uid: exchanges[uid] + reservoir[uid] for uid in user_ids}
