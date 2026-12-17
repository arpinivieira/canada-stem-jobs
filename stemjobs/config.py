"""Load the field and skill definitions from config/*.toml."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'config'


@dataclass(frozen=True)
class Field:
    slug: str
    name: str
    titles: re.Pattern
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Skill:
    label: str
    group: str
    pattern: re.Pattern


def _any(patterns: list[str]) -> re.Pattern:
    return re.compile('|'.join(f'(?:{p})' for p in patterns), re.IGNORECASE)


@lru_cache
def fields() -> tuple[tuple[Field, ...], re.Pattern]:
    data = tomllib.loads((CONFIG / 'fields.toml').read_text(encoding='utf-8'))
    exclude = _any(data['exclude']['titles'])
    parsed = tuple(
        Field(f['slug'], f['name'], _any(f['titles']), tuple(f['keywords']))
        for f in data['field']
    )
    return parsed, exclude


@lru_cache
def skills() -> tuple[Skill, ...]:
    data = tomllib.loads((CONFIG / 'skills.toml').read_text(encoding='utf-8'))
    out = []
    for group, entries in data.items():
        for label, patterns in entries.items():
            # Word boundaries keep "sem" from matching "semester", "gc" from "gcse".
            pattern = re.compile(r'(?<![\w-])(?:' + '|'.join(patterns) + r')(?![\w-])', re.IGNORECASE)
            out.append(Skill(label, group, pattern))
    return tuple(out)
