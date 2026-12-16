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

# Fase 3: diagnosi conservativa, non sostituisce la verifica manuale WCAG 2.2 AA.
# Riferimenti: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
#              https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html
CONTRAST_JS = r"""target => {
  const result = {target, stato_manuale: "DA VERIFICARE"};
  if (!Array.isArray(target) || target.length !== 1 || typeof target[0] !== "string")
    return {...result, motivo: "target iframe/shadow o non supportato"};
  let nodes;
  try { nodes = [...document.querySelectorAll(target[0])]; }
  catch (_) { return {...result, motivo: "selettore non CSS"}; }
  result.corrispondenze = nodes.length;
  if (nodes.length !== 1) return {...result, motivo: "target assente o ambiguo"};
  const e = nodes[0], s = getComputedStyle(e);
  const placeholder = e.matches("input,textarea") && !e.value && e.placeholder;
  const direct = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  const style = placeholder ? getComputedStyle(e, "::placeholder") : s;
  result.tipo = e.closest('[aria-hidden="true"]') ? "simbolo aria-hidden: funzione da verificare" :
    placeholder ? "placeholder" : direct ? "testo diretto" : "componente o testo composto";
  result.colore = style.color;
  result.font_px = parseFloat(style.fontSize);
  result.peso = parseFloat(style.fontWeight);
  result.soglia_testo = result.font_px >= 24 || (result.font_px >= 56/3 && result.peso >= 700) ? 3 : 4.5;
  const rgba = str => {
    const m = /^rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d+(?:\.\d+)?))?\s*\)$/.exec(str);
    return m ? [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])] : null;
  };
  const chain = [];
  let bg = null;
  const flags = new Set();
  if (!e.getClientRects().length || s.visibility !== "visible") flags.add("non visibile");
  if (style.opacity !== "1" || style.textShadow !== "none") flags.add("effetto sul testo");
  for (let n=e; n; n=n.parentElement) {
    const a=getComputedStyle(n);
    if (a.opacity !== "1" || a.filter !== "none" || a.backdropFilter !== "none" ||
        a.mixBlendMode !== "normal" || a.maskImage !== "none") flags.add("effetti compositing");
    if (bg === null) {
      chain.push({tag:n.tagName, colore:a.backgroundColor, immagine:a.backgroundImage});
      if (a.backgroundImage !== "none") flags.add("immagine/gradiente");
      if (a.backgroundBlendMode !== "normal") flags.add("fusione sfondo");
      const b=rgba(a.backgroundColor);
      if (!b) flags.add("colore sfondo non supportato");
      else if (b[3] === 1) bg=b;
      else if (b[3] !== 0) flags.add("sfondo semitrasparente");
    }
    for (const p of ["::before","::after"]) {
      const ps=getComputedStyle(n,p);
      if (ps.content !== "none" && ps.content !== "normal" && ps.display !== "none")
        flags.add("pseudo-elementi presenti");
    }
  }
  result.sfondi = chain;
  const fg=rgba(style.color);
  if (!fg || fg[3] !== 1) flags.add("testo non opaco o colore non supportato");
  if (!bg) flags.add("nessuno sfondo opaco esplicito");
  if (!(direct || placeholder) || result.tipo.startsWith("simbolo")) flags.add("funzione o testo composto da classificare");
  if (flags.size) return {...result, motivo: [...flags].sort().join("; ")};
  const lum = c => c.slice(0,3).map(v => {
    v /= 255; return v <= 0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4;
  }).reduce((sum,v,i) => sum + v*[0.2126,0.7152,0.0722][i],0);
  const a=lum(fg), b=lum(bg), ratio=(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
  return {...result, sfondo_opaco: bg, rapporto_css: ratio,
    indicazione: ratio >= result.soglia_testo ? "CSS sopra soglia" : "CSS sotto soglia: prioritario",
    motivo: "misura indicativa, non verifica del rendering, overlay, stati e testo effettivo"};
}"""

def contrast_diagnostics(page, axe):
    rows = []
    for item in axe["incomplete"]:
        if item["id"] != "color-contrast":
            continue
        for target in item["targets"]:
            try:
                rows.append(page.evaluate(CONTRAST_JS, target))
            except Exception as exc:
                rows.append({"target": target, "stato_manuale": "DA VERIFICARE",
                             "motivo": "errore diagnostica: " + type(exc).__name__})
    return rows

def contrast_summary(report):
    rows = [(p["page"], p["viewport"], row) for p in report["pages"]
            for row in p.get("diagnostica_contrasto", [])]
    counts = Counter(json.dumps(row["target"], ensure_ascii=False) for _, _, row in rows)
    return {
        "riferimento_storico": {"run": 46607187916, "tentativo": 2,
            "commit": "e1ac77a077466ab52b111f497bebc2b1825ea163",
            "sha256_zip": "a7dd915490a7102f2ef8f7ea85f4b210c299268b7a8ca1d24418a1042fb92e90",
            "occorrenze": 306, "selettori": 66, "pagine_viewport": 46,
            "violazioni_axe": 0, "errori": 0, "richieste_esterne": 0, "url_storici": 29},
        "occorrenze": len(rows), "selettori": len(counts),
        "priorita": [{"selettore_json": k, "occorrenze": n}
                     for k,n in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))],
        "indicazioni": dict(Counter(row.get("indicazione", "verifica visiva necessaria") for _,_,row in rows)),
        "metodo": "WCAG 1.4.3: 4.5:1 testo normale, 3:1 testo grande. "
                  "WCAG 1.4.11, simboli funzionali e stati interattivi: verifica manuale separata. "
                  "Nessuna riga del registro diventa automaticamente conforme: valutare sfondo effettivo, "
                  "overlay, gradienti, focus, hover, selezione, placeholder e resa visiva."
    }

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
                report["pages"].append({"page":name,"viewport":width,"axe":axe,"metrics":metrics,
                                        "diagnostica_contrasto":contrast_diagnostics(page, axe)})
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
    report["riepilogo_contrasto_fase3"]=contrast_summary(report)
    print("DIAGNOSTICA CONTRASTO",report["riepilogo_contrasto_fase3"]["indicazioni"])
    (OUT/"audit-avanzato.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    write_manual_review(report)
    print("AUDIT",len(report["pages"]),"pagine;",len(report["old_urls"]),"URL storici;",len(report["external_requests"]),"richieste esterne;",report["accessibility_violations"],"violazioni axe per pagina/regola")
    for e in errors: print("ERRORE:",e)
    # Le violazioni confermate bloccano il test; gli esiti incompleti richiedono controllo manuale.
    return bool(errors)
if __name__=="__main__":
    raise SystemExit(main())
