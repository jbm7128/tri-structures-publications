import json
import os
import re
import urllib.parse
import urllib.request
from datetime import UTC, datetime

orcid = '0000-0001-8638-6546'
out_path = 'site/pubs.json'
API_KEY = os.environ['OPENALEX_API_KEY']
skip_types = [
	'paratext',
	'erratum',
	'retraction',
	'peer-review',
	'supplementary-materials',
	'grant',
	'libguides',
	'dataset',
]


def fetch_all():
	works = []
	cursor = '*'
	while cursor:
		q = urllib.parse.urlencode(
			{
				'filter': f'author.orcid:{orcid}',
				'sort': 'publication_date:desc',
				'per-page': 100,
				'cursor': cursor,
				'select': 'id,doi,display_name,publication_year,publication_date,type,authorships,primary_location,biblio',
				'api_key': API_KEY,
			}
		)
		with urllib.request.urlopen(f'https://api.openalex.org/works?{q}') as r:
			d = json.load(r)
		works += d['results']
		cursor = d['meta']['next_cursor'] if d['results'] else None
	return works


def simplify(w):
	src = (w.get('primary_location') or {}).get('source') or {}
	b = w.get('biblio') or {}
	parts = []
	if b.get('volume'):
		parts.append(f'{b["volume"]} ({b["issue"]})' if b.get('issue') else b['volume'])
	if b.get('first_page'):
		pg = b['first_page']
		if b.get('last_page') and b['last_page'] != b['first_page']:
			pg += '–' + b['last_page']
		parts.append(pg)
	return {
		'id': w['id'],
		'doi': w.get('doi'),
		'title': w.get('display_name'),
		'year': w.get('publication_year'),
		'date': w.get('publication_date'),
		'type': w.get('type'),
		'venue': src.get('display_name') or '',
		'detail': ', '.join(parts),
		'authors': [
			{
				'name': a['author']['display_name'],
				'me': orcid in (a['author'].get('orcid') or ''),
			}
			for a in w.get('authorships') or []
		],
	}


def clean(works):
	best = {}
	for p in map(simplify, works):
		if not p['title'] or p['type'] in skip_types:
			continue
		score = (0 if p['type'] == 'preprint' else 2) + (1 if p['venue'] else 0)
		k = re.sub(r'[^a-z0-9]', '', p['title'].lower())
		if k not in best or score > best[k][0]:
			best[k] = (score, p)
	return [p for _, p in best.values()]


works = fetch_all()
if not works:
	raise SystemExit('OpenAlex returned no works; keeping the existing list')

pubs = clean(works)
pubs.sort(key=lambda p: (p['year'], p['date'] or ''), reverse=True)

os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, 'w') as f:
	json.dump(
		{
			'updated': datetime.now(UTC).isoformat(timespec='seconds'),
			'orcid': orcid,
			'pubs': pubs,
		},
		f,
		indent=1,
		ensure_ascii=False,
	)
print(f'Wrote {len(pubs)} publications to {out_path}')
