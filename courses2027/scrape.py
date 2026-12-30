#!/usr/bin/env python3
"""Calendrier 2027 : Finistère complet + grosses courses Bretagne / France.
Source : finishers.com (pages publiques, robots.txt respecté). Usage : python3 scrape.py data.json"""
import json, re, sys, time, subprocess, urllib.parse, datetime as dt

BASE = 'https://www.finishers.com'
YEAR = '2027'
# (page, portée, filtre) : 'all' = tout garder, 'big' = garder si grosse course
LISTES = [
    ('/ou-courir/europe/france/bretagne/finistere', '29', 'all'),
    ('/ou-courir/europe/france/bretagne/cotes-darmor', 'bzh', 'big'),
    ('/ou-courir/europe/france/bretagne/morbihan', 'bzh', 'big'),
    ('/ou-courir/europe/france/bretagne/ille-et-vilaine', 'bzh', 'big'),
    ('/disciplines/course-a-pied/marathons/marathons-en-france/marathons-en-bretagne', 'bzh', 'all'),
    ('/disciplines/course-a-pied/semi-marathons/semi-marathons-en-france/semi-marathons-en-bretagne', 'bzh', 'all'),
    ('/disciplines/trail/ultra-trails/ultra-trails-en-france/ultratrails-en-bretagne', 'bzh', 'all'),
    ('/disciplines/triathlons/triathlons-en-france/triathlons-en-bretagne', 'bzh', 'all'),
    ('/disciplines/course-a-pied/marathons/marathons-en-france', 'fr', 'big'),
]
# Grandes classiques françaises, toujours incluses si la fiche existe
CLASSIQUES = ['marathon-de-paris', 'semi-marathon-de-paris', 'les-20-km-de-paris', 'paris-versailles',
    'marseille-cassis', 'utmb', 'saintelyon', 'grand-raid-reunion', 'ecotrail-paris', 'ironman-nice',
    'festival-des-templiers', 'marathon-de-bordeaux', 'run-in-lyon', 'marathon-de-la-rochelle',
    'marathon-du-medoc', 'marathon-de-nantes', 'marathon-de-rennes', 'grand-raid-des-pyrenees',
    'marathon-de-la-baie-du-mont-saint-michel', 'ironman-70-3-les-sables-dolonne-vendee',
    'maxi-race', 'marathon-international-de-toulouse-metropole', 'marathon-de-nice-cannes', 'harmonie-mutuelle-semi-de-paris',
    'adidas-10k-paris', 'les-foulees-de-l-assurance', 'trail-des-templiers']
DEPTS_BZH = {'22', '29', '35', '56'}
MULTI = {'triathlon', 'duathlon', 'aquathlon', 'swimrun', 'cross_triathlon', 'run_and_bike', 'run_bike', 'bike_and_run', 'runandbike'}
GARDER = {'road', 'running', 'trail'} | MULTI

def get(path):
    for i in range(3):
        r = subprocess.run(['curl', '-s', '-m', '40', '-A', 'Mozilla/5.0 (calendrier courses COP RUN)', BASE + path], capture_output=True)
        s = r.stdout.decode('utf-8', 'replace')
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
        if m:
            time.sleep(1)
            return json.loads(m.group(1))['props']['pageProps']
        time.sleep(3 * (i + 1))
    return None

def ext(u):
    if not u: return None
    if u.startswith('/external'):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
        return q.get('url', [None])[0]
    return BASE + u if u.startswith('/') else u

def famille(disc):
    d = set(disc)
    if d & MULTI: return 'Multisport'
    if 'trail' in d: return 'Trail'
    if d & {'road', 'running'}: return 'Route'
    return 'Autre'

candidats = {}
for path, portee, filtre in LISTES:
    pp = get(path)
    if not pp: print('ÉCHEC liste', path, file=sys.stderr); continue
    ev = (pp.get('calendarSection') or {}).get('events', {})
    n = 0
    for mois, lst in (ev.items() if isinstance(ev, dict) else []):
        for e in lst:
            if not e.get('date', '').startswith(YEAR): continue
            slug = e['href'].rsplit('/', 1)[-1]
            c = candidats.setdefault(slug, {'portee': set(), 'filtre': set(), 'liste': e})
            c['portee'].add(portee); c['filtre'].add(filtre); n += 1
    print(path, n, file=sys.stderr)
for s in CLASSIQUES:
    candidats.setdefault(s, {'portee': {'fr'}, 'filtre': {'classique'}, 'liste': None})

out = []
for slug, c in candidats.items():
    pp = get('/course/' + slug)
    if not pp or not pp.get('event'):
        print('pas de fiche', slug, file=sys.stderr); continue
    e, nx = pp['event'], pp.get('nextEdition') or {}
    dr = nx.get('dateRange') or {}
    if not (dr.get('start') or '').startswith(YEAR): continue
    races = pp.get('races') or []
    disc = sorted({r.get('discipline') for r in races if r.get('discipline')})
    if not set(disc) & GARDER: continue
    ep = []
    for r in races:
        if r.get('discipline') not in GARDER: continue
        km = r.get('distance')
        km = round(km / 1000, 1) if km and r.get('distanceUnit') == 'meters' else km
        ep.append({'nom': r.get('formattedTitle') or r.get('name'), 'km': km, 'date': r.get('date'),
                   'heure': r.get('time'), 'd+': r.get('elevationGain'), 'prix': round(r['minPrice'] / 100) if isinstance(r.get('minPrice'), (int, float)) else None,
                   'finishers': r.get('lastEditionFinisherCount'), 'inscription': ext(r.get('registrationUrl'))})
    if not ep: continue
    fmax = max([x['finishers'] or 0 for x in ep])
    kms = [x['km'] or 0 for x in ep]
    fam = famille(disc)
    bc = e.get('breadcrumb') or []
    dept = (c['liste'] or {}).get('citySuffix') or ''
    region = next((b['label'] for b in bc if b.get('type') == 'level1AdminArea'), '')
    if 'all' not in c['filtre'] and 'classique' not in c['filtre']:
        route_long = fam == 'Route' and max(kms) >= 21
        ultra = fam == 'Trail' and max(kms) >= 60
        if not (fmax >= 800 or route_long or ultra or (c['portee'] == {'fr'} and fmax >= 3000)):
            continue
        if c['portee'] == {'fr'} and fmax < 3000: continue
    portee = '29' if dept == '29' else 'bzh' if (dept in DEPTS_BZH or region == 'Bretagne') else 'fr'
    links = e.get('links') or {}
    ville = (c['liste'] or {}).get('city') or next((b['label'] for b in bc if b.get('type') == 'city'), '')
    out.append({'id': slug, 'nom': e['name'], 'debut': dr.get('start'), 'fin': dr.get('end'),
        'statut': nx.get('status'), 'ville': ville, 'dept': dept, 'region': region, 'portee': portee,
        'type': fam, 'disciplines': disc, 'epreuves': sorted(ep, key=lambda x: -(x['km'] or 0)),
        'site': ext(links.get('website')), 'inscription': ext(links.get('registration')) or next((x['inscription'] for x in ep if x['inscription']), None),
        'facebook': ext(links.get('facebook')), 'finishers': fmax or None,
        'fiche': BASE + '/course/' + slug, 'lat': (e.get('cityCoordinates') or {}).get('lat'), 'lng': (e.get('cityCoordinates') or {}).get('lng')})
out.sort(key=lambda x: (x['debut'], x['nom']))
json.dump({'maj': dt.date.today().isoformat(), 'source': 'finishers.com', 'courses': out}, open(sys.argv[1], 'w'), ensure_ascii=False, indent=0)
print(len(out), 'courses', file=sys.stderr)
