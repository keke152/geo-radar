"""Build an editorial index without exposing answer text, raw prompts or URL paths."""
import re

from config import PLATFORMS
from domain import brand_names, company_names, name_present, normalized_name
from geo_publications import _links


# A URL in an answer is a lead to review, never proof of platform attribution.
# Retain subdomains (except www), reject credentials, IPs and non-domain values.
_DOMAIN = re.compile(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}')


def _host(host):
    try:
        host = host.strip().lower().rstrip('.').removeprefix('www.').encode('idna').decode('ascii')
    except UnicodeError:
        return ''
    return host if _DOMAIN.fullmatch(host) and not host.endswith(('.local', '.localhost', '.internal')) else ''


def _domains(task):
    links = set(_links(task.get('answer')))
    if not links:
        return []
    for field in ('prompt', 'keyword'):
        links.difference_update(_links(task.get(field)))
    return sorted(set(filter(None, (_host(key[1]) for key in links))))


class ResearchIndex:
    """One compact record per eligible independent web answer in the signal window."""

    def __init__(self, profile, groups, conflict):
        self.rows = []
        self.domain = _host(profile.get('domain', ''))
        self.company = profile.get('company_name', '')
        self.brand = brand_names(profile)
        self.company_names = company_names(profile)
        self.peers = {} if conflict else {g[0]: [normalized_name(v) for v in g] for g in groups}
        self.conflict = conflict
        self.named_terms = [*self.brand, *self.company_names, *(v for terms in self.peers.values() for v in terms)]

    def observe(self, task, stamp, kind, analysis):
        text = normalized_name(task['answer'])
        rivals = [name for name, terms in self.peers.items() if any(term in text for term in terms)]
        self.rows.append({
            'id': task['id'], 'platform': task['platform'], 'at': stamp.isoformat(timespec='seconds'),
            'query': task['keyword'].strip(), 'natural': kind == 'natural',
            'brand': analysis['brand_name_mentioned'], 'company': analysis['company_mentioned'],
            'full': name_present(text, [self.company]), 'rivals': rivals, 'domains': _domains(task),
        })

    def result(self, by_question):
        self.rows.sort(key=lambda row: (row['at'], row['id']), reverse=True)
        for row in self.rows:
            if row['query'] in by_question:
                row['article'] = by_question[row['query']]
        return {
            'rows': self.rows, 'official': self.domain, 'competitors': list(self.peers),
            'conflict': self.conflict, 'platforms': {pid: p['name'] for pid, p in PLATFORMS.items()},
            'has_brand': any(name_present(v, [v]) for v in self.brand if v),
            'has_company': any(name_present(v, [v]) for v in self.company_names if v),
            'has_full': name_present(self.company, [self.company]),
        }
