# Sinergie Srl — PREMIUM ELITE Fase 4.1
## Consolidamento collaudo 22 (16 dicembre 2026)

Run 49801747016; commit 4fc8b01fd034f6fd78f02e1cb058c7e0abd6ab9f; artefatto 17003810609.
SHA-256 `af8feae5a0940950176a58081e78f81ea3c1b90b6ee6a757e4cadd9d09eb3d6b`.
ZIP verificato integralmente: CRC, digest, 347 file (343 PNG decodificabili, due JSON, CSV e checklist Markdown). Controllo di integrità delle immagini, non revisione visiva individuale. Entrambi i job verdi.

- 207/207 scenari, 138 axe senza violazioni, 207 skip visibili e attivi, zero overflow documento, sei gruppi browser/viewport funzionali senza anomalie.
- 306 occorrenze in 23 pagine/66 selettori nel registro Chromium, tutte DA VERIFICARE; equivalenza esatta con i target axe Chromium.
- Firefox 304, WebKit 306: le due differenze Firefox riguardano il target #message a 390 e 1440 px, non costituiscono una conferma di conformità. Il collaudo 23 raccoglie stili effettivi del placeholder.
- 138 scenari di layout precedenti: otto testi FAQ non rilevati nello scenario testo200 (risposte chiuse); candidati di ritaglio sui testi sr-only in servizi.html. Correlazione con prove semantiche e FAQ aperte del collaudo 21/22; ancora da verificare visivamente e sulle tecnologie assistive.
- Cinque misure complementari di contrasto: 5,35:1; 7,81:1; 9,46:1; 9,36:1; 9,36:1. Evidenze campionate, non chiusura del registro.

## Prestazioni locali (24 campioni per browser)

| Browser | Load mediana ms | Load max ms | LCP osservati | LCP max ms | CLS osservati | CLS max |
|---|---:|---:|---:|---:|---:|---:|
| Chromium | 75 | 131 | 20/24 | 160 | 24/24 | 0,0638 |
| Firefox | 126,5 | 189 | 24/24 | 181 | 0/24 | non disponibile |
| WebKit | 103 | 164 | 24/24 | 417 | 0/24 | non disponibile |

Trasferimento risorse massimo osservato: 788.769 byte. Server loopback, nessuna simulazione rete rappresentativa, nessun INP e nessun dato Core Web Vitals sul campo. Misure mancanti non equivalgono a zero. Nuova raccolta risorse per percorso, byte codificati e trasferiti, senza budget arbitrario.

## SEO
22 URL sitemap univoci, robots coerente; Network noindex fuori sitemap; title e description non duplicati; nessuna anomalia canonical/og:url nei controlli previsti. Cinque pagine prive di og:image: mappa, mediazione civile commerciale, Network, parliamone, privacy. Opportunità di anteprima social (non errore di accessibilità o indicizzazione); non aggiungere immagini senza valutazione editoriale. Nessuna dichiarazione su indicizzazione effettiva.

## Collaudo 23
Conserva i test precedenti. Genera riesame-fase41.json e registro-wcag-fase41.md: riconciliazione CSV/axe per target, differenze browser, inventario completo 55 criteri WCAG 2.2 A/AA (https://www.w3.org/TR/WCAG22/), applicabilità ed evidenze parziali, geometria indicativa target 24 CSS px e vicinanza (eccezioni da valutare manualmente), stili placeholder, riepilogo SEO e prestazioni. Verifica di regressione su inventari e metadati. I candidati geometrici e social restano espliciti, non automaticamente violazioni.

## Condizioni ancora aperte
- [ ] Registro manuale e applicabilità dei criteri, con prova visiva e tecnologie assistive reali.
- [ ] Zoom nativo, dispositivi reali, performance rete rappresentativa e anteprime social.
- [ ] Verifica editoriale/recapiti/privacy da parte del titolare e prova reale del contatto autorizzata.
- [ ] Hosting, dominio, HTTPS, backup/rollback e autorizzazione esplicita al rilascio.

Nessun merge, pubblicazione, invio contatti o dichiarazione di conformità WCAG.
