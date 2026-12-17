"""Daily update: search every source, classify, fetch new postings' details,
drop closed ones, and write data/ and the README tables.

    python -m stemjobs.update                 # full run (what the GitHub Action does)
    python -m stemjobs.update --max-details 20 --keywords 2   # quick local test
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import jobbank
from .classify import annual_salary, classify, hours_midpoint, tag_skills
from .config import ROOT, fields
from .render import render_all

DATA = ROOT / 'data'
JOBS_JSON = DATA / 'jobs.json'
JOBS_CSV = DATA / 'jobs.csv'
STALE_AFTER_DAYS = 3        # not seen in any search for this long -> assume closed
MAX_AGE_DAYS = 60           # never keep a posting older than this
DESCRIPTION_LIMIT = 6000


def load() -> dict[str, dict]:
    if not JOBS_JSON.exists():
        return {}
    return {j['id']: j for j in json.loads(JOBS_JSON.read_text(encoding='utf-8'))['jobs']}


def save(jobs: dict[str, dict], today: date) -> None:
    DATA.mkdir(exist_ok=True)
    ordered = sorted(jobs.values(), key=lambda j: (j.get('posted') or '', j['id']), reverse=True)
    payload = {'updated': today.isoformat(), 'count': len(ordered),
               'fields': {f.slug: f.name for f in fields()[0]}, 'jobs': ordered}
    JOBS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    columns = ['id', 'title', 'employer', 'city', 'province', 'work_location', 'fields', 'salary_text',
               'annual_salary_min', 'posted', 'expires', 'skills', 'url']
    with JOBS_CSV.open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, columns, extrasaction='ignore')
        w.writeheader()
        for j in ordered:
            w.writerow({**j, 'fields': ';'.join(j['fields']), 'skills': ';'.join(j.get('skills', []))})


def collect(keyword_limit: int | None, max_pages: int, log) -> tuple[dict[str, dict], bool]:
    """Run every keyword search. Returns the STEM postings found and whether all searches worked."""
    found: dict[str, dict] = {}
    complete = True
    keywords = sorted({k for f in fields()[0] for k in f.keywords})
    if keyword_limit:
        keywords = keywords[:keyword_limit]
    for i, kw in enumerate(keywords, 1):
        try:
            results = jobbank.search(kw, max_pages=max_pages)
        except Exception as err:  # keep going; one failed search must not stop the run
            complete = False
            log(f'  ! search "{kw}" failed: {err}')
            continue
        kept = 0
        for job in results:
            slugs = classify(job['title'])
            if slugs and job['id'] not in found:
                job['fields'] = slugs
                found[job['id']] = job
                kept += 1
        log(f'  [{i}/{len(keywords)}] {kw}: {len(results)} results, {kept} new STEM postings')
    return found, complete


def run(max_details: int, keyword_limit: int | None, max_pages: int, today: date | None = None) -> int:
    today = today or date.today()
    log = lambda msg: print(msg, flush=True)
    jobs = load()
    log(f'Loaded {len(jobs)} existing postings')

    found, complete = collect(keyword_limit, max_pages, log)
    for jid, job in found.items():
        if jid in jobs:
            jobs[jid].update(last_seen=today.isoformat(), fields=job['fields'])
        else:
            jobs[jid] = {**job, 'first_seen': today.isoformat(), 'last_seen': today.isoformat()}

    # Details for postings that don't have them yet, newest first.
    pending = [j for j in jobs.values() if 'description' not in j]
    pending.sort(key=lambda j: j.get('posted') or '', reverse=True)
    for n, job in enumerate(pending[:max_details], 1):
        try:
            d = jobbank.details(job)
        except Exception as err:
            log(f'  ! details {job["id"]} failed: {err}')
            continue
        desc = (d.pop('description') or '')[:DESCRIPTION_LIMIT]
        job.update({k: v for k, v in d.items() if v is not None})
        job['description'] = desc
        job['skills'] = tag_skills(f"{job['title']}. {desc}")
        job['annual_salary_min'] = annual_salary(job.get('salary_min'), job.get('salary_unit'),
                                                 hours_midpoint(job.get('hours')))
        if n % 25 == 0:
            log(f'  details {n}/{min(len(pending), max_details)}')
    log(f'Fetched details for {min(len(pending), max_details)} of {len(pending)} pending postings')

    # Drop closed postings. Only trust "not seen lately" when every search worked.
    before = len(jobs)
    cutoff_seen = (today - timedelta(days=STALE_AFTER_DAYS)).isoformat()
    cutoff_age = (today - timedelta(days=MAX_AGE_DAYS)).isoformat()
    for jid in list(jobs):
        j = jobs[jid]
        expired = j.get('expires') and j['expires'] < today.isoformat()
        too_old = (j.get('posted') or j['first_seen']) < cutoff_age
        unseen = complete and j['last_seen'] < cutoff_seen
        if expired or too_old or unseen:
            del jobs[jid]
    log(f'Removed {before - len(jobs)} closed postings; {len(jobs)} open')

    save(jobs, today)
    render_all(list(jobs.values()), today)
    # A partial run still publishes what it found; only a run where nothing worked fails.
    return 0 if found or complete else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--max-details', type=int, default=500, help='posting pages to fetch this run (5 s each)')
    ap.add_argument('--keywords', type=int, default=None, help='only run the first N searches (for testing)')
    ap.add_argument('--max-pages', type=int, default=20, help='result pages per search (25 postings each)')
    args = ap.parse_args(argv)
    return run(args.max_details, args.keywords, args.max_pages)


if __name__ == '__main__':
    sys.exit(main())
