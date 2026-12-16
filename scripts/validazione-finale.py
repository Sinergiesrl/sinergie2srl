#!/usr/bin/env python3
"""Validazione finale delle evidenze automatiche. Non autorizza il rilascio."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
GUIDE_NAMES={"Home","Guide e consigli","← Torna a tutte le guide","Organizzazione aziendale","Lavoro e personale","Successioni","Contratti di locazione","Fisco e adempimenti"}
def rgb(value):
    # CSSOM sRGB, inclusa la rappresentazione Firefox del placeholder precedente.
    if value.startswith("color(srgb "):
        n=[float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+)",value)]
        if len(n) in (3,4):return [v*255 for v in n[:3]],n[3] if len(n)==4 else 1
    elif value.startswith(("rgb(","rgba(")) and "%" not in value:
        n=[float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+)",value)]
        if len(n) in (3,4):return n[:3],n[3] if len(n)==4 else 1
    raise ValueError("colore CSSOM non supportato: "+value)
def lumin(c):
    values=[v/255 for v in c]
    return sum(k*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for k,v in zip((.2126,.7152,.0722),values))
def contrast(row):
    bg,a=rgb(row["sfondo"]);fg,b=rgb(row["colore"]);op=float(row["opacita"])
    if a!=1 or row["immagine_sfondo"]!="none" or not 0<=b*op<=1:return None
    rendered=[b*op*v+(1-b*op)*w for v,w in zip(fg,bg)]
    l=sorted([lumin(rendered),lumin(bg)])
    return (l[1]+.05)/(l[0]+.05)
def historical_category(page,x):
    if page.startswith("guida-") and x["testo"] in GUIDE_NAMES:return "guide_autonome"
    if x["tag"]=="SUMMARY":return "faq"
    if x["id"]=="privacy-check":return "checkbox"
    if x["testo"].startswith("Preferisci chiamare?"):return "contatto_autonomo"
    return "link_da_contestualizzare"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dir",type=Path,default=ROOT/".anteprime-collaudo")
    parser.add_argument("--storico",action="store_true")
    args=parser.parse_args();d=args.dir
    review=json.loads((d/"riesame-fase41.json").read_text())
    prepub=json.loads((d/"prepubblicazione.json").read_text())
    hard=[]
    def require(ok,label):
        if not ok:hard.append(label)
    require(not review["blocchi"] and not prepub["hard_errors"],"Blocchi da audit precedenti")
    targets=review["target_size"]["dettagli"]
    require(len(targets)==207 and review["axe"]==138 and review["scenari"]==207,"Inventario multibrowser incompleto")
    small=[{"browser":x["browser"],"width":x["width"],"pagina":x["pagina"],**t} for x in targets for t in x["sotto24"]]
    near=[t for t in small if t["vicini"]]
    near_cases={(t["browser"],t["width"],t["pagina"]) for t in near}
    placeholders=[]
    for row in review["placeholder"]:
        ratio=contrast(row)
        placeholders.append({**row,"rapporto_indicativo":ratio,"soglia":4.5,
            "soglia_campionata_raggiunta":ratio is not None and ratio>=4.5,"stato_manuale":"DA VERIFICARE"})
    checked=[{"browser":x["browser"],"width":x["width"],"pagina":x["pagina"],**t} for x in targets for t in x.get("interventi_fase42",[])]
    targeted=Counter(x["categoria"] for x in checked)
    missing=[x for x in checked if not x["almeno24"]]
    interpreted=[{**x,"valutazione":"POSSIBILE ECCEZIONE INLINE - DA VERIFICARE" if (x.get("contesto") or {}).get("frase_indicativa") else "DA RIESAMINARE"} for x in small]
    # Non trasforma automaticamente l'eccezione inline in conformita.
    if not args.storico:
        require(all("interventi_fase42" in x for x in targets),"Sonde degli interventi assenti")
        require(targeted["guide"]==315 and targeted["faq"]==36 and targeted["checkbox"]==9 and targeted["contatto"]==9 and targeted["footer"]>=9,"Inventario interventi incompleto")
        require(not missing,"Bersagli autonomi corretti ancora sotto 24 CSS px")
        require(len(placeholders)==9 and all(x["soglia_campionata_raggiunta"] for x in placeholders),"Contrasto placeholder sotto soglia o non misurabile")
        require(all((x.get("contesto") or {}).get("frase_indicativa") for x in near),"Prossimita residua senza contesto testuale indicativo")
    else:
        require(len(small)==395 and len(near_cases)==8,"Baseline collaudo 23 non corrispondente")
    conditions=[
        {"voce":"CI: regressioni, inventari e metadati", "stato":"EVIDENZA AUTOMATICA ACQUISITA" if not hard else "DA RIESAMINARE"},
        {"voce":"Registro WCAG, contrasto e applicabilita dei 55 criteri","stato":"APERTO - revisione manuale e tecnologie assistive"},
        {"voce":"Zoom nativo e dispositivi reali","stato":"APERTO"},
        {"voce":"Prestazioni rete reale, INP, metriche sul campo","stato":"APERTO"},
        {"voce":"SEO: anteprime social/editoriali, dominio e indicizzazione reale","stato":"APERTO"},
        {"voce":"Verifica titolare: privacy, contratti hosting/posta e recapiti; prova contatto autorizzata","stato":"APERTO"},
        {"voce":"Hosting, HTTPS, backup e rollback","stato":"APERTO"},
        {"voce":"Autorizzazione merge e pubblicazione","stato":"NON AUTORIZZATO"}]
    result={"fase":"4.2","riferimento_23":{"run":49805774651,"sha256":"7215bfdb1e7d496a0efce8827fa028b08facd449d3f19c8477c4d06b496ebd78"},"storico":args.storico,
        "controlli":{"scenari":review["scenari"],"axe":review["axe"],"registro_manuale":review["registro"]["occorrenze"],"criteri":len(review["criteri_wcag"]),"prestazioni":sum(v["campioni"] for v in review["prestazioni"].values())},
        "bersagli":{"totali":sum(x["totali"] for x in targets),"sotto24":len(small),"scenari_vicinanza":len(near_cases),
           "classificazione_storica":dict(Counter(historical_category(x["pagina"],x) for x in small)) if args.storico else None,
           "interventi":dict(targeted),"interventi_sotto24":missing,"dettaglio_residuo":interpreted},
        "placeholder":placeholders,"condizioni":conditions,"blocchi_tecnici":hard,"conformita_wcag_dichiarata":False,"pubblicazione_autorizzata":False}
    (d/"validazione-finale.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# Validazione finale – Fase 4.2","","Nessuna dichiarazione di conformita WCAG e nessuna autorizzazione al rilascio.","",
      f"Scenari: {review['scenari']}; analisi axe: {review['axe']}; registro manuale: {review['registro']['occorrenze']}.",
      f"Bersagli sotto 24 CSS px: {len(small)}; scenari con vicinanza: {len(near_cases)}; interventi misurati: {len(checked)}; blocchi tecnici: {len(hard)}.","",
      "| Condizione | Stato |","|---|---|"]+[f"| {x['voce']} | {x['stato']} |" for x in conditions]
    (d/"checklist-validazione-finale.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("FASE 4.2",json.dumps({"controlli":result["controlli"],"bersagli":{k:v for k,v in result["bersagli"].items() if k not in ("dettaglio_residuo","interventi_sotto24")},"placeholder_rapporti":[[x["browser"],x["width"],x["rapporto_indicativo"]] for x in placeholders],"blocchi":hard,"rilascio_autorizzato":False},ensure_ascii=False))
    return bool(hard)
if __name__=="__main__":raise SystemExit(main())
