"""Employer career sites: Workday and SAP SuccessFactors boards.

Many science employers post only on their own career site, not on Job Bank.
The employers are listed in config/employers.toml; each one names the system
its career site runs on, and this module reads that system's public job list.

* Workday ("<tenant>.wdN.myworkdayjobs.com/<site>"): the same public JSON the
  career site itself loads. Filtered to postings in Canada.
* SuccessFactors ("career site builder" pages with /search/ and /job/ paths):
  the server-rendered search pages. Their robots.txt rules out /services/
  (the RSS feed), so only /search/ and /job/ pages are read.

Every request waits a polite delay, and each site's robots.txt rules are kept.
"""
from __future__ import annotations

import html
import json
import re
import time
import tomllib
from datetime import date, datetime, timedelta
from urllib.parse import urlencode, urljoin
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .classify import PROVINCES
from .config import CONFIG

USER_AGENT = 'canada-stem-jobs/1.0 (public job list; +https://github.com/arpinivieira/canada-stem-jobs)'
DELAY = 3.0
# Workday counts requests from one address across every employer it hosts, so all
# its sites share one, slower, queue.
SHARED_DELAY = {'myworkdayjobs.com': 6.0, 'myworkdaysite.com': 6.0}
_last: dict[str, float] = {}

PROVINCE_NAMES = {v.lower(): k for k, v in PROVINCES.items()}


def employers() -> list[dict]:
    return tomllib.loads((CONFIG / 'employers.toml').read_text(encoding='utf-8'))['employer']


def _request(url: str, data: dict | None = None,
             accept: str = 'application/json, text/html, */*;q=0.8') -> str:
    host = url.split('/')[2]
    delay = DELAY
    for domain, seconds in SHARED_DELAY.items():
        if host.endswith(domain):
            host, delay = domain, seconds
    wait = _last.get(host, 0) + delay - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    headers = {'User-Agent': USER_AGENT, 'Accept': accept}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers['Content-Type'] = 'application/json'
    for attempt in range(3):
        _last[host] = time.monotonic()
        try:
            with urlopen(Request(url, data=body, headers=headers), timeout=60) as resp:
                return resp.read().decode('utf-8', errors='replace')
        except HTTPError as err:
            if err.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            retry = err.headers.get('Retry-After', '')
            time.sleep(int(retry) if retry.isdigit() and int(retry) <= 120 else 30 * (attempt + 1))
        except (TimeoutError, ConnectionError, OSError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError('unreachable')


def _text(fragment: str | None) -> str:
    if not fragment:
        return ''
    fragment = re.sub(r'<(br|/p|/li|/h\d)[^>]*>', '\n', fragment)
    text = html.unescape(re.sub(r'<[^>]+>', ' ', fragment))
    return re.sub(r'[ \t]+', ' ', re.sub(r'\n\s*\n+', '\n', text)).strip()


def parse_place(text: str | None) -> tuple[str | None, str | None]:
    """'Fort Saskatchewan (AB, CAN)', 'Calgary, Alberta, Canada', 'Edmonton, AB' -> (city, 'AB')."""
    if not text:
        return None, None
    if text.strip().upper() in PROVINCES:  # just a province, such as 'AB'
        return None, text.strip().upper()
    text = re.sub(r'^\s*Canada\s*-\s*', '', text)  # 'Canada - Edmonton, AB'
    if re.search(r'\bremote\b', text, re.I):  # 'Canada-Ontario-Remote', 'Remote - Canada': no city
        lower = text.lower()
        return None, next((code for name, code in PROVINCE_NAMES.items() if name in lower), None)
    text = re.sub(r',\s*QB\b', ', QC', text)  # a common typo for Quebec
    m = re.match(r'\s*CA-([A-Z]{2})-(.+)', text)  # 'CA-AB-Calgary'
    if m and m.group(1) in PROVINCES:
        return m.group(2).strip(), m.group(1)
    m = re.search(r'^\s*(.+?),\s*([A-Z]{2}),\s*CAN\b', text)  # 'Fort McMurray (Base Plant), AB, CAN'
    if m and m.group(2) in PROVINCES:
        return m.group(1).strip(), m.group(2)
    m = re.search(r'^\s*([^,(]+?)\s*[,(]\s*([A-Z]{2})\b', text)
    if m and m.group(2) in PROVINCES:
        return m.group(1).strip(), m.group(2)
    lower = text.lower()
    for name, code in PROVINCE_NAMES.items():
        if name in lower:
            city = re.split(r'[,(]', text)[0].strip()
            return (city if city.lower() != name else None), code
    return text.strip() or None, None


def _remote(text: str | None) -> str | None:
    t = (text or '').lower()
    if 'remote' in t or 'home' in t:
        return 'remote'
    if 'hybrid' in t:
        return 'hybrid'
    if 'onsite' in t or 'on-site' in t or 'on site' in t:
        return 'on-site'
    return None


def _posted_ago(text: str | None, today: date) -> str | None:
    """Workday's 'Posted 15 Days Ago' / 'Posted Today' / 'Posted 30+ Days Ago'."""
    t = (text or '').lower()
    if 'today' in t:
        return today.isoformat()
    if 'yesterday' in t:
        return (today - timedelta(days=1)).isoformat()
    m = re.search(r'(\d+)\+?\s*day', t)
    return (today - timedelta(days=int(m.group(1)))).isoformat() if m else None


# --- Workday -------------------------------------------------------------

def workday_jobs(emp: dict, today: date) -> list[dict]:
    tenant, wd, site = emp['tenant'], emp['instance'], emp['site']
    host = f'https://{tenant}.{wd}.myworkdayjobs.com'
    api = f'{host}/wday/cxs/{tenant}/{site}'
    first = json.loads(_request(api + '/jobs', {'appliedFacets': {}, 'limit': 1, 'offset': 0, 'searchText': ''}))
    facets = _canada_facet(first.get('facets', []))
    jobs, offset = [], 0
    while True:
        page = json.loads(_request(api + '/jobs', {'appliedFacets': facets, 'limit': 20, 'offset': offset,
                                                    'searchText': ''}))
        posts = page.get('jobPostings', [])
        for p in posts:
            path = p.get('externalPath', '')
            where = p.get('locationsText') or ''
            city, prov = parse_place(where)
            # Without a country filter, keep only postings that look Canadian
            # (multi-location ones are settled when their details are read).
            if not facets and not prov and 'canada' not in where.lower() and 'location' not in where.lower():
                continue
            jobs.append({
                'id': f"{emp['slug']}-{path.rsplit('_', 1)[-1]}",
                'source': emp['name'],
                'url': f'{host}/{site}{path}',
                'api_url': api + path,
                'title': p.get('title', ''),
                'employer': emp['name'],
                'city': city,
                'province': prov,
                'posted': _posted_ago(p.get('postedOn'), today),
            })
        offset += len(posts)
        if not posts or offset >= page.get('total', 0):
            break
    return jobs


def _canada_facet(facets: list[dict]) -> dict:
    """Find the 'Canada' value of a country facet, however deeply Workday nests it."""
    for facet in facets:
        param = facet.get('facetParameter', '')
        for value in facet.get('values', []):
            if value.get('descriptor') == 'Canada' and 'country' in param.lower():
                return {param: [value['id']]}
        found = _canada_facet(facet.get('values', []))
        if found:
            return found
    return {}


def workday_details(job: dict) -> dict:
    info = json.loads(_request(job['api_url'])).get('jobPostingInfo', {})
    desc = _text(info.get('jobDescription'))
    places = [info.get('location') or '', *(info.get('additionalLocations') or [])]
    # Postings open in several countries: show the Canadian place, not the first one.
    place = next((p for p in places if 'canada' in p.lower() or parse_place(p)[1]), places[0])
    city, prov = parse_place(place)
    out = {
        'description': desc,
        'work_location': _remote(info.get('remoteType')) or ('remote' if 'remote' in place.lower() else None),
        'expires': info.get('endDate'),
        'posted': info.get('startDate'),
        'employment_terms': info.get('timeType'),
    }
    if prov:
        out.update(city=city, province=prov)
    out.update(salary_from_text(desc))
    return out


# --- SuccessFactors ------------------------------------------------------

def successfactors_jobs(emp: dict, today: date) -> list[dict]:
    base = emp['url'].rstrip('/')
    jobs, start = [], 0
    while True:
        params = {'q': '', 'startrow': start}
        if emp.get('location'):
            params['locationsearch'] = emp['location']
        page = _request(f'{base}/search/?' + urlencode(params))
        rows = re.findall(r'<tr class="data-row.*?</tr>', page, re.S)
        for row in rows:
            link = re.search(r'<a href="([^"]+)" class="jobTitle-link">(.*?)</a>', row, re.S)
            if not link:
                continue
            loc = re.search(r'<span class="jobLocation">(.*?)</span>', row, re.S)
            when = re.search(r'<span class="jobDate">(.*?)</span>', row, re.S)
            jid = re.search(r'/(\d+)/?$', link.group(1))
            city, prov = parse_place(_text(loc.group(1)) if loc else None)
            posted = None
            if when:
                try:
                    posted = datetime.strptime(_text(when.group(1)), '%b %d, %Y').date().isoformat()
                except ValueError:
                    pass
            jobs.append({
                'id': f"{emp['slug']}-{jid.group(1) if jid else link.group(1)}",
                'source': emp['name'],
                'url': urljoin(base + '/', link.group(1)),
                'title': _text(link.group(2)),
                'employer': emp['name'],
                'city': re.sub(r'\s*\(.*$', '', city or '') or None,
                'province': prov,
                'posted': posted,
            })
        total = re.search(r'Results <b>[\d,]+ – [\d,]+</b> of <b>([\d,]+)', page)
        start += len(rows)
        if not rows or not total or start >= int(total.group(1).replace(',', '')):
            break
    return jobs


def _sf_date(value: str | None) -> str | None:
    """'Tue Dec 15 00:00:00 UTC 2026' -> '2026-12-15'"""
    if not value:
        return None
    try:
        return datetime.strptime(value, '%a %b %d %H:%M:%S %Z %Y').date().isoformat()
    except ValueError:
        return None


def successfactors_details(job: dict) -> dict:
    page = _request(job['url'])
    meta = lambda name: (re.search(rf'<meta itemprop="{name}" content="([^"]*)"', page) or [None, None])[1]
    start = page.find('itemprop="description"')
    text = ''
    if start >= 0:
        body = page[page.find('>', start) + 1:][:40000]
        cut = min((i for i in (body.find('How To Apply'), body.find('</span>\n</div>')) if i > 0), default=len(body))
        text = _text(body[:cut])
    out = {'description': text, 'posted': _sf_date(meta('datePosted')), 'expires': _sf_date(meta('validThrough')),
           'work_location': _remote(text[:2000]) if re.search(r'\b(remote|hybrid)\b', text[:2000], re.I) else None}
    out.update(salary_from_text(text))
    return out


# --- SmartRecruiters (public postings API) --------------------------------

SR_API = 'https://api.smartrecruiters.com/v1/companies'


def smartrecruiters_jobs(emp: dict, today: date) -> list[dict]:
    company = emp['company']
    jobs, offset = [], 0
    while True:
        page = json.loads(_request(f'{SR_API}/{company}/postings?' + urlencode({'limit': 100, 'offset': offset})))
        posts = page.get('content', [])
        for p in posts:
            loc = p.get('location') or {}
            if (loc.get('country') or '').lower() != 'ca':
                continue
            city, prov = parse_place(f"{loc.get('city') or ''}, {loc.get('region') or ''}")
            jobs.append({
                'id': f"{emp['slug']}-{p['id']}",
                'source': emp['name'],
                'url': f"https://jobs.smartrecruiters.com/{company}/{p['id']}",
                'api_url': p.get('ref') or f"{SR_API}/{company}/postings/{p['id']}",
                'title': p.get('name', ''),
                'employer': emp['name'],
                'city': city or loc.get('city'),
                'province': prov,
                'posted': (p.get('releasedDate') or '')[:10] or None,
                'work_location': 'remote' if loc.get('remote') else 'hybrid' if loc.get('hybrid') else None,
            })
        offset += len(posts)
        if not posts or offset >= page.get('totalFound', 0):
            break
    return jobs


def smartrecruiters_details(job: dict) -> dict:
    info = json.loads(_request(job['api_url']))
    sections = ((info.get('jobAd') or {}).get('sections') or {})
    desc = _text(' '.join((sections.get(k) or {}).get('text', '') for k in
                          ('jobDescription', 'qualifications', 'additionalInformation')))
    out = {'description': desc, 'employment_terms': (info.get('typeOfEmployment') or {}).get('label')}
    out.update(salary_from_text(desc))
    return out


# --- Greenhouse (public job board API) ------------------------------------

GH_API = 'https://boards-api.greenhouse.io/v1/boards'


def greenhouse_jobs(emp: dict, today: date) -> list[dict]:
    jobs = []
    for p in json.loads(_request(f"{GH_API}/{emp['board']}/jobs")).get('jobs', []):
        # 'Salt Lake City, Utah; Toronto, Ontario': keep the Canadian place, skip postings without one.
        places = [x.strip() for x in ((p.get('location') or {}).get('name') or '').split(';')]
        place = next((x for x in places if 'canada' in x.lower() or parse_place(x)[1]), None)
        if not place:
            continue
        city, prov = parse_place(place)
        jobs.append({
            'id': f"{emp['slug']}-{p['id']}",
            'source': emp['name'],
            'url': p['absolute_url'],
            'api_url': f"{GH_API}/{emp['board']}/jobs/{p['id']}",
            'title': p.get('title', '').strip(),
            'employer': emp['name'],
            'city': None if (city or '').lower() == 'canada' else city,
            'province': prov,
            'posted': (p.get('first_published') or '')[:10] or None,
            'work_location': _remote(place),
        })
    return jobs


def greenhouse_details(job: dict) -> dict:
    info = json.loads(_request(job['api_url']))
    desc = _text(html.unescape(info.get('content') or ''))
    return {'description': desc, 'expires': (info.get('application_deadline') or '')[:10] or None,
            **salary_from_text(desc)}


# --- Sitemaps that employers publish for crawlers (listed in robots.txt) ---

def sitemap_jobs(emp: dict, today: date) -> list[dict]:
    jobs = []
    for url in re.findall(r'<loc>(.*?)</loc>', _request(emp['url'])):
        # .../job/Canada-Ontario-Remote/Global-Study-Manager_R0000048718
        m = re.search(r'/job/([^/]+)/([^/]+)_([\w-]+)$', html.unescape(url).strip())
        if not m or 'canada' not in m.group(1).lower():
            continue
        city, prov = parse_place(m.group(1))
        jobs.append({
            'id': f"{emp['slug']}-{m.group(3)}",
            'source': emp['name'],
            'url': html.unescape(url).strip(),
            'title': re.sub(r'-+', ' ', m.group(2)).strip(),  # the page's own title replaces this
            'employer': emp['name'],
            'city': city,
            'province': prov,
            'posted': None,
            'work_location': _remote(m.group(1)),
        })
    return jobs


def sitemap_details(job: dict) -> dict:
    page = _request(job['url'], accept='text/html')  # asked for JSON, Workday sends only a redirect
    m = re.search(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', page, re.S)
    if not m:
        raise ValueError('no job data on the page')
    info = json.loads(m.group(1), strict=False)
    desc = _text(info.get('description'))
    return {'title': html.unescape(info.get('title') or job['title']), 'description': desc,
            'posted': (info.get('datePosted') or '')[:10] or None,
            'expires': (info.get('validThrough') or '')[:10] or None, **salary_from_text(desc)}


# --- XML job feeds published for job boards (Indeed format) ---------------

_FEEDS: dict[str, list[dict]] = {}


def _feed(url: str) -> list[dict]:
    if url not in _FEEDS:
        xml = _request(url)
        items = []
        for block in re.findall(r'<job>(.*?)</job>', xml, re.S):
            def tag(name, block=block):
                m = re.search(rf'<{name}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{name}>', block, re.S)
                return m.group(1).strip() if m else ''
            items.append({k: tag(k) for k in ('referencenumber', 'title', 'company', 'url', 'date', 'city',
                                               'state', 'country', 'jobtype', 'description')})
        _FEEDS[url] = items
    return _FEEDS[url]


def xmlfeed_jobs(emp: dict, today: date) -> list[dict]:
    jobs = []
    for item in _feed(emp['url']):
        if item['country'] and item['country'].upper() not in ('CA', 'CANADA'):
            continue
        desc = _text(item['description'])
        place = ', '.join(x for x in (item['city'], item['state']) if x)
        city, prov = parse_place(place)
        if not city:  # feeds often put the real place in the text ("Location: Edmonton or Calgary")
            where = re.search(r'Location:\s*([^\n.]{2,60})', desc)
            if where:
                city = where.group(1).strip()
        jobs.append({
            'id': f"{emp['slug']}-{item['referencenumber'] or item['url'].rsplit('/', 1)[-1]}",
            'source': emp['name'],
            'url': item['url'],
            'api_url': emp['url'],
            'title': _text(item['title']),
            'employer': item['company'] or emp['name'],
            'city': city,
            'province': prov or emp.get('province'),
            'posted': item['date'][:10] or None,
        })
    return jobs


def xmlfeed_details(job: dict) -> dict:
    ref = job['id'].split('-', 1)[1] if '-' in job['id'] else ''
    for item in _feed(job['api_url']):
        if item['referencenumber'] == ref or item['url'] == job['url']:
            desc = _text(item['description'])
            model = re.search(r'Work (?:Model|Location|Arrangement)\s*:\s*([^\n]+)', desc, re.I)
            out = {'description': desc, 'employment_terms': item['jobtype'] or None,
                   'work_location': _remote(model.group(1)) if model else None}
            out.update(salary_from_text(desc))
            return out
    err = OSError('posting no longer in the feed')
    err.code = 410
    raise err


# --- Salary from free text ------------------------------------------------

_MONEY = r'\$\s?([\d,]+(?:\.\d+)?)\s*[kK]?'


def salary_from_text(text: str) -> dict:
    """Find a posted pay range in a description. Returns {} when there isn't a clear one."""
    if not text:
        return {}
    for unit, pattern in (
        ('YEAR', _MONEY + r'\s*(?:[–\-to]+\s*' + _MONEY + r')?\s*(?:/\s*(?:year|yr)|per (?:year|annum)|annual(?:ly)?)'),
        ('HOUR', _MONEY + r'\s*(?:[–\-to]+\s*' + _MONEY + r')?\s*(?:/\s*(?:hour|hr)|per hour|hourly)'),
    ):
        m = re.search(pattern, text, re.I)
        if m:
            low = float(m.group(1).replace(',', ''))
            high = float(m.group(2).replace(',', '')) if m.group(2) else None
            if unit == 'YEAR' and low < 1000:  # "$85k/year"
                low, high = low * 1000, (high * 1000 if high else None)
            return {'salary_min': low, 'salary_max': high, 'salary_unit': unit,
                    'salary_text': m.group(0).strip()}
    return {}


SYSTEMS = {
    'workday': (workday_jobs, workday_details),
    'successfactors': (successfactors_jobs, successfactors_details),
    'smartrecruiters': (smartrecruiters_jobs, smartrecruiters_details),
    'greenhouse': (greenhouse_jobs, greenhouse_details),
    'sitemap': (sitemap_jobs, sitemap_details),
    'xmlfeed': (xmlfeed_jobs, xmlfeed_details),
}
