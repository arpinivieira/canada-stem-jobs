"""Job Bank Canada (jobbank.gc.ca), the federal government's public job board.

Two steps, both public and needing no account:

1. Search: the Atom feed at /jobsearch/feed/jobSearchRSSfeed returns 100
   postings a page for a keyword, newest first. Each entry already carries the
   title, employer, city/province and posted salary.
2. Details: each posting page marks its fields with schema.org attributes
   (property="minValue", property="validThrough", ...), plus a hidden
   property="description" block with the full duties and requirements.

Job Bank's robots.txt asks for 5 seconds between requests; every request here
waits for it.
"""
from __future__ import annotations

import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FEED_URL = 'https://www.jobbank.gc.ca/jobsearch/feed/jobSearchRSSfeed'
POSTING_URL = 'https://www.jobbank.gc.ca/jobsearch/jobposting/{id}'
CRAWL_DELAY = 5.0
PAGE_SIZE = 100
USER_AGENT = 'canada-stem-jobs/1.0 (public job list; +https://github.com/)'
ATOM = '{http://www.w3.org/2005/Atom}'

_last_request = 0.0


def fetch(url: str, *, delay: float = CRAWL_DELAY) -> str:
    """GET a page, honouring the crawl delay and retrying transient errors."""
    global _last_request
    for attempt in range(3):
        wait = _last_request + delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        try:
            with urlopen(Request(url, headers={'User-Agent': USER_AGENT}), timeout=60) as resp:
                return resp.read().decode('utf-8', errors='replace')
        except HTTPError as err:
            if err.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(10 * (attempt + 1))
    raise RuntimeError('unreachable')


def _summary_field(summary: str, label: str) -> str | None:
    m = re.search(rf'<strong>{label}:</strong>\s*(.*?)(?:<br\s*/?>|$)', summary, re.S)
    return html.unescape(re.sub(r'\s+', ' ', m.group(1))).strip() if m else None


def parse_feed(xml: str) -> list[dict]:
    root = ET.fromstring(xml)
    jobs = []
    for entry in root.findall(f'{ATOM}entry'):
        link = entry.find(f"{ATOM}link[@rel='alternate']")
        href = link.get('href', '') if link is not None else ''
        m = re.search(r'/jobposting/(\d+)', href)
        if not m:
            continue
        summary = entry.findtext(f'{ATOM}summary') or ''
        location = _summary_field(summary, 'Location') or ''
        loc = re.match(r'(.*?)\s*\((\w{2})\)', location)
        jobs.append({
            'id': f'jobbank-{m.group(1)}',
            'source': 'Job Bank',
            'url': POSTING_URL.format(id=m.group(1)),
            'title': html.unescape((entry.findtext(f'{ATOM}title') or '').strip()),
            'employer': _summary_field(summary, 'Employer'),
            'city': loc.group(1).strip() if loc else location or None,
            'province': loc.group(2) if loc else None,
            'salary_text': _summary_field(summary, 'Salary'),
            'posted': (entry.findtext(f'{ATOM}updated') or '')[:10] or None,
        })
    return jobs


def search_feed(keyword: str, max_pages: int = 5) -> list[dict]:
    """Postings from the Atom feed. It only covers the last two or three days of
    new postings, so it suits a quick check, not a full listing."""
    found: list[dict] = []
    for page in range(1, max_pages + 1):
        url = FEED_URL + '?' + urlencode({'searchstring': keyword, 'locationstring': '', 'page': page})
        batch = parse_feed(fetch(url))
        found.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
    return found


def _text(fragment: str) -> str:
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment))).strip()


def parse_results(page: str) -> list[dict]:
    """Postings on one page of the regular search results (25 a page)."""
    jobs = []
    for m in re.finditer(r'<article id="article-(\d+)".*?</article>', page, re.S):
        art = m.group(0)
        pid = m.group(1)

        def li(cls: str) -> str | None:
            x = re.search(rf'<li class="{cls}">(.*?)</li>', art, re.S)
            return _text(x.group(1)) if x else None

        title = re.search(r'<span class="noctitle">(.*?)</span>', art, re.S)
        telework = re.search(r'<span class="telework">(.*?)</span>', art, re.S)
        location = re.sub(r'^Location\s*', '', li('location') or '')
        loc = re.match(r'(.*?)\s*\((\w{2})\)', location)
        posted = None
        if (d := li('date')):
            try:
                posted = datetime.strptime(d, '%B %d, %Y').date().isoformat()
            except ValueError:
                pass
        work = _text(telework.group(1)).lower() if telework else None
        jobs.append({
            'id': f'jobbank-{pid}',
            'source': 'Job Bank',
            'url': POSTING_URL.format(id=pid),
            'title': _text(title.group(1)) if title else '',
            'employer': li('business'),
            'city': loc.group(1).strip() if loc else location or None,
            'province': loc.group(2) if loc else None,
            'salary_text': re.sub(r'^Salary\s*', '', li('salary') or '') or None,
            'posted': posted,
            'work_location': {'on site': 'on-site'}.get(work, work),
        })
    return jobs


SEARCH_URL = 'https://www.jobbank.gc.ca/jobsearch/jobsearch'
RESULTS_PER_PAGE = 25


def search(keyword: str, max_pages: int = 20) -> list[dict]:
    """Every open posting for one keyword, newest first, up to max_pages pages of 25."""
    found: list[dict] = []
    for page in range(1, max_pages + 1):
        params = {'searchstring': keyword, 'sort': 'D', 'page': page}
        batch = parse_results(fetch(SEARCH_URL + '?' + urlencode(params)))
        found.extend(batch)
        if len(batch) < RESULTS_PER_PAGE:
            break
    return found


def _prop(page: str, name: str) -> str | None:
    """Text (or content="") of the first element with property="name"."""
    m = re.search(rf'<(\w+)[^>]*\bproperty=["\']{name}["\'][^>]*>', page)
    if not m:
        return None
    tag = m.group(0)
    content = re.search(r'\bcontent="([^"]*)"', tag)
    if content and content.group(1):
        return html.unescape(content.group(1)).strip()
    # Take the text up to the element's closing tag (good enough for flat spans/paragraphs).
    rest = page[m.end():]
    end = rest.find(f'</{m.group(1)}>')
    text = re.sub(r'<[^>]+>', ' ', rest[:end if end >= 0 else 2000])
    return re.sub(r'\s+', ' ', html.unescape(text)).strip() or None


def _work_location(page: str) -> str | None:
    m = re.search(r'<span class="wb-inv">Work location</span>\s*<span>([^<]+)</span>', page)
    if not m:
        return None
    raw = m.group(1).strip().lower()
    if 'remote' in raw:
        return 'remote'
    if 'hybrid' in raw:
        return 'hybrid'
    if 'on site' in raw or 'on-site' in raw:
        return 'on-site'
    if 'road' in raw:
        return 'on the road'
    return raw


def parse_posting(page: str) -> dict:
    def num(value: str | None) -> float | None:
        try:
            return float(value.replace(',', '')) if value else None
        except ValueError:
            return None

    expires = _prop(page, 'validThrough')
    if expires and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', expires):
        expires = None
    posted = _prop(page, 'datePosted') or ''
    posted_date = None
    m = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})', posted)
    if m:
        try:
            posted_date = datetime.strptime(m.group(1), '%B %d, %Y').date().isoformat()
        except ValueError:
            pass
    terms = _prop(page, 'employmentType')
    return {
        'salary_min': num(_prop(page, 'minValue')),
        'salary_max': num(_prop(page, 'maxValue')),
        'salary_unit': _prop(page, 'unitText'),
        'hours': _prop(page, 'workHours'),
        'employment_terms': terms,
        'work_location': _work_location(page),
        'expires': expires,
        'posted': posted_date,
        'description': _prop(page, 'description'),
    }


def details(job: dict) -> dict:
    return parse_posting(fetch(job['url']))
