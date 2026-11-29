#!/usr/bin/env python3
"""Aggiorna canonical, og:url e sitemap delle sole pagine indicizzabili.
Uso: python configura-dominio.py https://www.sinergie2srl.it/
Dipendenza: beautifulsoup4. Eseguire solo sul dominio confermato.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from bs4 import BeautifulSoup

def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    parsed = urlsplit(sys.argv[1])
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise SystemExit('Usare un URL HTTPS senza credenziali, query o frammento.')
    base = sys.argv[1].rstrip('/') + '/'
    root = Path(__file__).resolve().parent
    if base != 'https://' + (root/'CNAME').read_text().strip() + '/':
        raise SystemExit('Dominio diverso da CNAME: migrazione da verificare separatamente.')
    urls = []
    for p in sorted(root.rglob('*.html')):
        rel = p.relative_to(root)
        if any(part.startswith('.') for part in rel.parts):
            continue
        soup = BeautifulSoup(p.read_text(encoding='utf-8'), 'html.parser')
        if not soup.head:
            continue
        directives = [m.get('content', '').lower() for m in soup.select('meta[name="robots"]')]
        if rel.parts[0].startswith('profilo-') or p.name in ('index-sospeso.html', 'network-professionale.html', 'promozioni.html') or any('noindex' in d for d in directives):
            continue
        url = urljoin(base, '' if rel.as_posix() == 'index.html' else rel.as_posix())
        canonical = soup.head.select('link[rel="canonical"]')
        og = soup.head.select('meta[property="og:url"]')
        if len(canonical) != 1 or canonical[0].get('href') != url or len(og) != 1 or og[0].get('content') != url:
            for tag in canonical + og:
                tag.decompose()
            soup.head.append(soup.new_tag('link', rel='canonical', href=url))
            soup.head.append(soup.new_tag('meta', attrs={'property':'og:url','content':url}))
            p.write_text(str(soup), encoding='utf-8')
        # Mantiene og:image, JSON-LD e gli altri dati editoriali già presenti.
        urls.append(url)
    ns = 'http://www.sitemaps.org/schemas/sitemap/0.9'
    ET.register_namespace('', ns)
    tree = ET.Element(f'{{{ns}}}urlset')
    for url in urls:
        ET.SubElement(ET.SubElement(tree, f'{{{ns}}}url'), f'{{{ns}}}loc').text = url
    ET.ElementTree(tree).write(root/'sitemap.xml', encoding='utf-8', xml_declaration=True)
    (root/'robots.txt').write_text('User-agent: *\nAllow: /\nSitemap: '+urljoin(base,'sitemap.xml')+'\n', encoding='utf-8')
    print('Pagine indicizzabili:', len(urls))

if __name__ == '__main__':
    main()
