# Sinergie Srl — PREMIUM ELITE, Fase 4.0
## Checklist generale pre-pubblicazione

**Stato: DA VERIFICARE — nessun merge o pubblicazione autorizzati.**

Baseline storica: collaudo 21, run 49799759462, commit `4e38cd2beb72f5ab2be6944dbcd92d9a6d854b51`.
Artefatto SHA-256: `dff75804b9b6ac467e3067f8e985e3a4fdd8fcdf1968133255f6d2357223ae2c`.

Evidenze del collaudo 21: 104 verifiche sr-only, 32 interazioni FAQ, 138 scenari di layout, nessuna violazione axe riportata. Il registro conserva le 306 occorrenze manuali (66 selettori nella baseline storica) come DA VERIFICARE; le cinque misure di contrasto non costituiscono da sole una dichiarazione WCAG 2.2 AA.

| Condizione di rilascio | Evidenza da acquisire | Stato |
| --- | --- | --- |
| Integrità e regressioni | Job verifica e browser verdi, artefatti leggibili e associati al commit | DA VERIFICARE |
| Multibrowser | Chromium, Firefox, WebKit; 320/390/1440 CSS px; risoluzione anomalie, anche funzionali | DA VERIFICARE |
| Accessibilità | Registro WCAG 2.2 A/AA, esiti manuali motivati, tastiera, focus, contrasto, semantica, moduli | DA VERIFICARE |
| Tecnologie assistive | NVDA/Firefox e VoiceOver/Safari su dispositivo reale; zoom nativo, reflow e spaziatura | DA VERIFICARE |
| Prestazioni | Campioni locali, eventuali anomalie, prove su rete/dispositivo rappresentativi | DA VERIFICARE |
| SEO | Canonical, title, description, robots, sitemap, dati strutturati, anteprime e link | DA VERIFICARE |
| Funzioni | Menu, sottomenu, FAQ, contatto, redirect, stato Network; prova reale di contatto solo se autorizzata | DA VERIFICARE |
| Contenuti | Approvazione del titolare su contenuti, recapiti, privacy e dati societari | DA VERIFICARE |
| Operatività | Hosting, HTTPS, dominio, produzione e piano di rollback verificati separatamente | DA VERIFICARE |
| Rilascio | Approvazione esplicita del titolare per merge e pubblicazione | NON AUTORIZZATO |

Il collaudo produce `prepubblicazione.json` e `checklist-prepubblicazione.md` nell'artefatto `anteprime-collaudo`. La checklist generata riporta gli esiti automatici effettivi; questa checklist rimane la lista delle condizioni da chiudere. Non equiparare WebKit headless a Safari reale, timing locale a Core Web Vitals sul campo o successo CI a conformità WCAG. Nessun invio di email, deploy o intervento sul branch main.
