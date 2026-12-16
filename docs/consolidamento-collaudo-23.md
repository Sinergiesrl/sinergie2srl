# Sinergie Srl — PREMIUM ELITE Fase 4.2
## Consolidamento del collaudo 23 e validazione finale tecnica

16 dicembre 2026. Run 49805774651, commit 24796c3655fa52a6cb6484227df3d59a0d8c92f7, artefatto 17003884618.
SHA-256 `7215bfdb1e7d496a0efce8827fa028b08facd449d3f19c8477c4d06b496ebd78`: corrispondenza verificata, CRC integro.
349 file: 343 PNG verificati per integrità (non revisione visiva individuale), 3 JSON, 2 Markdown, 1 CSV.
Due job verdi; 207 scenari, 138 analisi axe senza violazioni, 72 campioni prestazionali, nessuna anomalia funzionale automatica.

## WCAG 2.2, criterio 2.5.8
4.452 ricorrenze di bersagli esaminati. Le 395 ricorrenze sotto 24 CSS px non sono 395 difetti distinti:
- 315 collegamenti autonomi delle cinque guide (breadcrumb, ritorno e altre guide).
- 12 summary FAQ.
- 9 checkbox privacy.
- 6 collegamenti autonomi “Preferisci chiamare?”.
- 53 link da contestualizzare, fra cui email nel footer e collegamenti testuali.

Otto scenari di vicinanza (10 rilevazioni direzionali) su parliamone.html e privacy.html: email/telefono nella frase di alternativa al modulo e riferimenti ai fornitori nella frase informativa privacy. Il contesto è compatibile con l'eccezione inline WCAG 2.2 2.5.8, da confermare in revisione manuale. Un semplice display inline non basta a dimostrare l'eccezione. Riferimento: https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum

Interventi CSS mirati: 24×24 CSS px minimi per azioni autonome delle guide, FAQ, checkbox, chiamata e mailto nel footer caricato con interni.css. Nessuna variazione al testo, recapiti, logica del modulo o siti esterni. Il collaudo 24 verifica geometria di tutti i bersagli interessati e registra il contesto testuale di quelli residui.

## WCAG 2.2, contrasto del placeholder
Su sfondo bianco uniforme, in base ai colori CSSOM e all'opacità del collaudo 23, rapporti indicativi: Chromium 4,61:1, Firefox 3,29:1 (alpha 0,54), WebKit 13,61:1. L'esito Firefox è sotto la soglia 4,5:1 per testo di dimensione ordinaria, nonostante l'assenza di violazioni axe. Correzione esplicita `#message::placeholder` con colore #465b6a e opacità 1; rapporto teorico 7,08:1 sul bianco. Il collaudo 24 misura nuovamente tutti i nove scenari, senza sostituire la verifica visiva.
Cronologia: registro 306 occorrenze Chromium e WebKit, 304 Firefox; tutti DA VERIFICARE. Il conteggio corrente può cambiare dopo la correzione; nessuna chiusura automatica. 55 criteri A/AA censiti, 20 con evidenze parziali e 35 da valutare per applicabilità/evidenze.

## Prestazioni e SEO
72 campioni locali; mediana load 72,5 / 128 / 89,5 ms (Chromium, Firefox, WebKit), max 202 ms. Max risorse 788.769 byte; font TTF fino a 240.164 byte, opportunità da valutare senza rimuovere fallback o copertura caratteri. LCP osservato 19/24, 24/24, 24/24; CLS disponibile solo su Chromium. Nessun dato sul campo, nessun INP.
22 URL sitemap univoci, nessun title/description duplicato, Network noindex preservato, cinque pagine senza og:image da valutare editorialmente. Nessuna asserzione sull'indicizzazione reale.

## Condizioni finali
Il collaudo 24 aggiunge validazione-finale.json e checklist-validazione-finale.md, conserva audit e riesame precedenti.
- [ ] Verificare esecuzione del collaudo 24, geometria e contrasto dopo modifica.
- [ ] Completare controllo visivo, tecnologie assistive reali, zoom nativo e registro WCAG (applicabilità ed esiti).
- [ ] Verificare prestazioni rappresentative e anteprime social, senza dichiarare dati sul campo.
- [ ] Confermare con il titolare contenuti, privacy, contratti hosting/posta e recapiti; prova del contatto reale solo autorizzata.
- [ ] Verificare configurazione dominio/HTTPS, backup e rollback.
- [ ] Autorizzazione esplicita del titolare a merge e pubblicazione.

**Stato: collaudo generale tecnico in corso. Non dichiarato conforme WCAG 2.2 AA, rilascio non autorizzato.**
