#!/usr/bin/env python3
"""Ajoute l'état des inscriptions au calendrier 2027.
Sources : calendrier.breizhchrono.com (liste des courses ouvertes à l'inscription chez Breizh Chrono / Klikego),
pages d'événement klikego.com, et liens de réservation Finishers. Usage : python3 inscriptions.py data.json"""
import json, re, sys, time, subprocess, unicodedata, datetime as dt
from urllib.parse import urljoin

UA = 'Mozilla/5.0 (calendrier courses COP RUN)'
MOIS = {'janv': 1, 'janvier': 1, 'févr': 2, 'fevr': 2, 'février': 2, 'fevrier': 2, 'mars': 3, 'avr': 4, 'avril': 4, 'mai': 5,
        'juin': 6, 'juil': 7, 'juillet': 7, 'août': 8, 'aout': 8, 'sept': 9, 'septembre': 9, 'oct': 10, 'octobre': 10,
        'nov': 11, 'novembre': 11, 'déc': 12, 'dec': 12, 'décembre': 12, 'decembre': 12}
VIDES = {'trail', 'course', 'courses', 'foulees', 'semi', 'marathon', 'edition', 'challenge', 'relais', 'triathlon',
         'duathlon', 'corrida', 'finistere', 'bretagne', 'morbihan', 'ultra', 'tour', 'des', 'les', 'la', 'le', 'de', 'du', 'et', 'en', 'run', 'running', 'urban', 'nature', 'noz', 'bike'}

def curl(url):
    """Récupère une page en suivant les redirections uniquement à l'intérieur de klikego.com / breizhchrono."""
    for _ in range(4):
        r = subprocess.run(['curl', '-s', '-m', '40', '-A', UA, '-D', '-', url], capture_output=True)
        raw = r.stdout.decode('utf-8', 'replace')
        head, _, body = raw.partition('\r\n\r\n')
        m = re.search(r'^location:\s*(\S+)', head, re.I | re.M)
        code = re.match(r'HTTP/\S+ (\d+)', head)
        if code and code.group(1).startswith('3') and m:
            nxt = urljoin(url, m.group(1))
            if not re.match(r'https://(www\.klikego\.com|calendrier\.breizhchrono\.com)/', nxt):
                return None  # redirection vers le site de l'organisateur : on ne suit pas
            url = nxt; continue
        time.sleep(1)
        return body
    return None

def norm(s):
    s = unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().lower()
    return set(w for w in re.findall(r'[a-z0-9]+', s) if len(w) > 2 and w not in VIDES and not w.isdigit())

def texte(html):
    t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', html, flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t)).replace('&nbsp;', ' ')

def date_fr(s, annee_ref):
    m = re.search(r'(\d{1,2})(?:er)?[ /.](\d{1,2}|[a-zéûè]+)\.?(?:[ /.](\d{2,4}))?', s, re.I)
    if not m: return None
    j, mo, a = m.groups()
    mo = int(mo) if mo.isdigit() else MOIS.get(mo.lower().rstrip('.'))
    if not mo: return None
    a = int(a) + (2000 if a and len(a) == 2 else 0) if a else annee_ref
    try: return dt.date(a, mo, int(j)).isoformat()
    except ValueError: return None

def lire_klikego(url):
    h = curl(url)
    if not h: return None
    t = texte(h)
    i = t.find('Les épreuves')
    seg = t[i:i + 4000] if i >= 0 else ''
    fin = seg.find("J'ai un code promo")
    seg = seg[:fin] if fin > 0 else seg[:2500]
    ouvertes = len(re.findall(r'À partir de [\d.,]+ ?€', seg))
    pleines = len(re.findall(r"Bourse d'échange|Complet(?! à)", seg))
    taux = [int(x) for x in re.findall(r'Complet à (\d+) ?%', seg)]
    prix = [float(x.replace(',', '.')) for x in re.findall(r'À partir de ([\d.,]+) ?€', seg)]
    ouverture = None
    m = re.search(r"(?:ouverture des inscriptions|inscriptions? ouvertes? (?:à partir )?(?:du|le)|ouverture le)\s*(?:le\s*)?[:\-]?\s*([^.;]{0,40})", t, re.I)
    if m: ouverture = date_fr(m.group(1), dt.date.today().year)
    if ouvertes: etat = 'ouvert'
    elif pleines: etat = 'complet'
    elif ouverture and ouverture > dt.date.today().isoformat(): etat = 'bientot'
    else: etat = None
    return {'etat': etat, 'ouverture': ouverture, 'remplissage': max(taux) if taux else None,
            'prix_min': min([p for p in prix if p > 0], default=None), 'lien': url}

def main(path):
    d = json.load(open(path))
    C = d['courses']
    # 1. Calendrier Breizh Chrono : courses ouvertes à l'inscription chez eux
    bc = []
    for p in range(30):
        h = curl(f'https://calendrier.breizhchrono.com/?page={p}')
        if not h: break
        t = re.sub(r'\s+', ' ', h)
        n0 = len(bc)
        for m in re.finditer(r'<p class="mb-1 text-muted">(.*?)</p> <h5[^>]*> <a href="(https://www\.klikego\.com/event/[^"?]+)[^"]*"[^>]*> (.*?) </a>', t):
            dd = re.findall(r'(\d{2})/(\d{2})/(\d{2})', m.group(1))
            if dd:
                j, mo, a = dd[0]
                bc.append({'date': f'20{a}-{mo}-{j}', 'nom': re.sub(r'<[^>]+>', '', m.group(3)), 'url': m.group(2)})
        if len(bc) == n0: break
    print('Breizh Chrono :', len(bc), 'courses', file=sys.stderr)
    # 2. Rapprochement par date (±1 jour) et mots du nom
    for c in C:
        c['inscr'] = None
        dc = dt.date.fromisoformat(c['debut'])
        nc = norm(c['nom'] + ' ' + c['ville'])
        best = None
        for b in bc:
            ecart = abs((dt.date.fromisoformat(b['date']) - dc).days)
            commun = nc & norm(b['nom'])
            k = len(commun)
            cn = (norm(c['nom']) - norm(c['ville'])) & norm(b['nom'])  # mots du nom, hors ville
            # même jour (±1) et un mot en commun, ou date encore estimée et nom très proche
            ok = (ecart <= 1 and k >= 1) or (ecart <= 150 and c.get('statut') != 'confirmed' and (len(cn) >= 2 or (len(cn) == 1 and max(len(w) for w in cn) >= 8)))
            if ok and (not best or (k, -ecart) > (best[0], -best[2])): best = (k, b, ecart)
        if best and best[2] > 1:
            print('date corrigée :', c['nom'], c['debut'], '->', best[1]['date'], '(', best[1]['nom'], ')', file=sys.stderr)
            c['debut'] = c['fin'] = best[1]['date']; c['statut'] = 'confirmed'
        url = best[1]['url'] if best else None
        for u in (c.get('inscription'), c.get('site')):
            if not url and u and re.match(r'https://www\.klikego\.com/(event|inscription)/', u): url = u
        if url:
            info = lire_klikego(url)
            if info and info['etat']: c['inscr'] = dict(info, source='Klikego')
        if not c['inscr'] and c.get('inscription') and 'finishers.com/book/' in c['inscription']:
            c['inscr'] = {'etat': 'ouvert', 'ouverture': None, 'remplissage': None, 'prix_min': None, 'lien': c['inscription'], 'source': 'Finishers'}
    C.sort(key=lambda x: (x['debut'], x['nom']))
    d['inscriptions_maj'] = dt.date.today().isoformat()
    json.dump(d, open(path, 'w'), ensure_ascii=False, indent=0)
    from collections import Counter
    print(Counter((c['inscr'] or {}).get('etat') for c in C), file=sys.stderr)

if __name__ == '__main__':
    main(sys.argv[1])
