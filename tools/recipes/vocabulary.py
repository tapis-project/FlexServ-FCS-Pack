"""Translate recipe selectors and reject new words until reviewed."""

from dataclasses import dataclass
from pathlib import Path
import yaml


class UnknownWord(ValueError):
    def __init__(self, where: str, word: str):
        super().__init__(f"Unknown word {word!r} in {where}. Review the vocabulary before rebuilding.")


@dataclass
class Vocabulary:
    hardware: dict
    layouts: dict[str, str]
    memory_gb: dict[str, int]
    selectors: set[str]

    def layout(self, word: str, where: str) -> str:
        if word not in self.layouts:
            raise UnknownWord(where, word)
        return self.layouts[word]

    def check(self, items: list | dict | None, where: str) -> None:
        for word in items or []:
            if word not in self.selectors:
                raise UnknownWord(where, word)


def load(path: Path) -> Vocabulary:
    raw = yaml.safe_load(path.read_bytes())
    table = raw["hardware"]
    names = {"default"}
    for section in ("gpus", "aliases", "boards", "unsupported"):
        names.update(table[section])
    for gpu in table["gpus"].values():
        names.update([gpu["generation"], gpu["brand"], "arch:" + gpu["target"]])
    return Vocabulary(**raw, selectors=names)


def hardware_json(vocabulary: Vocabulary) -> dict:
    return vocabulary.hardware
