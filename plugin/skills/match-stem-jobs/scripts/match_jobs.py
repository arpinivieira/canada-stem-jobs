#!/usr/bin/env python3
"""Shortlist Canadian STEM jobs for a resume.

Reads the job list (a local clone's data/jobs.json, or the latest copy from
GitHub), filters it by place, remote work and salary, and scores each job by
how many of the person's skills and target roles it mentions. Prints the best
matches as text, or as JSON with full descriptions for an AI to read.

The resume is only read from disk here. Nothing about it is sent anywhere:
the only network request is a plain download of the public job list.

    python match_jobs.py --resume resume.txt --province AB --remote --min-salary 60000
    python match_jobs.py --skills "XRD, HPLC, Python, GMP" --roles "chemist, QC analyst" --json --top 40

Needs Python 3.11+. Reads .txt, .md and .docx resumes; for a PDF, save it as
text first (or let your AI read it and pass --skills / --roles).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

REPO = os.environ.get('STEM_JOBS_REPO', 'arpinivieira/canada-stem-jobs')
RAW = f'https://raw.githubusercontent.com/{REPO}/main/'
HERE = Path(__file__).resolve()


def find_local(name: str) -> Path | None:
    """data/jobs.json or config/skills.toml in a clone this script sits inside."""
    for parent in HERE.parents:
        # Only a real clone of this repo: it has both the data and the config.
        if (parent / 'data' / 'jobs.json').exists() and (parent / 'config' / 'skills.toml').exists():
            return parent / name
    return None


def load_text(name: str, override: Path | None = None) -> str:
    if override:
        return override.read_text(encoding='utf-8')
    local = find_local(name)
    if local and not os.environ.get('STEM_JOBS_REMOTE'):
        return local.read_text(encoding='utf-8')
    try:
        with urllib.request.urlopen(RAW + name, timeout=60) as resp:
            return resp.read().decode('utf-8')
    except OSError as err:
        sys.exit(f'Could not download {RAW + name} ({err}). If this runs without internet access, download '
                 f'data/jobs.json and config/skills.toml from https://github.com/{REPO} and pass them with '
                 f'--jobs-file and --skills-file.')


def read_resume(path: Path) -> str:
    if path.suffix.lower() == '.docx':
        with zipfile.ZipFile(path) as z:
            xml = z.read('word/document.xml').decode('utf-8', errors='replace')
        return re.sub(r'<[^>]+>', ' ', xml.replace('</w:p>', '\n'))
    if path.suffix.lower() == '.pdf':
        try:
            from pypdf import PdfReader  # optional
        except ImportError:
            sys.exit('This script cannot read PDFs without the pypdf package. Save the resume as .txt or .docx, '
                     'or pass --skills and --roles instead.')
        return '\n'.join(page.extract_text() or '' for page in PdfReader(path).pages)
    return path.read_text(encoding='utf-8', errors='replace')


# Specific skills say more about fit than general ones like "training".
GROUP_WEIGHT = {'techniques': 2.0, 'software': 1.5, 'quality_and_regulatory': 1.5, 'professional': 0.5}


def skill_patterns(toml_text: str) -> tuple[dict[str, re.Pattern], dict[str, float]]:
    out, weight = {}, {}
    for group, entries in tomllib.loads(toml_text).items():
        for label, patterns in entries.items():
            out[label] = re.compile(r'(?<![\w-])(?:' + '|'.join(patterns) + r')(?![\w-])', re.IGNORECASE)
            weight[label] = GROUP_WEIGHT.get(group, 1.0)
    return out, weight


def split_terms(value: str | None) -> list[str]:
    return [t.strip() for t in re.split(r'[,;\n]', value or '') if t.strip()]


def term_pattern(term: str) -> re.Pattern:
    return re.compile(r'(?<![\w-])' + re.escape(term) + r'(?![\w-])', re.IGNORECASE)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--resume', type=Path, help='resume file (.txt, .md, .docx; .pdf needs pypdf)')
    ap.add_argument('--skills', help='extra skills to look for, comma-separated (techniques, tools, domains)')
    ap.add_argument('--roles', help='target job titles or title words, comma-separated')
    ap.add_argument('--province', action='append', default=[], help='two-letter province, repeatable (AB, ON, ...)')
    ap.add_argument('--city', action='append', default=[], help='keep only these cities (repeatable)')
    ap.add_argument('--remote', action='store_true', help='also keep remote jobs anywhere in Canada')
    ap.add_argument('--min-salary', type=int, help='drop jobs whose posted annual salary is below this (CAD)')
    ap.add_argument('--field', action='append', default=[], help='limit to these field slugs (repeatable)')
    ap.add_argument('--exclude', help='drop jobs whose title or description mentions any of these, comma-separated')
    ap.add_argument('--exclude-city', action='append', default=[], help='drop jobs in these cities (repeatable)')
    ap.add_argument('--top', type=int, default=25)
    ap.add_argument('--jobs-file', type=Path, help='a downloaded data/jobs.json, for use without internet access')
    ap.add_argument('--skills-file', type=Path, help='a downloaded config/skills.toml, for use without internet access')
    ap.add_argument('--json', action='store_true', help='print JSON with descriptions, for an AI to read')
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')  # Windows consoles default to a narrower code page

    data = json.loads(load_text('data/jobs.json', args.jobs_file))
    patterns, weight = skill_patterns(load_text('config/skills.toml', args.skills_file))

    resume = read_resume(args.resume) if args.resume else ''
    # Skills typed with --skills count as the person's skills too, so jobs asking for them aren't marked missing.
    have = {label for label, p in patterns.items() if p.search(resume + '\n' + (args.skills or '').replace(',', '\n'))}
    extra = [term_pattern(t) for t in split_terms(args.skills)]
    extra_names = split_terms(args.skills)
    roles = [term_pattern(t) for t in split_terms(args.roles)]
    excludes = [term_pattern(t) for t in split_terms(args.exclude)]
    provinces = {p.upper() for p in args.province}
    cities = {c.lower() for c in args.city}
    bad_cities = {c.lower() for c in args.exclude_city}

    if not (have or extra or roles):
        sys.exit('Nothing to match on: give --resume, --skills or --roles.')

    results = []
    for job in data['jobs']:
        city = (job.get('city') or '').lower()
        remote = job.get('work_location') == 'remote'
        in_place = (not provinces or job.get('province') in provinces) and (not cities or city in cities)
        if not (in_place or (args.remote and remote)):
            continue
        if city in bad_cities:
            continue
        if args.field and not set(args.field) & set(job.get('fields', [])):
            continue
        annual = job.get('annual_salary_min')
        if args.min_salary and annual and annual < args.min_salary:
            continue
        text = f"{job['title']}\n{job.get('description') or ''}"
        if any(p.search(text) for p in excludes):
            continue

        job_skills = set(job.get('skills') or [])
        matched = sorted(have & job_skills)
        missing = sorted(job_skills - have)
        matched_extra = [n for n, p in zip(extra_names, extra) if p.search(text)]
        role_hit = any(p.search(job['title']) for p in roles)
        if not (role_hit or matched or matched_extra):
            continue
        # A gap lowers the rank a little but never hides a job whose title or skills match.
        penalty = min(0.25 * sum(weight.get(m, 1.0) for m in missing), 3.0)
        score = 5 * role_hit + sum(weight.get(m, 1.0) for m in matched) + 1.5 * len(matched_extra) - penalty
        results.append({'score': round(score, 2), 'role_match': role_hit, 'matched_skills': matched + matched_extra,
                        'missing_skills': missing, **job})

    results.sort(key=lambda r: (r['score'], r.get('posted') or ''), reverse=True)
    top = results[:args.top]

    if args.json:
        print(json.dumps({'jobs_updated': data.get('updated'), 'resume_skills': sorted(have),
                          'considered': len(results), 'matches': top}, ensure_ascii=False, indent=1))
        return 0

    print(f"Job list updated {data.get('updated')}. Resume skills found: {', '.join(sorted(have)) or '(none)'}")
    print(f'{len(results)} jobs matched something; best {len(top)}:\n')
    for r in top:
        where = ', '.join(x for x in (r.get('city'), r.get('province')) if x)
        if r.get('work_location') and r['work_location'] != 'on-site':
            where += f" ({r['work_location']})"
        pay = f"~${r['annual_salary_min'] / 1000:.0f}k" if r.get('annual_salary_min') else (r.get('salary_text') or 'salary not posted')
        print(f"[{r['score']:>5}] {r['title']} | {r.get('employer') or '?'} | {where} | {pay}")
        print(f"        matched: {', '.join(r['matched_skills']) or '-'}")
        if r['missing_skills']:
            print(f"        also asks for: {', '.join(r['missing_skills'])}")
        print(f"        {r['url']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
