#!/usr/bin/env python3
"""Consolidamento evidenze e controllo integrità; non certifica WCAG né autorizza il rilascio."""
import argparse
import csv
import json
import statistics
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ENGINES=("chromium","firefox","webkit")
WIDTHS=(320,390,1440)
# Inventario A e AA WCAG 2.2, escluso 4.1.1 rimosso; nessuna presunzione di applicabilita.
CRITERIA={
 "A":"1.1.1 1.2.1 1.2.2 1.2.3 1.3.1 1.3.2 1.3.3 1.4.1 1.4.2 2.1.1 2.1.2 2.1.4 2.2.1 2.2.2 2.3.1 2.4.1 2.4.2 2.4.3 2.4.4 2.5.1 2.5.2 2.5.3 2.5.4 3.1.1 3.2.1 3.2.2 3.2.6 3.3.1 3.3.2 3.3.7 4.1.2",
 "AA":"1.2.4 1.2.5 1.3.4 1.3.5 1.4.3 1.4.4 1.4.5 1.4.10 1.4.11 1.4.12 1.4.13 2.4.5 2.4.6 2.4.7 2.4.11 2.5.7 2.5.8 3.1.2 3.2.3 3.2.4 3.3.3 3.3.4 3.3.8 4.1.3"}
def compact(v):return json.dumps(v,ensure_ascii=False,separators=(",",":"))
def selector_key(page,width,rule,target):
 return (page,int(width),rule,compact(target))
def delta(c):
 return [{"pagina":p,"width":w,"regola":r,"target":json.loads(t),"n":n} for (p,w,r,t),n in sorted(c.items())]
def stats(values):
 return {"osservati":len(values),"min":min(values) if values else None,
         "mediana":statistics.median(values) if values else None,"max":max(values) if values else None}
def duplicates(vals):
 return {v:n for v,n in Counter(vals).items() if n>1}
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--dir",type=Path,default=ROOT/".anteprime-collaudo")
 ap.add_argument("--storico",action="store_true",help="Analizza artefatto 22 privo delle nuove sonde")
 args=ap.parse_args();d=args.dir
 p=json.loads((d/"prepubblicazione.json").read_text());a=json.loads((d/"audit-avanzato.json").read_text())
 with (d/"registro-accessibilita.csv").open(encoding="utf-8-sig",newline="") as f:reg=list(csv.DictReader(f,delimiter=";"))
 hard=[]
 def require(ok,label):
  if not ok:hard.append(label)
 rows=p["pages"];names=sorted({r["page"] for r in rows})
 expected={(e,w,n) for e in ENGINES for w in WIDTHS for n in names}
 actual=Counter((r["engine"],r["width"],r["page"]) for r in rows)
 require(len(names)==23 and actual==Counter(expected),"Inventario pagina/browser/viewport non 207 univoci")
 require(all(r.get("status")==200 and "motivo" not in r for r in rows),"Scenario incompleto")
 require(not p["hard_errors"] and not p["external_requests"] and not a["errors"] and not a["accessibility_violations"],"Errori audit o richieste esterne")
 ax=[r for r in rows if "axe" in r]
 require(len(ax)==138 and all(r["width"] in (390,1440) and not r["axe"]["violations"] for r in ax),"Inventario axe o violazioni")
 incomplete={e:Counter(selector_key(r["page"],r["width"],v["id"],t) for r in ax if r["engine"]==e for v in r["axe"]["incomplete"] for t in v["targets"]) for e in ENGINES}
 register=Counter(selector_key(r["pagina"],r["viewport_px"],r["regola_axe"],json.loads(r["selettore_json"])) for r in reg)
 require(register==incomplete["chromium"],"Registro non riconciliato con axe Chromium")
 require(all(r["esito_manuale"]=="DA VERIFICARE" for r in reg),"Registro manuale alterato")
 require(len(reg)==a["matrice_evidenze_wcag22"]["occorrenze_registro_manual"],"Conteggio registro/matrice divergente")
 require(not p["summary"]["pubblicazione_autorizzata"] and not p["summary"]["conformita_wcag_dichiarata"],"Dichiarazione non autorizzata")
 matches={e:{"occorrenze":sum(incomplete[e].values()),"solo_chromium":delta(incomplete["chromium"]-incomplete[e]),"solo_browser":delta(incomplete[e]-incomplete["chromium"])} for e in ENGINES}
 seo=[r for r in rows if r["engine"]=="chromium" and r["width"]==1440]
 seo_info={"sitemap":p["seo_static"],"title_duplicati":duplicates(r["seo"]["title"] for r in seo),
   "description_duplicate":duplicates(compact(r["seo"]["description"]) for r in seo),
   "og_image_assenti":[r["page"] for r in seo if not r["seo"]["og_image"]],
   "og_image_locali_mancanti":[{"pagina":r["page"],**x} for r in seo for x in r["seo_evidenza"]["og_image_locale_esistente"] if not x["esiste"]],
   "issues":[{"pagina":r["page"],"engine":r["engine"],"width":r["width"],"issues":r["seo_evidenza"]["issues"]} for r in rows if r["seo_evidenza"]["issues"]],
   "noindex":[r["page"] for r in seo if r["seo_evidenza"]["noindex"]],
   "jsonld_pagine":[r["page"] for r in seo if r["seo"]["jsonld"]]}
 require(p["seo_static"]=={"sitemap_count":22,"sitemap_unique":True,"robots_sitemap":True},"Inventario sitemap/robots inatteso")
 require(seo_info["noindex"]==["network-professionale.html"],"Stato Network/noindex inatteso")
 require(not seo_info["issues"] and not seo_info["title_duplicati"] and not seo_info["description_duplicate"] and not seo_info["og_image_locali_mancanti"],"Metadati SEO da correggere")
 perf=p["performance_samples"];perfkeys=Counter((r["engine"],r["width"],r["page"],r["attempt"]) for r in perf)
 require(len(perf)==72 and len(perfkeys)==72 and all("performance" in r for r in perf),"Campioni prestazioni incompleti")
 performance={}
 for e in ENGINES:
  m=[r["performance"] for r in perf if r["engine"]==e and "performance" in r]
  performance[e]={"campioni":len(m),"load_ms":stats([x["navigation"]["load_ms"] for x in m if x.get("navigation") and x["navigation"]["load_ms"]>0]),
    "lcp_ms":stats([x["lcp_observed_ms"] for x in m if x["lcp_observed_ms"] is not None]),"cls":stats([x["cls_observed"] for x in m if x["cls_observed"] is not None]),
    "transfer_risorse_bytes":stats([x["resource_transfer_bytes"] for x in m])}
  assets={}
  for x in m:
   for item in x.get("risorse",[]):
    k=item["path"];assets[k]=max(assets.get(k,0),item["encoded"])
  performance[e]["maggiori_risorse_encoded_bytes"]=sorted(assets.items(),key=lambda x:-x[1])[:10]
  require(len(m)==24,"Campioni browser incompleti")
 target_cases=[r for r in rows if "target_size_fase41" in r]
 targets=[{"browser":r["engine"],"width":r["width"],"pagina":r["page"],**r["target_size_fase41"]} for r in target_cases]
 placeholder=[{"browser":r["engine"],"width":r["width"],**r["placeholder_fase41"]} for r in rows if r.get("placeholder_fase41")]
 if not args.storico:
  require(len(targets)==207 and len(placeholder)==9,"Sonde geometriche/placeholder incomplete")
  require(all("risorse" in r["performance"] for r in perf),"Inventario risorse mancante")
 require(len(p["functional"])==6 and not p["summary"]["anomalie_funzioni"],"Regressioni funzionali")
 require(all(r.get("layout",{}).get("horizontal_overflow")==0 and r.get("skip",{}).get("indicativo") and r.get("skip",{}).get("hash_attivo") for r in rows),"Regressione layout/skip")
 matrix={}
 for x in a["matrice_evidenze_wcag22"]["criteri"]:
  for c in x["criterio"].split(" / "):matrix[c]=x["titolo"]
 extra={"1.1.1":"Presenza alt automatica; pertinenza manuale","2.4.2":"Titoli pagina presenti e univoci","3.1.1":"lang presente", "2.5.8":"Geometria indicativa target e distanza, eccezioni manuali" if targets else None}
 criteria=[{"criterio":c,"livello":l,"stato":"EVIDENZA PARZIALE - DA VERIFICARE" if matrix.get(c) or extra.get(c) else "DA VALUTARE APPLICABILITA ED EVIDENZA","evidenza":matrix.get(c) or extra.get(c)} for l,cs in CRITERIA.items() for c in cs.split()]
 layout=[]
 for r in a["pages"]:
  for x in r["layout_fase37"]:
   cand=x.get("diagnostica",{}).get("candidati",[])
   missing=x.get("confronto",{}).get("dettaglio_testi_non_rilevati",[])
   if cand or missing:layout.append({"pagina":r["page"],"viewport":r["viewport"],"scenario":x["scenario"],"candidati":cand,"testi_non_rilevati":missing})
 result={"fase":"4.1","storico":args.storico,"riferimento_22":{"run":49801747016,"sha256":"af8feae5a0940950176a58081e78f81ea3c1b90b6ee6a757e4cadd9d09eb3d6b"},
 "scenari":len(rows),"axe":len(ax),"registro":{"occorrenze":len(reg),"selettori":len({r["selettore_json"] for r in reg}),"tutti_da_verificare":all(r["esito_manuale"]=="DA VERIFICARE" for r in reg),"confronto_browser":matches},
 "seo":seo_info,"prestazioni":performance,"nota_prestazioni":"Loopback senza rete reale; metriche mancanti non sono zero, nessun dato INP o CWV sul campo.",
 "target_size":{"scenari":len(targets),"target_sotto24":sum(len(r["sotto24"]) for r in targets),"scenari_con_vicinanza":sum(any(t["vicini"] for t in r["sotto24"]) for r in targets),"dettagli":targets},
 "placeholder":placeholder,"layout_candidati":layout,"criteri_wcag":criteria,"blocchi":hard,
 "condizioni_residue":["306 occorrenze manuali (o conteggio corrente), valutare criteri e applicabilita","Screen reader reali e zoom nativo","Prestazioni rete/dispositivo rappresentativi","Anteprime social e verifica dominio/hosting/rollback","Validazione titolare, prova contatto autorizzata","Autorizzazione esplicita merge e pubblicazione"],
 "pubblicazione_autorizzata":False,"conformita_wcag_dichiarata":False}
 (d/"riesame-fase41.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
 lines=["# Riesame Fase 4.1 — pre-pubblicazione","",f"Scenari: {len(rows)}; axe: {len(ax)}; blocchi tecnici: {len(hard)}.",f"Registro manuale: {len(reg)} occorrenze; inventario A/AA: {len(criteria)} criteri, senza dichiarazione di conformita.","",
 "## Condizioni residue"]+["- [ ] "+x for x in result["condizioni_residue"]]
 lines+=["","## Registro per criterio","","| Criterio | Livello | Stato |","|---|---|---|"]+[f"| {x['criterio']} | {x['livello']} | {x['stato']} |" for x in criteria]
 (d/"registro-wcag-fase41.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
 print("FASE 4.1",compact({k:result[k] for k in ("scenari","axe","registro","seo","prestazioni","blocchi")}))
 print("TARGET_SIZE",len(targets),result["target_size"]["target_sotto24"],result["target_size"]["scenari_con_vicinanza"],"CRITERI",len(criteria))
 return bool(hard)
if __name__=="__main__":raise SystemExit(main())
