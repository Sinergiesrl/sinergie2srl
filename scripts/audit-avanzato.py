#!/usr/bin/env python3
"""Audit locale: non invia dati, non pubblica, non effettua richieste esterne."""
import json
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from urllib.parse import quote
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".anteprime-collaudo"
OLD = ["profilo-alessandra-fazio/index-sospeso.html","profilo-alessandra-fazio/index.html","profilo-alessandra-fazio/ritratto-network.webp","profilo-alessandra-fazio/ritratto.jpg","profilo-antonio-maio/index-sospeso.html","profilo-arturo-rinaldi/foto-arturo-rinaldi.jpg","profilo-arturo-rinaldi/index-sospeso.html","profilo-arturo-rinaldi/index.html","profilo-arturo-rinaldi/ritratto-network.webp","profilo-giuseppe-bianco/index-sospeso.html","profilo-giuseppe-bianco/index.html","profilo-giuseppe-bianco/ritratto-network.webp","profilo-giuseppe-bianco/ritratto.jpg","profilo-ilaria-cavallin/index-sospeso.html","profilo-ilaria-cavallin/index.html","profilo-ilaria-cavallin/ritratto-network.webp","profilo-ilaria-cavallin/ritratto.jpg","profilo-paolo-terrinoni/index-sospeso.html","profilo-paolo-terrinoni/index.html","profilo-paolo-terrinoni/ritratto-network.webp","profilo-paolo-terrinoni/ritratto.jpg","profilo-pietro-fazio/index.html","profilo-pietro-fazio/pietro-fazio.jpg","profilo-pietro-fazio/ritratto-network.webp","profilo-serena-salvadori/index-sospeso.html","profilo-serena-salvadori/index.html","profilo-serena-salvadori/ritratto-network.webp","profilo-serena-salvadori/ritratto.jpg","profilo-viviana-dortenzio/index.html"]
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
            for name in sorted(p.name for p in ROOT.glob("*.html") if p.name!="promozioni.html"):
                ctx=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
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
                page.add_script_tag(path=str(ROOT/"node_modules/axe-core/axe.min.js"))
                axe=page.evaluate("""async () => {
                    const r=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
                    return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.length}))};
                }""")
                metrics=page.evaluate("""() => {
                  const n=performance.getEntriesByType('navigation')[0], rs=performance.getEntriesByType('resource');
                  return {load_ms:Math.round(n.loadEventEnd),dom_ms:Math.round(n.domContentLoadedEventEnd),resource_count:rs.length,transfer_bytes:rs.reduce((a,r)=>a+r.transferSize,0)+n.transferSize,fonts:[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family),title:document.title,description:document.querySelector('meta[name=description]')?.content||'',lang:document.documentElement.lang,cookies:document.cookie,storage_keys:[...Object.keys(localStorage),...Object.keys(sessionStorage)]};
                }""")
                report["pages"].append({"page":name,"axe":axe,"metrics":metrics})
                if metrics["cookies"] or metrics["storage_keys"]: errors.append(name+": storage o cookie presenti")
                if not metrics["title"] or not metrics["description"] or not metrics["lang"]: errors.append(name+": metadati mancanti")
                for v in axe["violations"]:
                    print("ACCESSIBILITA",name,v["id"],v["impact"],len(v["nodes"]))
                print("RISORSE",name,metrics["resource_count"],metrics["transfer_bytes"],"byte",metrics["load_ms"],"ms")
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
    report["errors"]=errors
    report["accessibility_violations"]=sum(len(p["axe"]["violations"]) for p in report["pages"])
    (OUT/"audit-avanzato.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("AUDIT",len(report["pages"]),"pagine;",len(report["old_urls"]),"URL storici;",len(report["external_requests"]),"richieste esterne;",report["accessibility_violations"],"violazioni axe per pagina/regola")
    for e in errors: print("ERRORE:",e)
    # Le violazioni axe sono registrate per revisione, non dichiarate conformi.
    return bool(errors)
if __name__=="__main__":
    raise SystemExit(main())
