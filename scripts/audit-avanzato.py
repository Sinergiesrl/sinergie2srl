#!/usr/bin/env python3
"""Audit locale: non invia dati, non pubblica, non effettua richieste esterne."""
import json
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from urllib.parse import quote
from collections import Counter
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".anteprime-collaudo"
OLD = ["profilo-alessandra-fazio/index-sospeso.html","profilo-alessandra-fazio/index.html","profilo-alessandra-fazio/ritratto-network.webp","profilo-alessandra-fazio/ritratto.jpg","profilo-antonio-maio/index-sospeso.html","profilo-arturo-rinaldi/foto-arturo-rinaldi.jpg","profilo-arturo-rinaldi/index-sospeso.html","profilo-arturo-rinaldi/index.html","profilo-arturo-rinaldi/ritratto-network.webp","profilo-giuseppe-bianco/index-sospeso.html","profilo-giuseppe-bianco/index.html","profilo-giuseppe-bianco/ritratto-network.webp","profilo-giuseppe-bianco/ritratto.jpg","profilo-ilaria-cavallin/index-sospeso.html","profilo-ilaria-cavallin/index.html","profilo-ilaria-cavallin/ritratto-network.webp","profilo-ilaria-cavallin/ritratto.jpg","profilo-paolo-terrinoni/index-sospeso.html","profilo-paolo-terrinoni/index.html","profilo-paolo-terrinoni/ritratto-network.webp","profilo-paolo-terrinoni/ritratto.jpg","profilo-pietro-fazio/index.html","profilo-pietro-fazio/pietro-fazio.jpg","profilo-pietro-fazio/ritratto-network.webp","profilo-serena-salvadori/index-sospeso.html","profilo-serena-salvadori/index.html","profilo-serena-salvadori/ritratto-network.webp","profilo-serena-salvadori/ritratto.jpg","profilo-viviana-dortenzio/index.html"]
def write_manual_review(report):
    """Export all inconclusive axe targets; an empty register is not certification."""
    import csv
    rows = []
    for page in report["pages"]:
        for item in page["axe"]["incomplete"]:
            for target in item["targets"]:
                rows.append((page["page"], page["viewport"], item["id"],
                             json.dumps(target, ensure_ascii=False),
                             "DA VERIFICARE", "", ""))
    counts = Counter((row[2], row[3]) for row in rows)
    rows.sort(key=lambda row: (-counts[(row[2], row[3])], row[2],
                               row[3], row[0], row[1]))
    with (OUT / "registro-accessibilita.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(("pagina", "viewport_px", "regola_axe", "selettore_json",
                         "esito_manuale", "misura_evidenza", "note"))
        writer.writerows(rows)
    print("REVISIONE MANUALE", len(rows), "occorrenze;", len(counts),
          "coppie regola/selettore; nessuna valutazione manuale automatizzata")

def main():
    OUT.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    Thread(target=server.serve_forever,daemon=True).start()
    origin=f"http://127.0.0.1:{server.server_port}"
    report={"pages":[],"old_urls":[],"external_requests":[]}
    errors=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            names=sorted(p.name for p in ROOT.glob("*.html") if p.name!="promozioni.html")
            for width,name in [(width,name) for width in (390,1440) for name in names]:
                ctx=browser.new_context(viewport={"width":width,"height":844},reduced_motion="reduce")
                page=ctx.new_page()
                def route(r):
                    if r.request.url.startswith(origin+"/"):
                        r.continue_()
                    else:
                        report["external_requests"].append({"page":name,"url":r.request.url})
                        r.abort()
                ctx.route("**/*",route)
                page.goto(origin+"/"+name,wait_until="load")
                page.evaluate("document.fonts.ready")
                metrics=page.evaluate("""() => {
                  const n=performance.getEntriesByType('navigation')[0], rs=performance.getEntriesByType('resource');
                  return {load_ms:Math.round(n.loadEventEnd),dom_ms:Math.round(n.domContentLoadedEventEnd),resource_count:rs.length,transfer_bytes:rs.reduce((a,r)=>a+r.transferSize,0)+n.transferSize,font_resources:rs.filter(r=>/\\.(woff2|ttf)(?:[?#]|$)/i.test(r.name)).map(r=>({path:new URL(r.name).pathname,bytes:r.transferSize})),fonts:[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family),title:document.title,description:document.querySelector('meta[name=description]')?.content||'',lang:document.documentElement.lang,cookies:document.cookie,storage_keys:[...Object.keys(localStorage),...Object.keys(sessionStorage)]};
                }""")
                page.add_script_tag(path=str(ROOT/"node_modules/axe-core/axe.min.js"))
                axe=page.evaluate("""async () => {
                    const r=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
                    return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.length,targets:v.nodes.map(n=>n.target)}))};
                }""")
                report["pages"].append({"page":name,"viewport":width,"axe":axe,"metrics":metrics})
                if not {"DM Sans","Manrope"}.issubset(set(metrics["fonts"])): errors.append(f"{name} {width}: font locali non caricati")
                if not any(r["path"].endswith(".woff2") for r in metrics["font_resources"]): errors.append(f"{name} {width}: font WOFF2 non caricati")
                unsafe=page.locator('a[target="_blank"]').evaluate_all("""links => links.filter(a=>!a.relList.contains("noopener")&&!a.relList.contains("noreferrer")).length""")
                if unsafe: errors.append(f"{name} {width}: collegamenti target blank senza protezione")
                if metrics["cookies"] or metrics["storage_keys"]: errors.append(name+": storage o cookie presenti")
                if not metrics["title"] or not metrics["description"] or not metrics["lang"]: errors.append(name+": metadati mancanti")
                for v in axe["violations"]:
                    print("ACCESSIBILITA",name,width,v["id"],v["impact"],len(v["nodes"]))
                print("RISORSE",name,width,metrics["resource_count"],metrics["transfer_bytes"],"byte",metrics["load_ms"],"ms")
                ctx.close()
            ctx=browser.new_context()
            for p in OLD:
                res=ctx.request.get(origin+"/"+quote(p))
                report["old_urls"].append({"path":p,"status":res.status})
                if res.status!=404: errors.append("URL storico ancora disponibile: "+p)
            ctx.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    if report["external_requests"]:
        errors.append("Richieste esterne automatiche rilevate")
    report["accessibility_violations"]=sum(len(p["axe"]["violations"]) for p in report["pages"])
    if report["accessibility_violations"]: errors.append("Violazioni axe rilevate: "+str(report["accessibility_violations"]))
    for key in ("title","description"):
        counts=Counter(p["metrics"][key] for p in report["pages"] if p["viewport"]==390)
        if any(n>1 for n in counts.values()): errors.append("Metadati duplicati: "+key)
    report["errors"]=errors
    (OUT/"audit-avanzato.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    write_manual_review(report)
    print("AUDIT",len(report["pages"]),"pagine;",len(report["old_urls"]),"URL storici;",len(report["external_requests"]),"richieste esterne;",report["accessibility_violations"],"violazioni axe per pagina/regola")
    for e in errors: print("ERRORE:",e)
    # Le violazioni confermate bloccano il test; gli esiti incompleti richiedono controllo manuale.
    return bool(errors)
if __name__=="__main__":
    raise SystemExit(main())
