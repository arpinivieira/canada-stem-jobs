"""Write the job tables: a summary in README.md and one page per field in jobs/."""
from __future__ import annotations

import re
import tomllib
from collections import Counter
from datetime import date

from .classify import PROVINCES
from .config import CONFIG, ROOT, fields

README = ROOT / 'README.md'
JOBS_DIR = ROOT / 'jobs'
START, END = '<!-- JOBS:START -->', '<!-- JOBS:END -->'
README_ROWS = 15


def _cell(text) -> str:
    return re.sub(r'\s+', ' ', str(text or '')).replace('|', '/').strip() or '–'


def _salary(job: dict) -> str:
    annual = job.get('annual_salary_min')
    if annual:
        return f'~${annual / 1000:.0f}k/yr'
    return _cell(job.get('salary_text'))


def _where(job: dict) -> str:
    place = ', '.join(p for p in (job.get('city'), job.get('province')) if p)
    work = job.get('work_location')
    if work and work != 'on-site':
        place = f'{place} ({work})' if place else f'{work.capitalize()}, Canada' if work == 'remote' else work
    return _cell(place)


def _table(jobs: list[dict]) -> list[str]:
    rows = ['| Job | Employer | Location | Salary | Posted |', '| --- | --- | --- | --- | --- |']
    for j in jobs:
        rows.append(f"| [{_cell(j['title'])}]({j['url']}) | {_cell(j.get('employer'))} | {_where(j)} "
                    f"| {_salary(j)} | {_cell(j.get('posted'))} |")
    return rows


def _newest(jobs: list[dict]) -> list[dict]:
    return sorted(jobs, key=lambda j: (j.get('posted') or '', j['id']), reverse=True)


def field_page(field, jobs: list[dict], today: date) -> str:
    lines = [f'# {field.name} jobs in Canada', '',
             f'{len(jobs)} open postings, updated {today.isoformat()}. '
             'Grouped by province, newest first. [Back to all fields](../README.md)', '']
    by_prov: dict[str, list[dict]] = {}
    for j in jobs:
        by_prov.setdefault(j.get('province') or '??', []).append(j)
    order = sorted(by_prov, key=lambda p: (-len(by_prov[p]), p))
    lines.append(' · '.join(f'[{PROVINCES.get(p, "Various locations")} ({len(by_prov[p])})](#{_anchor(PROVINCES.get(p, "Various locations"))})'
                            for p in order))
    for p in order:
        lines += ['', f'## {PROVINCES.get(p, "Various locations")}', ''] + _table(_newest(by_prov[p]))
    return '\n'.join(lines) + '\n'


def _anchor(text: str) -> str:
    return re.sub(r'[^a-z0-9 -]', '', text.lower()).replace(' ', '-')


def readme_section(all_fields, jobs: list[dict], today: date) -> str:
    by_field = {f.slug: [j for j in jobs if f.slug in j['fields']] for f in all_fields}
    provinces = Counter(j.get('province') or '??' for j in jobs)
    lines = [START, '', f'**{len(jobs)} open postings** · updated {today.isoformat()}', '',
             '| Field | Open jobs | Full list |', '| --- | --- | --- |']
    for f in all_fields:
        lines.append(f'| {f.name} | {len(by_field[f.slug])} | [jobs/{f.slug}.md](jobs/{f.slug}.md) |')
    lines += ['', 'By province: ' + ' · '.join(f'{PROVINCES.get(p, "Various locations")} {n}' for p, n in provinces.most_common())]
    lines += ['', 'In Edmonton? See [jobs at Edmonton Research Park companies](jobs/edmonton-research-park.md), '
              'with links to every company\'s careers page.',
              '', 'Working from home? See [remote jobs open to people in Canada](jobs/remote.md), '
              'including US employers that hire here.']
    for f in all_fields:
        lines += ['', f'### {f.name}', ''] + _table(_newest(by_field[f.slug])[:README_ROWS])
        lines += ['', f'[All {len(by_field[f.slug])} {f.name.lower()} jobs →](jobs/{f.slug}.md)']
    lines += ['', END]
    return '\n'.join(lines)


def research_park_page(jobs: list[dict], today: date) -> str:
    """Open jobs at Edmonton Research Park employers, plus every company's careers page."""
    companies = tomllib.loads((CONFIG / 'research_park.toml').read_text(encoding='utf-8'))['company']
    mine, seen = [], set()
    for c in companies:
        pattern = re.compile(c['match'], re.I)
        for j in jobs:
            if j['id'] in seen or not pattern.search(j.get('employer') or ''):
                continue
            if c.get('edmonton_only') and (j.get('city') or '').lower() != 'edmonton':
                continue
            seen.add(j['id'])
            mine.append(j)
    lines = ['# Edmonton Research Park jobs', '',
             f'Updated {today.isoformat()}. [Back to all fields](../README.md)', '',
             'The [Edmonton Research Park](https://edmontonresearchpark.com/) in south Edmonton has more than 50 '
             'science and technology companies. This page lists the open science and engineering jobs this project '
             'found at them. Most of these companies are small and post jobs only on their own website, so check '
             'their careers pages below too.', '',
             f'## Open jobs ({len(mine)})', '']
    lines += _table(_newest(mine)) if mine else ['None found today. Check the careers pages below.']
    lines += ['', '## Companies in the park', '', '| Company | Careers page |', '|---|---|']
    for c in sorted(companies, key=lambda c: c['name'].lower()):
        careers = f"[Careers]({c['careers']})" if c.get('careers') else f"[Website]({c['website']})"
        lines.append(f"| [{_cell(c['name'])}]({c['website']}) | {careers} |")
    lines += ['', 'Company list from the park\'s own '
              '[directory](https://edmontonresearchpark.com/our-community/companies/). '
              'To add or fix a company, edit [`config/research_park.toml`](../config/research_park.toml).']
    return '\n'.join(lines) + '\n'


def remote_page(jobs: list[dict], today: date) -> str:
    """Remote jobs open to people in Canada, with US employers on their own."""
    emps = tomllib.loads((CONFIG / 'employers.toml').read_text(encoding='utf-8'))['employer']
    us = {e['name'] for e in emps if e.get('us')}
    remote = [j for j in jobs if j.get('work_location') == 'remote']
    groups = (('US employers hiring in Canada', [j for j in remote if j.get('source') in us]),
              ('Other employers', [j for j in remote if j.get('source') not in us]))
    lines = ['# Remote jobs open to people in Canada', '',
             f'{len(remote)} open postings, updated {today.isoformat()}. [Back to all fields](../README.md)', '',
             'Each posting lists Canada, or a place in Canada, as a location. Some are limited to certain '
             'provinces, so check the posting before you apply.']
    for title, group in groups:
        lines += ['', f'## {title} ({len(group)})', '']
        lines += _table(_newest(group)) if group else ['None found today.']
    lines += ['', 'US employers checked: ' + ', '.join(sorted(us)) + '. '
              'To add one, edit [`config/employers.toml`](../config/employers.toml).']
    return '\n'.join(lines) + '\n'


def render_all(jobs: list[dict], today: date) -> None:
    all_fields = fields()[0]
    JOBS_DIR.mkdir(exist_ok=True)
    for f in all_fields:
        mine = [j for j in jobs if f.slug in j['fields']]
        (JOBS_DIR / f'{f.slug}.md').write_text(field_page(f, mine, today), encoding='utf-8')
    (JOBS_DIR / 'edmonton-research-park.md').write_text(research_park_page(jobs, today), encoding='utf-8')
    (JOBS_DIR / 'remote.md').write_text(remote_page(jobs, today), encoding='utf-8')
    text = README.read_text(encoding='utf-8') if README.exists() else f'{START}\n{END}\n'
    section = readme_section(all_fields, jobs, today)
    if START in text and END in text:
        text = text[:text.index(START)] + section + text[text.index(END) + len(END):]
    else:
        text = text.rstrip() + '\n\n' + section + '\n'
    README.write_text(text, encoding='utf-8')
