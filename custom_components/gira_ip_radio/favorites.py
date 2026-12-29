"""Pure helpers for matching Sonos favorites by stable ID or unique name."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Favorite:
    item_id: str
    name: str
    option: str


def favorites_from_items(items) -> tuple[Favorite, ...]:
    """Preserve sensor order but do not assume it equals Gira's order."""
    if not isinstance(items, Mapping):
        return ()
    entries = [(k, v.strip()) for k, v in items.items()
               if isinstance(k, str) and k.startswith("FV:")
               and isinstance(v, str) and v.strip()]
    counts = Counter(name.casefold() for _, name in entries)
    result = []
    used = set()
    for item_id, name in entries:
        option = name if counts[name.casefold()] == 1 else f"{name} ({item_id})"
        # Ensure unique option labels even if a real title happens to
        # contain the disambiguation suffix of another favorite.
        if option in used:
            option += f" [{item_id}]"
            while option in used:
                option += "*"
        used.add(option)
        result.append(Favorite(item_id, name, option))
    return tuple(result)


def match_favorite(
    favorites: tuple[Favorite, ...],
    candidates: list[str | None],
) -> Favorite | None:
    """Use only a unique exact title or ID; never infer a Gira position."""
    for candidate in candidates:
        if not isinstance(candidate, str) or not candidate.strip():
            continue
        direct = [f for f in favorites if f.item_id == candidate]
        if len(direct) == 1:
            return direct[0]
        exact = [f for f in favorites if f.name.casefold() == candidate.strip().casefold()]
        if len(exact) == 1:
            return exact[0]
    return None
