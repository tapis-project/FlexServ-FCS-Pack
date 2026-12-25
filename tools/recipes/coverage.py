"""Count omissions and retain a source example for each reason."""

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Coverage:
    counts: Counter[str] = field(default_factory=Counter)
    examples: dict[str, str] = field(default_factory=dict)

    def skip(self, kind: str, where: str) -> None:
        self.counts[kind] += 1
        self.examples.setdefault(kind, where)
