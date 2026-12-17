"""Sort a job into STEM fields by its title, and tag the skills it asks for."""
from __future__ import annotations

import re

from .config import fields, skills

PROVINCES = {
    'AB': 'Alberta', 'BC': 'British Columbia', 'MB': 'Manitoba', 'NB': 'New Brunswick',
    'NL': 'Newfoundland and Labrador', 'NS': 'Nova Scotia', 'NT': 'Northwest Territories',
    'NU': 'Nunavut', 'ON': 'Ontario', 'PE': 'Prince Edward Island', 'QC': 'Quebec',
    'SK': 'Saskatchewan', 'YT': 'Yukon',
}


def normalize_title(title: str) -> str:
    return re.sub(r'\s+', ' ', title).strip().lower()


def classify(title: str) -> list[str]:
    """Return the slugs of every field the title belongs to; [] if none or excluded."""
    all_fields, exclude = fields()
    t = normalize_title(title)
    if exclude.search(t):
        return []
    return [f.slug for f in all_fields if f.titles.search(t)]


def tag_skills(text: str) -> list[str]:
    if not text:
        return []
    return [s.label for s in skills() if s.pattern.search(text)]


HOURS_PER_YEAR = 52


def annual_salary(amount: float | None, unit: str | None, hours_per_week: float | None) -> int | None:
    """Turn a posted rate into an approximate annual figure in CAD."""
    if amount is None or not unit:
        return None
    unit = unit.upper()
    if unit.startswith('HOUR'):
        return round(amount * (hours_per_week or 37.5) * HOURS_PER_YEAR)
    if unit.startswith('WEEK'):
        return round(amount * HOURS_PER_YEAR)
    if unit.startswith('MONTH'):
        return round(amount * 12)
    if unit.startswith(('YEAR', 'ANNUAL')):
        return round(amount)
    return None


def hours_midpoint(text: str | None) -> float | None:
    """'30 to 40 hours per week' -> 35.0"""
    if not text:
        return None
    nums = [float(n) for n in re.findall(r'\d+(?:\.\d+)?', text)]
    if not nums:
        return None
    return sum(nums[:2]) / len(nums[:2])
