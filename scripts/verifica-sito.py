#!/usr/bin/env python3
"""Controllo statico locale. Non sostituisce browser, audit privacy o sicurezza."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
from collections import Counter
import json, subprocess, sys, xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'https://' + (ROOT/'CNAME').read_text().strip()
errors = []
# Durante la sospensione, nessuna scheda o fotografia deve essere pubblicata.
for p in ROOT.glob("profilo-*/**/*"):
    if p.is_file() and p.suffix.lower() in {".html", ".jpg", ".jpeg", ".webp", ".png", ".svg", ".gif", ".pdf", ".avif"}:
        errors.append(f"Materiale del Network sospeso: {p.relative_to(ROOT)}")
pages = {p: BeautifulSoup(p.read_text(encoding='utf-8'), 'html.parser') for p in sorted(ROOT.rglob('*.html')) if not any(x.startswith('.') for x in p.relative_to(ROOT).parts)}
expected = set(); refs = 0; structured = 0
for p, s in pages.items():
    rel = p.relative_to(ROOT).as_posix()
    url = DOMAIN + '/' + ('' if rel == 'index.html' else rel)
    robots = ' '.join(m.get('content','').lower() for m in s.select('meta[name="robots"]'))
    if (p.name in ('index-sospeso.html', 'network-professionale.html', 'promozioni.html') or p.parent.name.startswith('profilo-')) and 'noindex' not in robots: errors.append(f'{rel}: archivio indicizzabile')
    if 'noindex' not in robots:
        expected.add(url)
        if [x.get('href') for x in s.select('link[rel="canonical"]')] != [url]: errors.append(f'{rel}: canonical')
        if [x.get('content') for x in s.select('meta[property="og:url"]')] != [url]: errors.append(f'{rel}: og:url')
    if not s.title or not s.title.get_text(strip=True): errors.append(f'{rel}: title mancante')
    if not s.html or not s.html.get('lang'): errors.append(f'{rel}: lingua mancante')
    if p.name != 'promozioni.html' and len(s.select('h1')) != 1: errors.append(f'{rel}: numero h1')
    if any(v>1 for v in Counter(x['id'] for x in s.select('[id]')).values()): errors.append(f'{rel}: id duplicati')
    if any(not x.has_attr('alt') for x in s.select('img')): errors.append(f'{rel}: alt mancante')
    for tag in s.select('script[type="application/ld+json"]'):
        structured += 1
        try: json.loads(tag.get_text())
        except ValueError: errors.append(f'{rel}: JSON-LD non valido')
    for tag in s.select('[href], [src]'):
        for attr in ('href','src'):
            value = tag.get(attr)
            if not value: continue
            u = urlsplit(value)
            if u.scheme or u.netloc:
                if u.scheme not in ('http','https') or u.netloc.lower() != urlsplit(DOMAIN).netloc.lower(): continue
            refs += 1
            path = unquote(u.path)
            target = (ROOT/path.lstrip('/') if path.startswith('/') else p.parent/path if path else p).resolve()
            if target.is_dir(): target = target/'index.html'
            if not target.is_relative_to(ROOT) or not target.is_file(): errors.append(f'{rel}: {value} non trovato'); continue
            if u.fragment and target in pages and not pages[target].find(id=unquote(u.fragment)) and not pages[target].find('a', attrs={'name':unquote(u.fragment)}): errors.append(f'{rel}: frammento {value} non trovato')
ns = {'s':'http://www.sitemaps.org/schemas/sitemap/0.9'}
actual = [x.text for x in ET.parse(ROOT/'sitemap.xml').findall('s:url/s:loc',ns)]
if set(actual) != expected or len(actual) != len(set(actual)): errors.append('Sitemap non coerente o duplicata')
if f'Sitemap: {DOMAIN}/sitemap.xml' not in (ROOT/'robots.txt').read_text(): errors.append('robots.txt: sitemap errata')
js = sorted(ROOT.rglob('*.js'))
for p in js:
    result = subprocess.run(['node','--check',str(p)],capture_output=True,text=True)
    if result.returncode: errors.append(f'{p.relative_to(ROOT)}: {result.stderr}')
print(f'HTML: {len(pages)}; riferimenti HTML interni: {refs}; JSON-LD: {structured}; JS: {len(js)}; sitemap: {len(actual)}')
for e in errors: print('ERRORE:',e)
print('Esito:', 'FAIL' if errors else 'PASS')
sys.exit(bool(errors))
