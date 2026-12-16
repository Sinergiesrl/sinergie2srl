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

# Fase 3.1 — campionamento del fondo renderizzato dietro i glifi.
# W3C G18/G145: https://www.w3.org/WAI/WCAG21/Techniques/general/G18
# Le acquisizioni sono locali, temporanee e non modificano i file del sito.
import base64

RENDER_CHECK_JS = r"""e => {
  const s = getComputedStyle(e);
  const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  if (!own || e.children.length || e.closest('[aria-hidden="true"]'))
    return {motivo:"testo misto, simbolo o funzione da verificare separatamente"};
  if (s.textShadow !== "none" || s.webkitTextStrokeWidth !== "0px")
    return {motivo:"ombra o contorno del testo: controllo visivo"};
  if (s.backgroundClip.includes("text") || s.webkitBackgroundClip.includes("text"))
    return {motivo:"sfondo ritagliato sul testo"};
  for (let n=e;n;n=n.parentElement) {
    const a=getComputedStyle(n);
    if (a.opacity !== "1" || a.filter !== "none" || a.backdropFilter !== "none" ||
        a.mixBlendMode !== "normal" || a.maskImage !== "none")
      return {motivo:"compositing non isolabile"};
    for (const pseudo of ["::before","::after"]) {
      const ps=getComputedStyle(n,pseudo);
      if (ps.content !== "none" && ps.content !== "normal" && ps.display !== "none")
        return {motivo:"pseudo-elemento da verificare"};
    }
  }
  const m=/^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/.exec(s.webkitTextFillColor);
  const b=e.getBoundingClientRect();
  if (!m || s.visibility !== "visible" || !b.width || !b.height ||
      b.width > 1500 || b.height > 700) return {motivo:"geometria o colore non supportato"};
  return {fg:m.slice(1).map(Number),font_px:parseFloat(s.fontSize),peso:parseFloat(s.fontWeight)};
}"""

# Il confronto bianco/nero isola il glifo anche quando il testo originale è invisibile.
# La cattura trasparente conserva il fondo; le catture originali verificano stabilità.
COMPARE_PIXELS_JS = r"""({images,fg,threshold}) => {
  if (images.length !== 5) throw Error("acquisizioni incomplete");
  const [normal,white,black,bg,after]=images;
  if (images.some(i=>i.width!==normal.width||i.height!==normal.height))
    return {motivo:"geometria variata tra acquisizioni"};
  const lum = c => c.slice(0,3).map(v => {
    v /= 255; return v <= 0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4;
  }).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
  const fl=lum(fg), ratios=[];
  let core=0, mismatch=0, unstable=0, anomalous=0, edge=0, weak=0, worst=null;
  for(let i=0;i<normal.data.length;i+=4){
    const d=[0,1,2].map(c=>white.data[i+c]-black.data[i+c]);
    if ([0,1,2].some(c=>normal.data[i+c]!==after.data[i+c])) unstable++;
    // Il bordo antialias può avere copertura diversa fra canali RGB.
    // Una differenza positiva rilevabile basta a localizzare il glifo;
    // non si usa il colore attenuato del bordo come colore del testo.
    // Rifiutare invece inversioni significative e fondi non stabili.
    if (Math.min(...d)<-12) {anomalous++;continue;}
    if (Math.max(...d)<16) {
      if (Math.max(...d)>0) weak++;
      if ([0,1,2].some(c=>Math.abs(normal.data[i+c]-bg.data[i+c])>24)) anomalous++;
      continue;
    }
    if (Math.min(...d)<245) edge++;
    if (Math.min(...d)>=245){
      core++;
      if ([0,1,2].some(c=>Math.abs(normal.data[i+c]-fg[c])>12)) mismatch++;
    }
    const rgb=[bg.data[i],bg.data[i+1],bg.data[i+2]];
    const alpha=bg.data[i+3];
    if(alpha!==255){anomalous++;continue;}
    const bl=lum(rgb), ratio=(Math.max(fl,bl)+.05)/(Math.min(fl,bl)+.05);
    ratios.push(ratio);
    if (!worst || ratio<worst.rapporto) worst={rapporto:ratio,sfondo_rgb:rgb,
      x_css:(i/4)%normal.width,y_css:Math.floor(i/4/normal.width)};
  }
  const detail={pixel_glifo:ratios.length,pixel_nucleo:core,pixel_anomali:anomalous,
    pixel_nucleo_non_coerenti:mismatch,pixel_instabili:unstable,
    pixel_bordo_antialias:edge,pixel_deboli_esclusi:weak,
    larghezza:normal.width,altezza:normal.height};
  if (unstable || core<5 || mismatch || anomalous || !worst)
    return {...detail,motivo:"maschera, stabilità o colore renderizzato non sufficientemente affidabili"};
  ratios.sort((a,b)=>a-b);
  return {...detail, minimo:worst, massimo:ratios[ratios.length-1],
    percentile_05:ratios[Math.floor((ratios.length-1)*.05)], soglia_testo:threshold,
    pixel_sotto_soglia:ratios.filter(r=>r<threshold).length,
    indicazione:worst.rapporto < threshold ? "campione sotto soglia: prioritario" :
      "campione sopra soglia: riesame manuale"};
}"""

DECODE_IMAGES_JS = r"""async ({pngs,fg,threshold}) => {
  const images=[];
  for (const png of pngs) {
    const bytes=Uint8Array.from(atob(png),c=>c.charCodeAt(0));
    const image=await createImageBitmap(new Blob([bytes],{type:"image/png"}));
    const canvas=document.createElement("canvas");
    canvas.width=image.width;canvas.height=image.height;
    const ctx=canvas.getContext("2d",{willReadFrequently:true});
    ctx.drawImage(image,0,0);image.close();
    images.push(ctx.getImageData(0,0,canvas.width,canvas.height));
  }
  return (COMPARE_PIXELS_FN)({images,fg,threshold});
}""".replace("COMPARE_PIXELS_FN",COMPARE_PIXELS_JS)

def rendered_sample(page, target, segment_mode=False, threshold_override=None, fixed_capture=None):
    """Restituisce dati e PNG originali/fondo; mai un esito di conformità."""
    result={"target":target,"stato_manuale":"DA VERIFICARE"}
    if len(target)!=1 or not isinstance(target[0],str):
        return {**result,"motivo":"target non supportato"}, None
    loc=page.locator(target[0])
    if loc.count()!=1:
        return {**result,"motivo":"target assente o ambiguo"}, None
    if fixed_capture is None:
        loc.scroll_into_view_if_needed(timeout=5000)
    config=loc.evaluate(RENDER_CHECK_JS_SEGMENT if segment_mode else RENDER_CHECK_JS)
    if "motivo" in config:
        return {**result,**config}, None
    fg=config["fg"]
    threshold=3 if config["font_px"]>=24 or (config["font_px"]>=56/3 and config["peso"]>=700) else 4.5
    if threshold_override is not None:
        threshold=threshold_override
    original_style=loc.get_attribute("style")
    def capture():
        if fixed_capture is not None:
            return fixed_capture()
        return loc.screenshot(timeout=5000, animations="disabled", scale="css", caret="hide")
    normal=capture()
    try:
        # Non cambiare 'color': gli sfondi o bordi currentColor devono restare identici.
        loc.evaluate("(e)=>e.style.setProperty('transition','none','important')")
        captures=[]
        for color in ("rgb(255,255,255)","rgb(0,0,0)","transparent"):
            loc.evaluate("(e,c)=>e.style.setProperty('-webkit-text-fill-color',c,'important')",color)
            captures.append(capture())
    finally:
        loc.evaluate("(e,v)=>{if(v===null)e.removeAttribute('style');else e.setAttribute('style',v)}",original_style)
    after=capture()
    pngs=[normal,*captures,after]
    evidence=page.evaluate(DECODE_IMAGES_JS,{"pngs":[base64.b64encode(x).decode("ascii") for x in pngs],
                                            "fg":fg,"threshold":threshold})
    return {**result,"testo_rgb":fg,**evidence}, (normal,captures[2])

def rendered_diagnostics(page, rows, evidence_prefix, budget):
    results=[]
    for row in rows:
        if "immagine/gradiente" not in row.get("motivo",""):
            continue
        target=row["target"]
        try:
            result,pngs=rendered_sample(page,target)
            if pngs and "minimo" in result:
                # Conservare un massimo di 12 coppie prioritarie e 4 di controllo.
                below=result["indicazione"].startswith("campione sotto")
                slot=0 if below else 1
                if budget[slot]>0:
                    budget[slot]-=1
                    prefix=f"contrasto-{evidence_prefix}-{len(results)+1:03d}"
                    filenames=[prefix+"-originale.png",prefix+"-sfondo.png"]
                    for filename,png in zip(filenames,pngs):
                        (OUT/filename).write_bytes(png)
                    result["evidenze_png"]=filenames
            results.append(result)
        except Exception as exc:
            results.append({"target":target,"stato_manuale":"DA VERIFICARE",
                            "motivo":"campionamento non riuscito: "+type(exc).__name__})
    return results

def rendered_summary(report):
    rows=[r for p in report["pages"] for r in p.get("campioni_sfondo_fase31",[])]
    return {"riferimento_collaudo_12":{"run":49763499014,
        "commit":"0dcee61bda321934deb2e5a811b9b0f196cb0279",
        "sha256_zip":"d6368f7526a53c31c2675704a117855c7b37922fc8efd8018e803a016ad09ff1",
        "occorrenze":306,"selettori":66,"immagini_gradienti":204,
        "css_sopra_soglia":2,"verifica_visiva":304,"violazioni_axe":0,"errori":0,
        "pagine_viewport":46,"url_storici":29,"richieste_esterne":0},
        "riferimento_collaudo_13":{"run":49765540027,"commit":"7974f109341672cf1e2ef130eafc09ffe66ba782",
            "esito":"failure self-test maschera; controlli statici e browser preesistenti superati",
            "pixel_nucleo":1217,"pixel_classificati_anomali":1209},
        "target_immagini_gradienti":len(rows),
        "indicazioni":dict(Counter(r.get("indicazione","non misurabile") for r in rows)),
        "motivi_non_misurabili":dict(Counter(r.get("motivo","non specificato") for r in rows if "minimo" not in r)),
        "metodo":"Acquisizioni PNG a scala CSS: maschera glifi bianco/nero, testo trasparente per il fondo, "
                 "stabilita tra originale e ripristino; bordi antialias a copertura positiva inclusi, "
                 "pixel deboli esclusi e conteggiati. Rapporto con colore CSS non arrotondato; "
                 "minimo sui pixel rilevati. Stato normale, viewport 390/1440, non esaustivo. "
                 "Ricontrollare casi limite, testo misto, simboli, ombre, altri stati e sfondi dinamici."}

def selftest_rendered(browser):
    context=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
    try:
        page=context.new_page()
        page.set_content("""<style>p{font:700 26px Arial;padding:12px;
        background:linear-gradient(white,white);margin:10px}
        #ok{color:black} #low{color:white}</style>
        <p id="ok">TESTO LEGGIBILE</p><p id="low">TESTO INVISIBILE</p>""")
        page.evaluate("document.fonts.ready")
        for selector,expected in (("#ok",21),("#low",1)):
            data,_=rendered_sample(page,[selector])
            if abs(data.get("minimo",{}).get("rapporto",-1)-expected)>0.01:
                raise RuntimeError("Self-test campionamento non valido: "+selector+" "+str(data))
        print("SELF-TEST FASE 3.1: rapporti 21:1 e 1:1 verificati")
    finally:
        context.close()

# Fase 3.2 — baseline verificata del collaudo 14, senza chiusure automatiche.
RESIDUAL_14 = json.loads(r'''[
  [
    "budget-costo-personale.html",
    390,
    [
      "h1"
    ],
    "maschera, stabilità o colore renderizzato non sufficientemente affidabili",
    {
      "pixel_nucleo": 5147,
      "pixel_instabili": 5,
      "pixel_anomali": 0,
      "pixel_nucleo_non_coerenti": 0
    }
  ],
  [
    "chi-siamo.html",
    390,
    [
      ".quote-panel > .eyebrow"
    ],
    "maschera, stabilità o colore renderizzato non sufficientemente affidabili",
    {
      "pixel_nucleo": 153,
      "pixel_instabili": 1073,
      "pixel_anomali": 0,
      "pixel_nucleo_non_coerenti": 0
    }
  ],
  [
    "chi-siamo.html",
    390,
    [
      ".quote-panel > h3"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "chi-siamo.html",
    390,
    [
      ".quote-panel > p"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "chi-siamo.html",
    390,
    [
      ".text-link"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "chi-siamo.html",
    390,
    [
      ".text-link > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "guide-e-consigli.html",
    390,
    [
      "h1"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".home-hero-in > .eyebrow"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    390,
    [
      "h1"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".home-hero-in > p:nth-child(3)"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".hero-reassurance"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".audience-card[href=\"servizi.html#servizi-imprese\"] > strong"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".audience-card[href=\"servizi.html#servizi-imprese\"] > strong > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".audience-card[href=\"servizi.html#servizi-privati\"] > strong"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    390,
    [
      ".audience-card[href=\"servizi.html#servizi-privati\"] > strong > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "network-professionale.html",
    390,
    [
      "#network-title"
    ],
    "maschera, stabilità o colore renderizzato non sufficientemente affidabili",
    {
      "pixel_nucleo": 5578,
      "pixel_instabili": 4,
      "pixel_anomali": 0,
      "pixel_nucleo_non_coerenti": 0
    }
  ],
  [
    "servizi.html",
    390,
    [
      ".hero-buttons > a[href$=\"#servizi-privati\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    390,
    [
      "a[href$=\"#servizi-privati\"] > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    390,
    [
      ".hero-buttons > a[href$=\"#servizi-trasversali\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    390,
    [
      "a[href$=\"#servizi-trasversali\"] > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "chi-siamo.html",
    1440,
    [
      ".quote-panel > h3"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "chi-siamo.html",
    1440,
    [
      ".quote-panel > p"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "chi-siamo.html",
    1440,
    [
      ".text-link"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "chi-siamo.html",
    1440,
    [
      ".text-link > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "guide-e-consigli.html",
    1440,
    [
      "h1"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".home-hero-in > .eyebrow"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    1440,
    [
      "h1"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".home-hero-in > p:nth-child(3)"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".hero-reassurance"
    ],
    "ombra o contorno del testo: controllo visivo",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".audience-card[href=\"servizi.html#servizi-imprese\"] > strong"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".audience-card[href=\"servizi.html#servizi-imprese\"] > strong > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".audience-card[href=\"servizi.html#servizi-privati\"] > strong"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "index.html",
    1440,
    [
      ".audience-card[href=\"servizi.html#servizi-privati\"] > strong > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    1440,
    [
      ".hero-buttons > a[href$=\"#servizi-privati\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    1440,
    [
      "a[href$=\"#servizi-privati\"] > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    1440,
    [
      ".hero-buttons > a[href$=\"#servizi-trasversali\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ],
  [
    "servizi.html",
    1440,
    [
      "a[href$=\"#servizi-trasversali\"] > span[aria-hidden=\"true\"]"
    ],
    "testo misto, simbolo o funzione da verificare separatamente",
    {}
  ]
]''')
RESIDUAL_INSPECT_JS = r"""e => {
  const visual = n => {
    const s=getComputedStyle(n);
    return {colore:s.color,riempimento:s.webkitTextFillColor,font_px:s.fontSize,
      peso:s.fontWeight,ombra:s.textShadow,contorno:s.webkitTextStrokeWidth,
      sfondo:s.backgroundColor,immagine:s.backgroundImage,
      opacita:s.opacity,ruolo:n.getAttribute("role"),aria_hidden:n.getAttribute("aria-hidden")};
  };
  const chain=[];
  for(let n=e;n;n=n.parentElement) chain.push({tag:n.tagName,classe:n.className?.baseVal??String(n.className),...visual(n)});
  const walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
  const runs=[];
  for(let n=walker.nextNode();n;n=walker.nextNode()){
    if(!n.textContent.trim())continue;
    const owner=n.parentElement;
    const r=document.createRange();r.selectNodeContents(n);
    const rects=[...r.getClientRects()].filter(b=>b.width&&b.height).map(b=>({
      x:b.x,y:b.y,larghezza:b.width,altezza:b.height}));
    runs.push({testo:n.textContent.trim(),tag:owner.tagName,rects,
      antenato_aria_hidden:!!owner.closest('[aria-hidden="true"]'),...visual(owner)});
  }
  const action=e.closest('a,button,[role="button"],[role="link"]');
  return {tag:e.tagName,testo:e.innerText,aria_hidden:!!e.closest('[aria-hidden="true"]'),
    azione_antenata:action?{tag:action.tagName,testo:action.innerText,aria_label:action.getAttribute('aria-label')}:null,
    stili:visual(e),sfondi_antenati:chain,segmenti_testo:runs,
    nota:"Segmenti e ruoli DOM sono indizi, non giudizi sulla funzione o sul contrasto."};
}"""

def residual_evidence(page,name,width):
    results=[]
    for p,w,target,reason,prior in RESIDUAL_14:
        if p!=name or w!=width:
            continue
        entry={"target":target,"motivo_collaudo14":reason,"contatori_collaudo14":prior,
               "stato_manuale":"DA VERIFICARE"}
        try:
            loc=page.locator(target[0])
            if loc.count()!=1:
                entry["motivo"]="target assente o ambiguo"
            else:
                loc.scroll_into_view_if_needed(timeout=5000)
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(150)
                entry["diagnostica_dom"]=loc.evaluate(RESIDUAL_INSPECT_JS)
                filename=f"residuo14-{Path(name).stem}-{width}-{len(results)+1:02d}.png"
                loc.screenshot(path=str(OUT/filename),timeout=5000,animations="disabled",scale="css",caret="hide")
                entry["evidenza_png"]=filename
                if prior:
                    # Ripetere solo i tre target precedentemente instabili, senza allentare la maschera.
                    attempt,_=rendered_sample(page,target)
                    entry["nuovo_campionamento"]=attempt
                elif "ombra" in reason:
                    entry["prossima_verifica"]="Misurare contrasto e contributo dell'ombra sul fondo reale senza rimuoverla."
                else:
                    entry["prossima_verifica"]="Valutare separatamente segmenti testuali e simboli funzionali; aria-hidden non dimostra decoratività."
        except Exception as exc:
            entry["motivo"]="acquisizione residuo non riuscita: "+type(exc).__name__
        results.append(entry)
    return results

def footnote_regression(page,width,errors):
    target=[".network-maintenance-footnote"]
    result={"target":target,"viewport":width,"soglia":4.5,
            "rapporto_collaudo14":{390:4.247924127908158,1440:4.28499799991776}[width],
            "stato_manuale":"DA VERIFICARE"}
    try:
        # Guardia esplicita, indipendente dalle segnalazioni correnti di axe.
        for _ in range(2):
            page.wait_for_timeout(150)
            measure,pngs=rendered_sample(page,target)
            if "minimo" in measure:
                break
        result.update(measure)
        if pngs:
            filenames=[f"regressione-footnote-{width}-originale.png",f"regressione-footnote-{width}-sfondo.png"]
            for filename,png in zip(filenames,pngs):
                (OUT/filename).write_bytes(png)
            result["evidenze_png"]=filenames
        ratio=measure.get("minimo",{}).get("rapporto")
        result["test_regressione"]="SUPERATO" if ratio is not None and ratio>=4.5 else "FALLITO"
    except Exception as exc:
        result.update({"test_regressione":"FALLITO","motivo":"errore campionamento "+type(exc).__name__})
    if result["test_regressione"]!="SUPERATO":
        errors.append(f"Network footnote {width}: contrasto renderizzato assente o sotto 4.5:1")
    return result

def phase32_summary(report):
    checks=[p["regressione_footnote"] for p in report["pages"] if "regressione_footnote" in p]
    rows=[r for p in report["pages"] for r in p.get("residui_collaudo14",[])]
    return {"riferimento_collaudo14":{"run":49773125056,"commit":"3c9cb1b2277a2d4d58516d3ba3ec9e356dbbd363",
            "sha256_zip":"bad4889876424957d4fe409c14fbb477ae304a5eac5568be8f961f76e0684749",
            "occorrenze":306,"selettori":66,"target_sfondo":204,"campioni_sopra":165,"campioni_sotto":2,
            "residui":37,"violazioni_axe":0,"errori":0},
        "regressione_footnote":checks,"residui_attesi":len(RESIDUAL_14),"residui_registrati":len(rows),
        "residui_con_dom":sum("diagnostica_dom" in r for r in rows),
        "residui_con_png":sum("evidenza_png" in r for r in rows),
        "ricampionati":len([r for r in rows if "nuovo_campionamento" in r]),
        "ricampionamenti_misurabili":sum("minimo" in r.get("nuovo_campionamento",{}) for r in rows),
        "motivi_storici":dict(Counter(r["motivo_collaudo14"] for r in rows)),
        "nota":"Esiti manuali conservati; verifica della nota indipendente da axe, in stato normale e nelle due viewport."}

# Fase 3.3: inventario esatto del collaudo 15, al netto dei ricampionamenti riusciti.
RESIDUAL_15=json.loads(r'''[["chi-siamo.html",390,[".quote-panel > h3"],"ombra o contorno del testo: controllo visivo"],["chi-siamo.html",390,[".quote-panel > p"],"ombra o contorno del testo: controllo visivo"],["chi-siamo.html",390,[".text-link"],"testo misto, simbolo o funzione da verificare separatamente"],["chi-siamo.html",390,[".text-link > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["guide-e-consigli.html",390,["h1"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",390,[".home-hero-in > .eyebrow"],"ombra o contorno del testo: controllo visivo"],["index.html",390,["h1"],"ombra o contorno del testo: controllo visivo"],["index.html",390,[".home-hero-in > p:nth-child(3)"],"ombra o contorno del testo: controllo visivo"],["index.html",390,[".hero-reassurance"],"ombra o contorno del testo: controllo visivo"],["index.html",390,[".audience-card[href=\"servizi.html#servizi-imprese\"] > strong"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",390,[".audience-card[href=\"servizi.html#servizi-imprese\"] > strong > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",390,[".audience-card[href=\"servizi.html#servizi-privati\"] > strong"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",390,[".audience-card[href=\"servizi.html#servizi-privati\"] > strong > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["parliamone.html",390,["h1"],"maschera, stabilità o colore renderizzato non sufficientemente affidabili"],["servizi.html",390,[".hero-buttons > a[href$=\"#servizi-privati\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",390,["a[href$=\"#servizi-privati\"] > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",390,[".hero-buttons > a[href$=\"#servizi-trasversali\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",390,["a[href$=\"#servizi-trasversali\"] > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["chi-siamo.html",1440,[".quote-panel > h3"],"ombra o contorno del testo: controllo visivo"],["chi-siamo.html",1440,[".quote-panel > p"],"ombra o contorno del testo: controllo visivo"],["chi-siamo.html",1440,[".text-link"],"testo misto, simbolo o funzione da verificare separatamente"],["chi-siamo.html",1440,[".text-link > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["guide-e-consigli.html",1440,["h1"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",1440,[".home-hero-in > .eyebrow"],"ombra o contorno del testo: controllo visivo"],["index.html",1440,["h1"],"ombra o contorno del testo: controllo visivo"],["index.html",1440,[".home-hero-in > p:nth-child(3)"],"ombra o contorno del testo: controllo visivo"],["index.html",1440,[".hero-reassurance"],"ombra o contorno del testo: controllo visivo"],["index.html",1440,[".audience-card[href=\"servizi.html#servizi-imprese\"] > strong"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",1440,[".audience-card[href=\"servizi.html#servizi-imprese\"] > strong > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",1440,[".audience-card[href=\"servizi.html#servizi-privati\"] > strong"],"testo misto, simbolo o funzione da verificare separatamente"],["index.html",1440,[".audience-card[href=\"servizi.html#servizi-privati\"] > strong > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",1440,[".hero-buttons > a[href$=\"#servizi-privati\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",1440,["a[href$=\"#servizi-privati\"] > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",1440,[".hero-buttons > a[href$=\"#servizi-trasversali\"]"],"testo misto, simbolo o funzione da verificare separatamente"],["servizi.html",1440,["a[href$=\"#servizi-trasversali\"] > span[aria-hidden=\"true\"]"],"testo misto, simbolo o funzione da verificare separatamente"]]''')
RENDER_CHECK_JS_SEGMENT=RENDER_CHECK_JS.replace(
    'if (!own || e.children.length || e.closest(\'[aria-hidden="true"]\'))',
    'if (!own)')
SEGMENT_OWNERS_JS = r"""e => {
  const walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT), members=new Map();
  for(let n=walker.nextNode();n;n=walker.nextNode()){
    const text=n.textContent.trim();
    if(!text)continue;
    const owner=n.parentElement,range=document.createRange();range.selectNodeContents(n);
    if(![...range.getClientRects()].some(b=>b.width&&b.height))continue;
    if(!members.has(owner)){
      const path=[];
      for(let v=owner;v!==e;v=v.parentElement)
        path.unshift([...v.parentElement.children].indexOf(v)+1);
      const s=getComputedStyle(owner),action=owner.closest('a,button,[role="button"],[role="link"]');
      const hidden=!!owner.closest('[aria-hidden="true"]');
      members.set(owner,{path,testi:[],aria_hidden:hidden,ombra:s.textShadow,
        contorno:s.webkitTextStrokeWidth,azione:action?{
          tag:action.tagName,testo:action.innerText,aria_label:action.getAttribute('aria-label'),
          href:action.getAttribute('href')}:null});
    }
    members.get(owner).testi.push(text);
  }
  return [...members.values()];
}"""

def segment_probe(page,selector,owner,fixed_capture=None):
    # Le modifiche sono temporanee; non toccare layout, color o file del sito.
    loc=page.locator(selector)
    info={"selettore":selector,**owner,"stato_manuale":"DA VERIFICARE"}
    if loc.count()!=1:
        return {**info,"motivo":"target segmento ambiguo"},None
    if fixed_capture is None:
        loc.scroll_into_view_if_needed(timeout=5000)
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(120)
    def capture():
        return fixed_capture() if fixed_capture is not None else loc.screenshot(timeout=5000,animations="disabled",scale="css",caret="hide")
    original=capture()
    if fixed_capture is not None:
        info["stabilita_prima"]=pixel_diff(page,original,capture())
        if not info["stabilita_prima"].get("identico"):
            return {**info,"motivo":"viewport instabile prima della misura"},(original,None)
    saved=loc.evaluate("""e=>[e,...e.querySelectorAll('*')].map(n=>({
      style:n.getAttribute('style'),fill:getComputedStyle(n).webkitTextFillColor,
      shadow:getComputedStyle(n).textShadow}))""")
    shadow=owner["ombra"]!="none"
    # Congelare fill/ombra dei discendenti prima di cambiare il fill del proprietario:
    # le frecce o i segmenti con altro colore non entrano nella sua maschera.
    try:
        loc.evaluate("""(e,rows)=>{
          const nodes=[e,...e.querySelectorAll('*')];
          if(nodes.length!==rows.length)throw Error('DOM variato');
          for(let i=1;i<nodes.length;i++){
            nodes[i].style.setProperty('-webkit-text-fill-color',rows[i].fill,'important');
            nodes[i].style.setProperty('text-shadow',rows[i].shadow,'important');
          }
          e.style.setProperty('text-shadow','none','important');
        }""",saved)
        result,pngs=rendered_sample(page,[selector],segment_mode=True,
                                     threshold_override=3 if owner["aria_hidden"] else None, fixed_capture=fixed_capture)
    finally:
        loc.evaluate("""(e,rows)=>{
          const nodes=[e,...e.querySelectorAll('*')];
          if(nodes.length!==rows.length)throw Error('DOM variato durante ripristino');
          nodes.forEach((n,i)=>{const a=rows[i].style;
          if(a===null)n.removeAttribute('style');else n.setAttribute('style',a);});
        }""",saved)
    restored=capture()
    info["originale_ripristinato_identico"]=original==restored
    if not info["originale_ripristinato_identico"]:
        info["differenza_ripristino"]=pixel_diff(page,original,restored)
        info["originale_ripristinato_identico"]=bool(info["differenza_ripristino"].get("identico"))
    if not info["originale_ripristinato_identico"]:
        if fixed_capture is not None:
            # Evidenze diagnostiche, MAI promosse a misura valida.
            info["misura_non_validata"]=result
            info["ripristino_png_base64"]=base64.b64encode(restored).decode("ascii")
        return {**info,"motivo":"rendering originale non identico dopo ripristino"},(original,None)
    info.update({"tipo_misura":"base senza ombra (non equivale a contrasto originale)" if shadow else "segmento isolato",
                 "soglia_simbolo_indicativa":3 if owner["aria_hidden"] else None,
                 "risultato":result})
    if owner["aria_hidden"]:
        info["nota"]="Simbolo glyph valutato a 3:1 solo come ipotesi funzionale: verificare ridondanza e nome accessibile."
    if shadow:
        info["nota_ombra"]="Sotto soglia senza ombra non prova violazione; sopra soglia è solo evidenza di base."
    return info,(original,pngs[1] if pngs else None)

def review_phase33(page,name,width):
    results=[]
    for p,w,target,reason in RESIDUAL_15:
        if p!=name or w!=width:continue
        row={"target":target,"motivo_collaudo15":reason,"stato_manuale":"DA VERIFICARE","segmenti":[]}
        stem=f"fase33-{Path(name).stem}-{width}-{len(results)+1:02d}"
        try:
            loc=page.locator(target[0])
            if loc.count()!=1:raise RuntimeError("target assente o ambiguo")
            loc.scroll_into_view_if_needed(timeout=5000)
            page.wait_for_timeout(180)
            original=stem+"-originale.png"
            loc.screenshot(path=str(OUT/original),timeout=5000,animations="disabled",scale="css",caret="hide")
            row["evidenza_png"]=original
            row["diagnostica_dom"]=loc.evaluate(RESIDUAL_INSPECT_JS)
            if "maschera" in reason:
                row["ricampionamenti"]=[]
                for attempt in range(3):
                    page.wait_for_timeout(150*(attempt+1))
                    sample,pngs=rendered_sample(page,target)
                    row["ricampionamenti"].append(sample)
                    if "minimo" in sample:
                        if pngs:
                            names=[stem+"-retry-originale.png",stem+"-retry-sfondo.png"]
                            for filename,png in zip(names,pngs):(OUT/filename).write_bytes(png)
                            row["evidenze_retry"]=names
                        break
            else:
                owners=loc.evaluate(SEGMENT_OWNERS_JS)
                if not owners:row["motivo"]="nessun segmento testuale visibile"
                for i,owner in enumerate(owners,1):
                    selector=target[0]+"".join(f" > :nth-child({n})" for n in owner["path"])
                    try:
                        result,pngs=segment_probe(page,selector,owner)
                        if pngs:
                            names=[stem+f"-seg{i}-originale.png",stem+f"-seg{i}-sfondo.png"]
                            saved=[]
                            for filename,png in zip(names,pngs):
                                if png is not None:
                                    (OUT/filename).write_bytes(png);saved.append(filename)
                            result["evidenze_png"]=saved
                        row["segmenti"].append(result)
                    except Exception as exc:
                        row["segmenti"].append({**owner,"stato_manuale":"DA VERIFICARE",
                                                 "motivo":"errore segmento "+type(exc).__name__})
        except Exception as exc:row["motivo"]="errore evidenza "+type(exc).__name__
        results.append(row)
    return results

def phase33_summary(report):
    rows=[r for p in report["pages"] for r in p.get("residui_collaudo15",[])]
    segments=[s for r in rows for s in r["segmenti"]]
    return {"riferimento_collaudo15":{"run":49774230305,
      "commit":"9173925b1dd9f9a1cf9e258d4b03e987a7506525",
      "sha256_zip":"1222d351cb87e352b554ff8d883f5280ff6a51f7986c90e61929030e37f54978",
      "occorrenze":306,"selettori":66,"target_sfondo":204,"misurati_sopra":169,"residui":35,
      "nota_network_mobile":5.165356491614754,"nota_network_desktop":5.210437279238989,
      "violazioni_axe":0,"errori":0},
      "residui_attesi":len(RESIDUAL_15),"residui_registrati":len(rows),
      "residui_con_dom":sum("diagnostica_dom" in r for r in rows),
      "residui_con_png":sum("evidenza_png" in r for r in rows),
      "segmenti":len(segments),
      "indicazioni_segmenti":dict(Counter(s.get("risultato",{}).get("indicazione","non misurabile") for s in segments)),
      "segmenti_senza_ombra":sum(s.get("tipo_misura","").startswith("base senza ombra") for s in segments),
      "simboli_da_classificare":sum(s.get("aria_hidden",False) for s in segments),
      "ricampionamenti_titolo":sum(len(r.get("ricampionamenti",[])) for r in rows),
      "titolo_mobile_misurabile":any("minimo" in q for r in rows for q in r.get("ricampionamenti",[])),
      "nota":"Misure isolate o senza ombra sono diagnostiche. Non chiudono esiti manuali. "
             "La funzione dei simboli e il contributo dell'ombra richiedono valutazione visiva."}

def selftest_segments(browser):
    context=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
    try:
        page=context.new_page()
        page.set_content("""<style>p{font:700 26px Arial;background:white;color:black}
           #child{color:white}</style><p id="mixed">TESTO <span id="child">BIANCO</span></p>""")
        page.evaluate("document.fonts.ready")
        owners=page.locator("#mixed").evaluate(SEGMENT_OWNERS_JS)
        assert len(owners)==2
        for selector,owner,expected in (("#mixed",owners[0],21),("#child",owners[1],1)):
            data,_=segment_probe(page,selector,owner)
            ratio=data.get("risultato",{}).get("minimo",{}).get("rapporto",-1)
            if abs(ratio-expected)>.01 or not data.get("originale_ripristinato_identico"):
                raise RuntimeError("Self-test segmenti non valido: "+selector+" "+str(data))
        print("SELF-TEST FASE 3.3: testo misto 21:1 e 1:1, ripristino verificato")
    finally:
        context.close()

# Fase 3.4: consolidamento del collaudo 16 e prove di tastiera.
# WCAG 2.2: 2.1.1, 2.1.2, 2.4.1, 2.4.3, 2.4.7, 2.4.11.
# https://www.w3.org/WAI/WCAG22/Understanding/
RESIDUAL_16=[
    (".quote-panel > h3", [],"ripristino non identico"),
    (".quote-panel > p", [],"ripristino non identico"),
    (".text-link", [],"ripristino non identico"),
    (".text-link", [1],"maschera freccia"),
    ('.text-link > span[aria-hidden="true"]', [],"maschera freccia"),
]
FOCUS_FUNCTION_JS = r"""e => {
  const visual=n=>{const s=getComputedStyle(n);return {
    outlineStyle:s.outlineStyle,outlineWidth:s.outlineWidth,outlineColor:s.outlineColor,
    outlineOffset:s.outlineOffset,boxShadow:s.boxShadow,backgroundColor:s.backgroundColor,
    color:s.color,borderColor:s.borderColor,textDecorationLine:s.textDecorationLine,
    textDecorationColor:s.textDecorationColor,opacity:s.opacity,visibility:s.visibility,
    display:s.display};};
  const key=n=>{const path=[];for(let p=n;p&&p!==document.body;p=p.parentElement)
    path.unshift([...p.parentElement.children].indexOf(p)+1);return path.join(".");};
  const r=e.getBoundingClientRect(), left=Math.max(0,r.left),right=Math.min(innerWidth,r.right),
    top=Math.max(0,r.top),bottom=Math.min(innerHeight,r.bottom);
  let sample=0,uncovered=0;
  if(right>left&&bottom>top){
    for(const fx of [.1,.5,.9])for(const fy of [.1,.5,.9]){
      const x=left+(right-left)*fx,y=top+(bottom-top)*fy;
      const hit=document.elementFromPoint(x,y);sample++;
      if(hit&&(hit===e||e.contains(hit)))uncovered++;
    }
  }
  return {key:key(e),tag:e.tagName,id:e.id,classe:String(e.className),
    nome_indicativo:e.getAttribute("aria-label")||e.innerText?.trim().slice(0,100)||
      e.getAttribute("title")||e.getAttribute("alt")||"",
    href:e.getAttribute("href"),tabindex:e.tabIndex,focus_visible:e.matches(":focus-visible"),
    attivo:e===document.activeElement,stili:visual(e),
    rect:{x:r.x,y:r.y,w:r.width,h:r.height},punti_campionati:sample,punti_scoperti:uncovered,
    viewport:{w:innerWidth,h:innerHeight},scroll:{x:scrollX,y:scrollY}};
}"""
FOCUS_BASELINE_JS = r"""() => {
  const inspect=(FOCUS_FN);
  return [...document.querySelectorAll('a[href],button,input,select,textarea,[tabindex],summary,[contenteditable="true"]')]
    .filter(e=>e.getClientRects().length&&e.tabIndex>=0&&!e.disabled)
    .map(inspect);
}""".replace("FOCUS_FN",FOCUS_FUNCTION_JS)
FOCUS_ACTIVE_JS = r"""() => {let e=document.activeElement;
  return !e||e===document.body||e===document.documentElement?null:(FOCUS_FN)(e);
}""".replace("FOCUS_FN",FOCUS_FUNCTION_JS)

PIXEL_DIFF_JS = r"""async ({before,after,rect})=>{
  async function decode(b64){
    const bitmap=await createImageBitmap(new Blob([Uint8Array.from(atob(b64),c=>c.charCodeAt(0))],{type:"image/png"}));
    const canvas=document.createElement("canvas");canvas.width=bitmap.width;canvas.height=bitmap.height;
    const c=canvas.getContext("2d");c.drawImage(bitmap,0,0);bitmap.close();
    return c.getImageData(0,0,canvas.width,canvas.height);
  }
  const a=await decode(before),b=await decode(after);
  if(a.width!==b.width||a.height!==b.height)return {motivo:"geometria differente"};
  const x0=rect?Math.max(0,Math.floor(rect.x)-8):0,y0=rect?Math.max(0,Math.floor(rect.y)-8):0;
  const x1=rect?Math.min(a.width,Math.ceil(rect.x+rect.w)+8):a.width,y1=rect?Math.min(a.height,Math.ceil(rect.y+rect.h)+8):a.height;
  let changed=0,significant=0,total=0;
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
    const i=4*(y*a.width+x);const d=Math.max(...[0,1,2,3].map(c=>Math.abs(a.data[i+c]-b.data[i+c])));
    if(d)changed++;if(d>12)significant++;total++;
  }
  return {pixel_confrontati:total,pixel_diversi:changed,pixel_differenza_gt12:significant,
    identico:total>0&&changed===0};
}"""

def pixel_diff(page,before,after,rect=None):
    return page.evaluate(PIXEL_DIFF_JS,{"before":base64.b64encode(before).decode("ascii"),
        "after":base64.b64encode(after).decode("ascii"),"rect":rect})

def keyboard_focus_audit(page,origin,name,width):
    result={"stato_manuale":"DA VERIFICARE","sequenza_tab":[],"azioni":{}}
    prefix=f"focus-{Path(name).stem}-{width}"
    def fresh():
        page.goto(origin+"/"+name,wait_until="load")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(100)
    def active():return page.evaluate(FOCUS_ACTIVE_JS)
    def tab_to(selector,limit=80):
        for _ in range(limit):
            page.keyboard.press("Tab")
            f=active()
            if f and page.locator(selector).count()==1 and page.locator(selector).evaluate("(e)=>e===document.activeElement"):
                return f
        return None
    def screenshot(label):
        file=prefix+"-"+label+".png"
        page.screenshot(path=str(OUT/file),animations="disabled",scale="css",caret="hide")
        return file
    try:
        # Contesto appena navigato: si usa Tab reale, non .focus().
        fresh()
        baseline={v["key"]:v for v in page.evaluate(FOCUS_BASELINE_JS)}
        result["candidati_dom"]=len(baseline)
        evidence_page=name in ("index.html","chi-siamo.html","parliamone.html","network-professionale.html")
        before=page.screenshot(animations="disabled",scale="css",caret="hide")
        page.keyboard.press("Tab")
        first=active()
        skip=page.locator(".skip")
        skip_focused=skip.count()==1 and skip.evaluate("(e)=>e===document.activeElement")
        result["skip"]={"primo_tab":skip_focused,"focus":first}
        if first:
            after=page.screenshot(animations="disabled",scale="css",caret="hide")
            diff=pixel_diff(page,before,after,first["rect"])
            result["skip"]["differenza_pixel_locale"]=diff
            result["skip"]["rendering_indicativo"]=bool(
                skip_focused and first["focus_visible"] and first["punti_campionati"]==9
                and first["punti_scoperti"]==9 and diff.get("pixel_differenza_gt12",0)>0)
            if evidence_page or not result["skip"]["rendering_indicativo"]:
                paths=[prefix+"-prima-tab.png",prefix+"-skip-focus.png"]
                for filename,png in zip(paths,(before,after)):(OUT/filename).write_bytes(png)
                result["skip"]["evidenze_png"]=paths
        if skip_focused:
            href=skip.get_attribute("href")
            page.keyboard.press("Enter")
            page.wait_for_timeout(150)
            result["skip"].update({"href":href,"hash":page.evaluate("location.hash"),
                "target_esistente":page.evaluate("h=>h&&h[0]==='#'&&!!document.getElementById(h.slice(1))",href),
                "focus_dopo_enter":active()})
            page.keyboard.press("Tab")
            result["skip"]["primo_tab_dopo_salto"]=active()
        fresh()
        seen=set()
        for i in range(100):
            page.keyboard.press("Tab")
            curr=active()
            if not curr:
                result["fine_sequenza"]="focus uscito dagli elementi DOM"
                break
            key=curr["key"]
            if key in seen:
                result["fine_sequenza"]="ripetizione (possibile ciclo: esame richiesto)"
                result["elemento_ripetuto"]=curr
                break
            seen.add(key)
            prev=baseline.get(key,{})
            changed=[k for k,v in curr["stili"].items() if prev.get("stili",{}).get(k)!=v] if prev else []
            curr["stili_modificati"]=changed
            curr["indicatore_css"]=bool(changed and curr["focus_visible"])
            result["sequenza_tab"].append(curr)
            if i==1:
                page.keyboard.press("Shift+Tab")
                reverse=active()
                result["shift_tab"]={"ritorno_primo":bool(reverse and reverse["key"]==result["sequenza_tab"][0]["key"]),
                    "focus":reverse}
                page.keyboard.press("Tab")
                forward=active()
                result["shift_tab"]["ritorno_secondo"]=bool(forward and forward["key"]==key)
                if not result["shift_tab"]["ritorno_secondo"]:
                    result["fine_sequenza"]="inversione non riproducibile: esame richiesto"
                    break
        else:result["fine_sequenza"]="limite 100 tab"
        result["candidati_non_visitati"]=sorted(set(baseline)-seen)
        if name=="index.html":
            fresh()
            selector=".nav-toggle" if width==390 else ".services-toggle"
            f=tab_to(selector)
            action={"raggiunto_con_tab":bool(f),"focus":f}
            if f:
                btn=page.locator(selector)
                action["evidenza_focus"]=screenshot("menu-focus")
                page.keyboard.press("Enter");page.wait_for_timeout(120)
                action["aperto_enter"]=btn.get_attribute("aria-expanded")=="true"
                page.keyboard.press("Escape");page.wait_for_timeout(120)
                action["chiuso_escape"]=btn.get_attribute("aria-expanded")=="false"
                action["focus_restituito"]=btn.evaluate("(e)=>e===document.activeElement")
            result["azioni"]["menu"]=action
        if name=="parliamone.html":
            fresh()
            f=tab_to("#privacy-check")
            action={"raggiunto_con_tab":bool(f),"focus":f}
            if f:
                check=page.locator("#privacy-check")
                initial=check.is_checked()
                action["evidenza_focus"]=screenshot("privacy-focus")
                page.keyboard.press("Space")
                action["toggle_space"]=check.is_checked()!=initial
                page.keyboard.press("Space")
                action["stato_ripristinato"]=check.is_checked()==initial
            result["azioni"]["privacy"]=action
    except Exception as exc:
        result["motivo"]="audit tastiera incompleto: "+type(exc).__name__
    return result

def fixed_viewport_capture(page,loc,padding=0):
    """Screenshot viewport fisso, ritaglio PNG senza riposizionare il locator."""
    loc.evaluate("(e)=>e.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})")
    page.evaluate("document.fonts.ready")
    page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    geometry_js="""e=>{const r=e.getBoundingClientRect();return {
        x:r.x,y:r.y,w:r.width,h:r.height,sx:scrollX,sy:scrollY,vw:innerWidth,vh:innerHeight}}"""
    geom=loc.evaluate(geometry_js)
    import math
    x,y=math.floor(geom["x"])-padding,math.floor(geom["y"])-padding
    w,h=math.ceil(geom["x"]+geom["w"])-x+padding,math.ceil(geom["y"]+geom["h"])-y+padding
    if x<0 or y<0 or x+w>geom["vw"] or y+h>geom["vh"] or w<1 or h<1:
        raise RuntimeError("segmento non interamente nel viewport")
    def capture():
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        if loc.evaluate(geometry_js)!=geom:
            raise RuntimeError("geometria viewport variata")
        shot=page.screenshot(animations="disabled",scale="css",caret="hide",timeout=5000)
        if loc.evaluate(geometry_js)!=geom:
            raise RuntimeError("geometria viewport variata dopo screenshot")
        crop=page.evaluate("""async ({png,x,y,w,h})=>{
            const b=await createImageBitmap(new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:'image/png'}));
            const c=document.createElement('canvas');c.width=w;c.height=h;
            c.getContext('2d').drawImage(b,x,y,w,h,0,0,w,h);b.close();
            return c.toDataURL('image/png').split(',')[1];
        }""",{"png":base64.b64encode(shot).decode("ascii"),"x":x,"y":y,"w":w,"h":h})
        return base64.b64decode(crop)
    return capture,({**geom,"crop_x":x,"crop_y":y,"crop_w":w,"crop_h":h} if padding else geom)

def review_phase34(page,origin,name,width):
    if name!="chi-siamo.html" or width!=390:return []
    results=[]
    for target,path,reason in RESIDUAL_16:
        row={"target":[target],"path":path,"motivo_collaudo16":reason,
             "stato_manuale":"DA VERIFICARE","tentativi":[]}
        selector=target+"".join(f" > :nth-child({n})" for n in path)
        for attempt in range(1,4):
            try:
                # Ripartire da una pagina fresca: nessuna tolleranza aggiunta alla maschera.
                page.goto(origin+"/"+name,wait_until="load")
                page.evaluate("document.fonts.ready")
                loc=page.locator(target)
                if loc.count()!=1:raise RuntimeError("target ambiguo")
                owners=loc.evaluate(SEGMENT_OWNERS_JS)
                owner=next((x for x in owners if x["path"]==path),None)
                if owner is None:raise RuntimeError("segmento assente")
                loc.scroll_into_view_if_needed(timeout=5000)
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                page.wait_for_timeout(150*attempt)
                page.mouse.move(0,0)
                capture,geometry=fixed_viewport_capture(page,page.locator(selector))
                data,pngs=segment_probe(page,selector,owner,fixed_capture=capture)
                data["geometria_fissa"]=geometry
                restored=data.pop("ripristino_png_base64",None)
                if restored:
                    file=f"fase35-chi-siamo-390-{len(results)+1}-{attempt}-ripristino.png"
                    (OUT/file).write_bytes(base64.b64decode(restored))
                    data["evidenza_ripristino"]=file
                row["tentativi"].append(data)
                if pngs:
                    names=[f"fase34-chi-siamo-390-{len(results)+1}-{attempt}-originale.png",
                           f"fase34-chi-siamo-390-{len(results)+1}-{attempt}-sfondo.png"]
                    saved=[]
                    for filename,png in zip(names,pngs):
                        if png is not None:(OUT/filename).write_bytes(png);saved.append(filename)
                    data["evidenze_png"]=saved
                if "minimo" in data.get("risultato",{}):
                    break
            except Exception as exc:
                row["tentativi"].append({"motivo":"ricampionamento non riuscito: "+type(exc).__name__,
                                          "stato_manuale":"DA VERIFICARE"})
        results.append(row)
    return results

def phase34_summary(report):
    rows=[r for p in report["pages"] for r in p.get("residui_fase34",[])]
    keys=[p["audit_tastiera_fase34"] for p in report["pages"] if "audit_tastiera_fase34" in p]
    seq=[v for p in keys for v in p["sequenza_tab"]]
    return {"riferimento_collaudo16":{"run":49780711964,"commit":"f5daab2205327c419cb205f2979e687af8266960",
      "sha256_zip":"48beb7e268dd3889136acd18612579e34295f924d19438ba94920b1e00362230",
      "occorrenze":306,"selettori":66,"residui_segmenti":5,"segmenti_sopra":41,"segmenti_totali":46,
      "violazioni_axe":0,"errori":0},
      "segmenti_residui_registrati":len(rows),
      "segmenti_ricampionati_misurabili":sum(any("minimo" in t.get("risultato",{}) for t in r["tentativi"]) for r in rows),
      "pagine_viewport_tastiera":len(keys),"audit_tastiera_con_errore":sum("motivo" in p for p in keys),
      "stop_tab_osservati":len(seq),"focus_visible_css":sum(v["focus_visible"] for v in seq),
      "stile_focus_modificato":sum(v["indicatore_css"] for v in seq),
      "stop_senza_punti_scoperti":sum(v["punti_scoperti"]==0 for v in seq),
      "skip_primo_tab":sum(p.get("skip",{}).get("primo_tab",False) for p in keys),
      "skip_hash_attivo":sum(p.get("skip",{}).get("hash")==p.get("skip",{}).get("href") and bool(p.get("skip",{}).get("hash")) for p in keys),
      "shift_tab_ritorno":sum(p.get("shift_tab",{}).get("ritorno_primo",False) and p.get("shift_tab",{}).get("ritorno_secondo",False) for p in keys),
      "fine_sequenze":dict(Counter(p.get("fine_sequenza","non completata") for p in keys)),
      "nota":"Indicatori CSS, differenze pixel e punti di hit-test sono evidenze indicative non esaustive. "
             "Verificare manualmente occultamento, ordine, focus visibile, trappole, tutti gli stati e funzionalita."}

def phase35_summary(report):
    keys=[p["audit_tastiera_fase34"] for p in report["pages"] if "audit_tastiera_fase34" in p]
    skips=[p.get("skip",{}) for p in keys]
    rows=[r for p in report["pages"] for r in p.get("residui_fase34",[])]
    return {"riferimento_collaudo17":{"run":49789539430,
       "commit":"47116cfa97886ae24fc1978ebbee81ee87e5edb3",
       "sha256_zip":"22c70ae3cc899e7d73329bc4250fbaf155d4324e207bcadcc5cd982e62917da8",
       "pagine_viewport":46,"violazioni_axe":0,"errori":0,"stop_tab":1043,
       "skip_totalmente_coperti":46,"coppie_png_identiche":8,
       "segmenti_residui":5,"segmenti_misurabili":0,"rapporti_footnote":[5.165356491614754,5.210437279238989]},
       "skip_confronti_pixel":sum("differenza_pixel_locale" in p for p in skips),
       "skip_rendering_indicativo":sum(p.get("rendering_indicativo",False) for p in skips),
       "skip_da_riesaminare":[{"pagina":p["page"],"viewport":p["viewport"]}
          for p in report["pages"] if not p.get("audit_tastiera_fase34",{}).get("skip",{}).get("rendering_indicativo")],
       "segmenti_registrati":len(rows),
       "segmenti_misurabili":sum(any("minimo" in t.get("risultato",{}) for t in r["tentativi"]) for r in rows),
       "segmenti_con_ripristino_identico":sum(any(t.get("originale_ripristinato_identico") for t in r["tentativi"]) for r in rows),
       "nota":"Misure indicative: conservata equivalenza pixel esatta; nessuna soglia allentata. "
              "La freccia aria-hidden e duplicata nel registro va riesaminata per funzione/ridondanza. "
              "Il confronto focus e hit-test non attestano conformita WCAG."}

def selftest_keyboard(browser):
    context=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
    try:
        page=context.new_page()
        page.set_content("""<style>a,button{display:inline-block;margin:12px;padding:8px}
        a:focus-visible,button:focus-visible{outline:3px solid black;outline-offset:3px}</style>
        <a id="skip" href="#main">Vai al contenuto</a><button id="second">Secondo</button>
        <main id="main" tabindex="-1">Contenuto</main>""")
        initial=page.evaluate(FOCUS_BASELINE_JS)
        assert len(initial)==2
        page.keyboard.press("Tab")
        focus=page.evaluate(FOCUS_ACTIVE_JS)
        if not focus or focus["id"]!="skip" or not focus["focus_visible"] or focus["punti_scoperti"]<1:
            raise RuntimeError("Self-test focus iniziale non riuscito")
        if focus["stili"]==initial[0]["stili"]:
            raise RuntimeError("Self-test variazione stili focus non rilevata")
        page.keyboard.press("Tab")
        assert page.evaluate(FOCUS_ACTIVE_JS)["id"]=="second"
        page.keyboard.press("Shift+Tab")
        assert page.evaluate(FOCUS_ACTIVE_JS)["id"]=="skip"
        page.keyboard.press("Enter")
        assert page.evaluate("location.hash")=="#main"
        print("SELF-TEST FASE 3.4: Tab, Shift+Tab, focus e skip link verificati")
        page=context.new_page()
        page.set_content("""<style>body{margin:0}.skip{position:absolute;top:-100px;left:20px;z-index:99;
          background:white;color:#10263c;padding:10px}.skip:focus{top:10px}
          header{position:sticky;top:0;z-index:100;background:white;height:90px}
          .skip.ok:focus{position:fixed;z-index:101;outline:3px solid #10263c}</style>
          <a class="skip" href="#main">Vai al contenuto</a><header>Intestazione</header>
          <main id="main"><p>Test viewport</p></main>""")
        page.keyboard.press("Tab")
        hidden=page.evaluate(FOCUS_ACTIVE_JS)
        assert hidden["punti_scoperti"]==0
        before=page.screenshot(scale="css")
        page.locator(".skip").evaluate("(e)=>e.classList.add('ok')")
        exposed=page.evaluate(FOCUS_ACTIVE_JS)
        assert exposed["punti_scoperti"]==9
        after=page.screenshot(scale="css")
        assert pixel_diff(page,before,after,exposed["rect"])["pixel_differenza_gt12"]>0
        page.locator(".skip").evaluate("(e)=>e.blur()")
        fixed,_=fixed_viewport_capture(page,page.locator("main p"))
        assert pixel_diff(page,fixed(),fixed())["identico"]
        print("SELF-TEST FASE 3.5: occultamento, hit-test e cattura viewport fissa")
    finally:
        context.close()

# Fase 3.6: contrasto complementare su render indipendenti e interazioni reali.
# Il metodo non sostituisce le maschere precedenti e non promuove il CSV a conformita.
INDEPENDENT_TEXT_JS=r"""e=>{
  const s=getComputedStyle(e), r=e.getBoundingClientRect();
  const fg=/^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/.exec(s.webkitTextFillColor);
  const rects=[],text=[],chain=[],flags=[];
  for(const n of e.childNodes)if(n.nodeType===3&&n.textContent.trim()){
    text.push(n.textContent.trim());const range=document.createRange();range.selectNodeContents(n);
    for(const b of range.getClientRects())if(b.width&&b.height){
      let scoperto=true;
      for(const fx of [.1,.5,.9])for(const fy of [.1,.5,.9]){
        const hit=document.elementFromPoint(b.x+b.width*fx,b.y+b.height*fy);
        if(!hit||(hit!==e&&!e.contains(hit)))scoperto=false;
      }
      rects.push({x:b.x,y:b.y,w:b.width,h:b.height,scoperto});
    }
  }
  for(let n=e;n;n=n.parentElement){
    const c=getComputedStyle(n);
    chain.push({tag:n.tagName,bg:c.backgroundColor,image:c.backgroundImage,
      size:c.backgroundSize,position:c.backgroundPosition,blend:c.backgroundBlendMode,
      opacity:c.opacity,filter:c.filter,backdrop:c.backdropFilter,mix:c.mixBlendMode,mask:c.maskImage});
    if(c.opacity!=='1'||c.filter!=='none'||c.backdropFilter!=='none'||c.mixBlendMode!=='normal'||c.maskImage!=='none')
      flags.push('compositing non isolabile');
    if(c.backgroundClip.includes('text')||c.webkitBackgroundClip.includes('text'))flags.push('background-clip text');
  }
  if(!fg||s.visibility!=='visible'||s.webkitTextStrokeWidth!=='0px'||!rects.length)
    flags.push('fill, contorno o geometria non supportati');
  if(rects.some(b=>!b.scoperto||b.x<r.x-1||b.y<r.y-1||b.x+b.w>r.right+1||b.y+b.h>r.bottom+1))
    flags.push('rettangolo testuale occultato o fuori target');
  return {fg:fg?fg.slice(1).map(Number):null,font_px:parseFloat(s.fontSize),peso:parseFloat(s.fontWeight),
    rects,text,chain,flags,ombra:s.textShadow,aria_hidden:!!e.closest('[aria-hidden=true]'),
    href:e.closest('a')?.getAttribute('href')||null};
}"""
BACKGROUND_RECT_RATIO_JS=r"""async({png,fg,rects,geometry,threshold})=>{
  const b=await createImageBitmap(new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:'image/png'}));
  const c=document.createElement('canvas');c.width=b.width;c.height=b.height;
  const g=c.getContext('2d');g.drawImage(b,0,0);b.close();
  const {data,width,height}=g.getImageData(0,0,c.width,c.height);
  const lum=v=>v.slice(0,3).map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;})
    .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
  const f=lum(fg),seen=new Set();let worst=null,below=0,maximum=0;
  for(const r of rects){
    const originX=geometry.crop_x??Math.floor(geometry.x),originY=geometry.crop_y??Math.floor(geometry.y);
    const x0=Math.floor(r.x)-originX,y0=Math.floor(r.y)-originY;
    const x1=Math.ceil(r.x+r.w)-originX,y1=Math.ceil(r.y+r.h)-originY;
    if(x0<0||y0<0||x1>width||y1>height)return {motivo:'rettangolo non interamente acquisito'};
    for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
      const i=y*width+x;if(seen.has(i))continue;seen.add(i);
      if(data[i*4+3]!==255)return {motivo:'sfondo pixel non opaco'};
      const rgb=Array.from(data.slice(i*4,i*4+3)),l=lum(rgb),ratio=(Math.max(f,l)+.05)/(Math.min(f,l)+.05);
      if(!worst||ratio<worst.rapporto)worst={rapporto:ratio,sfondo_rgb:rgb,x_css:x,y_css:y};
      if(ratio<threshold)below++;maximum=Math.max(maximum,ratio);
    }
  }
  if(!worst)return {motivo:'nessun pixel nel rettangolo'};
  return {minimo_base:worst,massimo_base:maximum,pixel_rettangoli:seen.size,pixel_sotto_soglia_base:below,
    soglia_indicativa:threshold,indicazione:worst.rapporto>=threshold?'base sopra soglia su interi rettangoli':'base sotto soglia: riesame visivo'};
}"""

def independent_contrast_audit(page,origin,name,width):
    if name!="chi-siamo.html" or width!=390:return []
    results=[]
    for i,(target,path,reason) in enumerate(RESIDUAL_16,1):
        selector=target+"".join(f" > :nth-child({n})" for n in path)
        row={"target":[target],"path":path,"selettore":selector,"stato_manuale":"DA VERIFICARE",
             "metodo":"due render originali e due sfondi indipendenti, senza ripristino; minimo su tutti i pixel dei rettangoli di testo, senza ombre"}
        results.append(row)
        try:
            def capture(hide):
                page.goto(origin+"/"+name,wait_until="load")
                page.evaluate("document.fonts.ready")
                page.mouse.move(0,0)
                loc=page.locator(selector)
                if loc.count()!=1:raise RuntimeError("target assente/ambiguo")
                # Solo h3: il testo sporge di 1px dal box. Allargare il ritaglio, non il testo.
                shot,geom=fixed_viewport_capture(page,loc,padding=2 if selector==".quote-panel > h3" else 0)
                meta=loc.evaluate(INDEPENDENT_TEXT_JS)
                if meta["flags"]:raise RuntimeError("; ".join(meta["flags"]))
                # Escludere tutti i glifi del target, non gli sfondi o il layout.
                # Anche i discendenti vengono nascosti per non contaminare il rettangolo del testo misto.
                if hide:
                    loc.evaluate("""e=>[e,...e.querySelectorAll('*')].forEach(n=>{
                      n.style.setProperty('-webkit-text-fill-color','transparent','important');
                      n.style.setProperty('text-shadow','none','important');
                    })""")
                    verified=loc.evaluate("""e=>[e,...e.querySelectorAll('*')].every(n=>{
                      const s=getComputedStyle(n);return s.webkitTextFillColor==='rgba(0, 0, 0, 0)'&&s.textShadow==='none';
                    })""")
                    if not verified:raise RuntimeError("glifi non nascosti")
                    after=loc.evaluate(INDEPENDENT_TEXT_JS)
                    for key in ("rects","chain","text","font_px","peso"):
                        if after[key]!=meta[key]:raise RuntimeError("sfondo/geometria variati durante isolamento")
                return shot(),geom,meta
            a,ga,ma=capture(False)
            b,gb,mb=capture(False)
            bg1,gc,mc=capture(True)
            bg2,gd,md=capture(True)
            if not (ga==gb==gc==gd and ma==mb==mc==md):
                raise RuntimeError("render indipendenti non equivalenti in geometria o stili")
            row["stili_e_geometria"]=ma
            row["geometria"]=ga
            row["stabilita_originali"]=pixel_diff(page,a,b)
            row["stabilita_sfondi"]=pixel_diff(page,bg1,bg2)
            row["differenza_originale_sfondo"]=pixel_diff(page,a,bg1)
            evidence=[]
            for suffix,data in (("originale",a),("originale-2",b),("sfondo",bg1),("sfondo-2",bg2)):
                filename=f"fase36-chi-siamo-390-{i}-{suffix}.png"
                (OUT/filename).write_bytes(data);evidence.append(filename)
            row["evidenze_png"]=evidence
            if ma["aria_hidden"]:
                row["simbolo"]={"candidato_ridondante":page.get_by_role("link",name="Conosci il network",exact=True).count()==1
                                and ma["href"]=="network-professionale.html",
                                "nota":"Verificare il significato della freccia con revisione umana; aria-hidden non dimostra decorativita."}
            if not(row["stabilita_originali"].get("identico") and row["stabilita_sfondi"].get("identico")
                   and row["differenza_originale_sfondo"].get("pixel_diversi",0)>0):
                row["motivo"]="render indipendenti non stabili o isolamento senza differenze"
                continue
            threshold=3 if ma["aria_hidden"] or ma["font_px"]>=24 or (ma["font_px"]>=56/3 and ma["peso"]>=700) else 4.5
            row["misura_complementare"]=page.evaluate(BACKGROUND_RECT_RATIO_JS,{
                "png":base64.b64encode(bg1).decode("ascii"),"fg":ma["fg"],"rects":ma["rects"],
                "geometry":ga,"threshold":threshold})
        except Exception as exc:
            row["motivo"]="diagnostica complementare incompleta: "+str(exc).splitlines()[0][:240]
    return results

def interaction_audit36(page,origin,name,width):
    # Campione di template condivisi, non la totalita degli stati possibili.
    if name not in ("index.html","chi-siamo.html","servizi.html","parliamone.html"):return {}
    result={"stato_manuale":"DA VERIFICARE","menu":{}}
    prefix=f"fase36-{Path(name).stem}-{width}"
    def fresh():
        page.goto(origin+"/"+name,wait_until="load")
        page.evaluate("document.fonts.ready")
    def focus():return page.evaluate(FOCUS_ACTIVE_JS)
    def is_active(selector):
        loc=page.locator(selector)
        return loc.count()==1 and loc.evaluate("(e)=>e===document.activeElement")
    def tab_to(selector,limit=80):
        if is_active(selector):return True
        for _ in range(limit):
            page.keyboard.press("Tab")
            if is_active(selector):return True
        return False
    def screenshot(label):
        filename=prefix+"-"+label+".png"
        page.screenshot(path=str(OUT/filename),animations="disabled",scale="css",caret="hide")
        return filename
    def expanded(selector):
        return page.locator(selector).get_attribute("aria-expanded")=="true"
    try:
        fresh()
        nav=".nav-toggle";sub=".services-toggle"; links="#services-submenu a"
        menu=result["menu"]
        menu["submenu_chiuso_iniziale"]=not expanded(sub) and not page.locator("#services-submenu").is_visible()
        if width==390:
            menu["mobile_raggiunto_tab"]=tab_to(nav)
            if menu["mobile_raggiunto_tab"]:
                page.keyboard.press("Space")
                menu["mobile_aperto_space"]=expanded(nav) and page.locator("#main-nav").is_visible()
        menu["submenu_raggiunto_tab"]=tab_to(sub)
        if menu["submenu_raggiunto_tab"]:
            page.keyboard.press("Enter")
            menu["submenu_aperto_enter"]=expanded(sub) and page.locator("#services-submenu").is_visible()
            menu["evidenza_aperto"]=screenshot("submenu-aperto")
            observed=[]
            if menu["submenu_aperto_enter"]:
                for k in range(page.locator(links).count()):
                    page.keyboard.press("Tab")
                    loc=page.locator(links).nth(k)
                    observed.append({"href":loc.get_attribute("href"),"focus":focus(),
                        "ordine_atteso":loc.evaluate("(e)=>e===document.activeElement")})
                menu["link_submenu"]=observed
                page.keyboard.press("Shift+Tab")
                menu["shift_tab_link_precedente"]=page.locator(links).nth(max(0,len(observed)-2)).evaluate("(e)=>e===document.activeElement")
                page.keyboard.press("Escape")
                menu["submenu_chiuso_escape"]=not expanded(sub) and not page.locator("#services-submenu").is_visible()
                menu["focus_dopo_escape"]=focus()
                menu["focus_su_toggle_visibile"]=bool((is_active(sub) and page.locator(sub).is_visible()) or
                    (width==390 and is_active(nav) and page.locator(nav).is_visible()))
                if width==390:menu["mobile_chiuso_con_escape_submenu"]=not expanded(nav)
                menu["evidenza_escape"]=screenshot("submenu-escape")
            # Ripartire da pagina pulita e attivare un link interno con Enter.
            fresh()
            if width==390 and tab_to(nav):page.keyboard.press("Enter")
            if tab_to(sub):
                page.keyboard.press("Space")
                menu["submenu_aperto_space"]=expanded(sub) and page.locator("#services-submenu").is_visible()
                if menu["submenu_aperto_space"] and tab_to(links+'[href="servizi.html#servizi-imprese"]'):
                    page.keyboard.press("Enter")
                    try:page.wait_for_url("**/servizi.html#servizi-imprese",timeout=3000)
                    except Exception:pass
                    menu["link_interno_enter"]=page.url==origin+"/servizi.html#servizi-imprese"
        if width==390:
            fresh()
            if tab_to(nav):
                page.keyboard.press("Enter")
                page.keyboard.press("Tab")
                menu["focus_dentro_nav"]=page.evaluate("()=>!!document.activeElement.closest('#main-nav')")
                page.keyboard.press("Escape")
                menu["mobile_escape_arresto"]=not expanded(nav) and is_active(nav)
                page.keyboard.press("Tab")
                menu["mobile_chiuso_tab_non_entra"]=not page.evaluate("()=>!!document.activeElement.closest('#main-nav')")
    except Exception as exc:
        result["menu"]["motivo"]="test menu incompleto: "+type(exc).__name__+": "+str(exc).splitlines()[0][:160]
    if name!="parliamone.html":return result
    form=result["modulo"]={"invio_email_non_esercitato":True,"clipboard_simulata":True}
    try:
        fresh()
        # Dati sintetici, nessuna clipboard reale. Il submit viene esercitato solo a consenso assente.
        page.evaluate("""()=>{window.__audit36Drafts=[];
          Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
             writeText:async text=>{window.__audit36Drafts.push(text);if(window.__audit36Reject)throw Error('test fallback');}
          }});
        }""")
        form["select_tab"]=tab_to("#service")
        if form["select_tab"]:
            initial=page.locator("#service").input_value()
            page.keyboard.press("End")
            form["select_tastiera_modificato"]=page.locator("#service").input_value()!=initial
            page.keyboard.press("Escape")
        form["textarea_tab"]=tab_to("#message")
        if form["textarea_tab"]:
            page.keyboard.type("TEST LOCALE ACCESSIBILITA")
            form["textarea_digitazione"]=page.locator("#message").input_value()=="TEST LOCALE ACCESSIBILITA"
        form["consenso_tab"]=tab_to("#privacy-check")
        if form["consenso_tab"] and not page.locator("#privacy-check").is_checked():
            form["submit_tab"]=tab_to("#contact-form button[type=submit]")
            if form["submit_tab"]:
                page.keyboard.press("Enter")
                form["errore_consenso_visibile"]=page.locator("#contact-error").is_visible()
                form["focus_restituito_consenso"]=is_active("#privacy-check")
                form["evidenza_errore"]=screenshot("modulo-errore")
            if is_active("#privacy-check"):
                page.keyboard.press("Space")
                form["consenso_space"]=page.locator("#privacy-check").is_checked()
                form["errore_rimosso"]=not page.locator("#contact-error").is_visible()
                form["copia_tab"]=tab_to("#copy-contact")
                if form["copia_tab"] and form["consenso_space"]:
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(100)
                    drafts=page.evaluate("window.__audit36Drafts")
                    form["bozza_copiata_simulata"]=bool(drafts and "TEST LOCALE ACCESSIBILITA" in drafts[-1]
                        and page.locator("#service").input_value() in drafts[-1] and "info@sinergie2srl.it" in drafts[-1])
                    form["status_copia"]=page.locator("#contact-copy-status").inner_text()
                    page.evaluate("window.__audit36Reject=true")
                    page.keyboard.press("Space")
                    field=page.locator("#contact-copy-fallback")
                    try:field.wait_for(state="visible",timeout=2000)
                    except Exception:pass
                    form["fallback_visibile"]=field.count()==1 and field.is_visible()
                    if form["fallback_visibile"]:
                        form["fallback_focus"]=is_active("#contact-copy-fallback")
                        form["fallback_readonly"]=field.get_attribute("readonly") is not None
                        form["fallback_testo_corretto"]=field.input_value()==drafts[-1] if drafts else False
                        form["evidenza_fallback"]=screenshot("modulo-fallback")
    except Exception as exc:
        form["motivo"]="test modulo incompleto: "+type(exc).__name__+": "+str(exc).splitlines()[0][:160]
    return result

def phase36_summary(report):
    rows=[r for p in report["pages"] for r in p.get("contrasto_complementare_fase36",[])]
    actions=[p for p in report["pages"] if p.get("interazioni_fase36")]
    return {"riferimento_collaudo18":{"run":49791280144,"commit":"ffb5a09877d6e23c14b0b000f2eae5d530712f42",
       "sha256_zip":"031b7c0996f46b290d2dbd6f702d6214ec602d2ede9d4dd8317a0f8a65623073",
       "skip_rendering":46,"stop_tab":1043,"occultamenti":0,"violazioni_axe":0,"errori":0,
       "segmenti_residui":5,"misurabili":0,"stabili_prima":15,"rapporti_footnote":[5.165356491614754,5.210437279238989]},
       "segmenti_registrati":len(rows),
       "misure_complementari":sum("minimo_base" in r.get("misura_complementare",{}) for r in rows),
       "misure_base_sopra_soglia":sum(r.get("misura_complementare",{}).get("indicazione","").startswith("base sopra") for r in rows),
       "interazioni_pagine_viewport":len(actions),
       "menu": [{"pagina":p["page"],"viewport":p["viewport"],"esiti":{
          k:v for k,v in p["interazioni_fase36"]["menu"].items() if isinstance(v,bool) or k=="motivo"},
          "link_visitati_in_ordine":sum(x["ordine_atteso"] for x in p["interazioni_fase36"]["menu"].get("link_submenu",[]))}
          for p in actions],
       "moduli":[{"viewport":p["viewport"],**p["interazioni_fase36"]["modulo"]} for p in actions if "modulo" in p["interazioni_fase36"]],
       "nota":"Risultati indicativi del contrasto base senza ombre e delle interazioni campionate; nessuna conformita automatica. "
              "Clipboard simulata; non viene verificato invio o apertura programma email."}

def selftest_complementary36(browser):
    context=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
    try:
        page=context.new_page()
        page.set_content("""<style>body{background:white;color:black}p{margin:20px}</style><p>TEST</p>""")
        loc=page.locator("p")
        capture,geom=fixed_viewport_capture(page,loc)
        meta=loc.evaluate(INDEPENDENT_TEXT_JS)
        assert not meta["flags"]
        loc.evaluate("(e)=>e.style.setProperty('-webkit-text-fill-color','transparent','important')")
        bg=capture()
        for fg,expected in (([0,0,0],21),([255,255,255],1)):
            check=page.evaluate(BACKGROUND_RECT_RATIO_JS,{"png":base64.b64encode(bg).decode("ascii"),
                "fg":fg,"rects":meta["rects"],"geometry":geom,"threshold":4.5})
            assert abs(check["minimo_base"]["rapporto"]-expected)<.01
        print("SELF-TEST FASE 3.6: rettangoli sfondo 21:1 e 1:1")
    finally:context.close()

# Fase 3.7: WCAG 2.2 1.4.4, 1.4.10, 1.4.12.
# https://www.w3.org/WAI/WCAG22/Understanding/resize-text.html
# https://www.w3.org/WAI/WCAG22/Understanding/reflow.html
# https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html
# Diagnostica locale, non una certificazione: gli overflow sono candidati da esaminare.
LAYOUT_INSPECT_JS=r"""()=>{
  const texts=[],controls=[],issues=[],counts={};const limit=50, slack=2;
  const key=e=>{const p=[];for(let n=e;n&&n!==document.body;n=n.parentElement)
    p.unshift([...n.parentElement.children].indexOf(n)+1);return p.join('.')};
  const main=e=>!!e.closest('main,[role=main],#contenuto');
  const box=r=>({x:r.x,y:r.y,w:r.width,h:r.height});
  const visible=e=>{
    if(!e.getClientRects().length||e.closest('script,style,noscript,template')||e.closest('.skip'))return false;
    for(let n=e;n;n=n.parentElement){const s=getComputedStyle(n);
      if(s.display==='none'||s.visibility!=='visible'||s.opacity==='0'||s.contentVisibility==='hidden')return false;}
    return true;
  };
  const emit=(type,e,r,ancestor=null)=>{
    counts[type]=(counts[type]||0)+1;
    if(issues.length<limit)issues.push({tipo:type,key:key(e),tag:e.tagName,id:e.id,
      classe:String(e.className),testo:(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,100),
      rect:box(r),antenato:ancestor?{key:key(ancestor),tag:ancestor.tagName,classe:String(ancestor.className)}:null});
  };
  const geometry=(kind,e,r)=>{
    if(!r.width||!r.height)return;
    if(r.left< -slack||r.right>document.documentElement.clientWidth+slack)
      emit(kind+'_fuori_larghezza',e,r);
    // Solo overflow hidden/clip: auto/scroll necessita esame separato, non equivale a perdita.
    for(let n=e;n&&n!==document.body&&n!==document.documentElement;n=n.parentElement){
      if(!n.clientWidth||!n.clientHeight)continue;
      const s=getComputedStyle(n),b=n.getBoundingClientRect();
      if(s.display==='inline')continue;
      const l=b.left+n.clientLeft,t=b.top+n.clientTop;
      const hx=/^(hidden|clip)$/.test(s.overflowX),hy=/^(hidden|clip)$/.test(s.overflowY);
      if((hx&&(r.left<l-slack||r.right>l+n.clientWidth+slack))||
         (hy&&(r.top<t-slack||r.bottom>t+n.clientHeight+slack))){
        emit(kind+'_ritaglio_potenziale',e,r,n);break;
      }
    }
  };
  const elems=[...document.querySelectorAll('body *')].filter(e=>e instanceof HTMLElement);
  for(const e of elems){
    if(!visible(e))continue;
    const s=getComputedStyle(e),fs=parseFloat(s.fontSize);
    const own=[...e.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim());
    if(own.length){
      const rs=[];for(const n of own){const r=document.createRange();r.selectNodeContents(n);
        for(const b of r.getClientRects())if(b.width&&b.height){rs.push(b);geometry('testo',e,b);}}
      if(rs.length){
        texts.push({key:key(e),tag:e.tagName,main:main(e),testo:own.map(n=>n.textContent.trim()).join(' '),
          font_px:fs,line_px:parseFloat(s.lineHeight)||null,letter_px:parseFloat(s.letterSpacing)||0,
          word_px:parseFloat(s.wordSpacing)||0,par_margin_px:e.tagName==='P'?parseFloat(s.marginBottom):null});
      }
    }
    if(e.matches('a[href],button,input,textarea,select,summary,[role=button],[role=link],[tabindex]')){
      const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;
      controls.push({key:key(e),tag:e.tagName,main:main(e),name:e.getAttribute('aria-label')||e.innerText?.trim()||e.getAttribute('name')||'',font_px:fs});
      geometry('controllo',e,r);
    }
    if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+slack&&/^(auto|scroll)$/.test(s.overflowX))
      emit('contenitore_scroll_orizzontale',e,e.getBoundingClientRect());
  }
  return {viewport:{w:innerWidth,h:innerHeight,client_w:document.documentElement.clientWidth},
    documento:{scroll_w:document.documentElement.scrollWidth,body_scroll_w:document.body.scrollWidth,
      scroll_h:document.documentElement.scrollHeight},
    overflow_documento_px:Math.max(0,document.documentElement.scrollWidth-document.documentElement.clientWidth),
    testi:texts,controlli:controls,conteggi:counts,candidati:issues,
    candidati_totali:Object.values(counts).reduce((a,b)=>a+b,0),limite_dettagli:limit};
}"""
LAYOUT_OVERRIDE_JS=r"""mode=>{
  // Salvare i valori PRIMA delle modifiche per non raddoppiare l'ereditarieta.
  const nodes=[...document.querySelectorAll('html,body,body *')].filter(e=>e instanceof HTMLElement);
  if(mode==='testo200'){
    const fonts=nodes.map(e=>parseFloat(getComputedStyle(e).fontSize));
    nodes.forEach((e,i)=>{if(Number.isFinite(fonts[i]))e.style.setProperty('font-size',(fonts[i]*2)+'px','important')});
    return {elementi:nodes.length,proprieta:['font-size'],fattore:2};
  }
  if(mode==='spaziatura'){
    nodes.forEach(e=>{
      e.style.setProperty('line-height','1.5','important');
      e.style.setProperty('letter-spacing','.12em','important');
      e.style.setProperty('word-spacing','.16em','important');
      if(e.tagName==='P')e.style.setProperty('margin-bottom','2em','important');
    });
    return {elementi:nodes.length,proprieta:['line-height','letter-spacing','word-spacing','margin-bottom (p)'],
      line_height:1.5,letter_spacing_em:.12,word_spacing_em:.16,paragraph_spacing_em:2};
  }
  return {proprieta:[]};
}"""

def layout_compare37(base,current,mode):
    # Le intestazioni e i menu responsive cambiano intenzionalmente: comparare il main.
    # Per gli override nello stesso viewport confrontare anche il resto dei testi/controlli.
    same_view=mode in ("testo200","spaziatura")
    def index(rows):return {x["key"]:x for x in rows if same_view or x["main"]}
    bt,ct=index(base["testi"]),index(current["testi"])
    bc,cc=index(base["controlli"]),index(current["controlli"])
    missing_t=[bt[k] for k in bt.keys()-ct.keys()]
    missing_c=[bc[k] for k in bc.keys()-cc.keys()]
    out={"testi_baseline":len(bt),"testi_presenti":len(ct),"controlli_baseline":len(bc),"controlli_presenti":len(cc),
         "testi_non_rilevati":len(missing_t),"controlli_non_rilevati":len(missing_c),
         "dettaglio_testi_non_rilevati":missing_t[:30],"dettaglio_controlli_non_rilevati":missing_c[:30],
         "testi_variati":[{"key":k,"prima":bt[k]["testo"][:100],"dopo":ct[k]["testo"][:100]}
            for k in sorted(bt.keys()&ct.keys()) if bt[k]["testo"]!=ct[k]["testo"]][:30]}
    if mode=="testo200":
        ratios=[(k,ct[k]["font_px"]/bt[k]["font_px"]) for k in bt.keys()&ct.keys() if bt[k]["font_px"]>0]
        cr=[(k,cc[k]["font_px"]/bc[k]["font_px"]) for k in bc.keys()&cc.keys() if bc[k]["font_px"]>0]
        out["testi_rapporto_font"]={"misurati":len(ratios),"minimo":min((v for _,v in ratios),default=None),
            "sotto_1_99":sum(v<1.99 for _,v in ratios),"dettagli":[{"key":k,"rapporto":v} for k,v in ratios if v<1.99][:30]}
        out["controlli_rapporto_font"]={"misurati":len(cr),"minimo":min((v for _,v in cr),default=None),
            "sotto_1_99":sum(v<1.99 for _,v in cr)}
    if mode=="spaziatura":
        violations=[]
        for t in ct.values():
            fs=t["font_px"]
            if fs<=0:continue
            checks={"interlinea":(t["line_px"] or 0)/fs,"lettere":t["letter_px"]/fs,"parole":t["word_px"]/fs}
            if t["tag"]=="P":checks["paragrafo"]=(t["par_margin_px"] or 0)/fs
            minima={"interlinea":1.5,"lettere":.12,"parole":.16,"paragrafo":2}
            for k,v in checks.items():
                if v+0.005<minima[k]:violations.append({"key":t["key"],"proprieta":k,"rapporto":v})
        out["override_non_raggiunti"]=len(violations)
        out["dettagli_override"]=violations[:30]
    return out

def layout_audit37(ctx,origin,name,width,evidence_budget):
    # 3 scenari per ognuna delle 46 combinazioni di base.
    # La larghezza 720x422 simula esclusivamente lo spazio CSS di 1440x844 a zoom 200%.
    # Il raddoppio dei font e' una prova di stress separata, non uno zoom nativo.
    modes=[("testo200",width,844,"1.4.4"),("spaziatura",width,844,"1.4.12")]
    modes.append(("reflow320",320,844,"1.4.10") if width==390 else ("zoom200_viewport",720,422,"1.4.4"))
    rows=[]
    page=ctx.new_page()
    try:
        def fresh(w,h):
            page.set_viewport_size({"width":w,"height":h})
            page.goto(origin+"/"+name,wait_until="load")
            page.evaluate("document.fonts.ready")
            page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        fresh(width,844)
        baseline=page.evaluate(LAYOUT_INSPECT_JS)
        for mode,w,h,criterion in modes:
            row={"scenario":mode,"criterio":criterion,"viewport_base":width,"viewport_test":w,"altezza_test":h,
                 "stato_manuale":"DA VERIFICARE","overflow_base_px":baseline["overflow_documento_px"],
                 "conteggi_base":baseline["conteggi"]}
            rows.append(row)
            try:
                fresh(w,h)
                row["override"]=page.evaluate(LAYOUT_OVERRIDE_JS,mode)
                page.evaluate("document.fonts.ready")
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                now=page.evaluate(LAYOUT_INSPECT_JS)
                row["confronto"]=layout_compare37(baseline,now,mode)
                row["diagnostica"]={k:v for k,v in now.items() if k not in ("testi","controlli")}
                row["delta_candidati"]={k:v-baseline["conteggi"].get(k,0) for k,v in now["conteggi"].items()}
                # Screenshot di stato normale campionati: massimo 3 casi per scenario/base,
                # tra cui home e contatti. Non eseguire azioni che inviano dati.
                budget_key=(mode,width)
                if name in ("index.html","parliamone.html") or (now["candidati_totali"] and evidence_budget[budget_key]<1):
                    if name not in ("index.html","parliamone.html"):evidence_budget[budget_key]+=1
                    file=f"fase37-{Path(name).stem}-{width}-{mode}-layout.png"
                    page.screenshot(path=str(OUT/file),animations="disabled",scale="css",caret="hide")
                    row["evidenza_layout"]=file
                page.keyboard.press("Tab")
                focus=page.evaluate(FOCUS_ACTIVE_JS)
                row["skip_focus"]=focus
                row["skip_primo_tab_visibile_indicativo"]=bool(focus and focus["focus_visible"] and
                    page.locator(".skip").count()==1 and page.locator(".skip").evaluate("(e)=>e===document.activeElement")
                    and focus["punti_scoperti"]>0)
                if name in ("index.html","parliamone.html"):
                    file=f"fase37-{Path(name).stem}-{width}-{mode}-skip.png"
                    page.screenshot(path=str(OUT/file),animations="disabled",scale="css",caret="hide")
                    row["evidenza_skip"]=file
                    if page.locator(".nav-toggle").is_visible():
                        # Attivare realmente il menu con tastiera, verificare visibilita e uscita.
                        for _ in range(25):
                            page.keyboard.press("Tab")
                            if page.locator(".nav-toggle").evaluate("(e)=>e===document.activeElement"):
                                page.keyboard.press("Enter")
                                row["menu_aperto"]=page.locator("#main-nav").is_visible()
                                page.keyboard.press("Escape")
                                row["menu_chiuso_focus"]=not page.locator("#main-nav").is_visible() and page.locator(".nav-toggle").evaluate("(e)=>e===document.activeElement")
                                break
                    if name=="parliamone.html":
                        # Verificare che il controllo di consenso sia raggiungibile, NON attivare il submit.
                        for _ in range(80):
                            page.keyboard.press("Tab")
                            if page.locator("#privacy-check").evaluate("(e)=>e===document.activeElement"):
                                row["consenso_raggiunto_tab"]=True
                                row["consenso_focus"]=page.evaluate(FOCUS_ACTIVE_JS)
                                break
                        else:row["consenso_raggiunto_tab"]=False
            except Exception as exc:
                row["motivo"]="scenario incompleto: "+type(exc).__name__+": "+str(exc).splitlines()[0][:180]
    except Exception as exc:
        # Distinguere esplicitamente i mancanti da una prova superata.
        for mode,w,h,criterion in modes:
            if not any(r["scenario"]==mode for r in rows):
                rows.append({"scenario":mode,"criterio":criterion,"viewport_base":width,"viewport_test":w,
                    "stato_manuale":"DA VERIFICARE","motivo":"baseline non disponibile: "+type(exc).__name__})
    finally:page.close()
    return rows

def phase37_summary(report):
    cases=[(p["page"],r) for p in report["pages"] for r in p.get("layout_fase37",[])]
    contrast=[r for p in report["pages"] for r in p.get("contrasto_complementare_fase36",[])]
    h3=next((r for r in contrast if r["selettore"]==".quote-panel > h3"),{})
    groups={}
    for mode in ("testo200","spaziatura","reflow320","zoom200_viewport"):
        rows=[(name,r) for name,r in cases if r["scenario"]==mode];ok=[(n,r) for n,r in rows if "motivo" not in r and "diagnostica" in r]
        groups[mode]={"registrati":len(rows),"completati":len(ok),"incompleti":len(rows)-len(ok),
          "overflow_documento":sum(r["diagnostica"]["overflow_documento_px"]>2 for _,r in ok),
          "con_candidati":sum(r["diagnostica"]["candidati_totali"]>0 for _,r in ok),
          "testi_non_rilevati":sum(r["confronto"]["testi_non_rilevati"] for _,r in ok),
          "controlli_non_rilevati":sum(r["confronto"]["controlli_non_rilevati"] for _,r in ok),
          "skip_rilevato":sum(r.get("skip_primo_tab_visibile_indicativo",False) for _,r in ok),
          "font_sotto_1_99":sum(r["confronto"].get("testi_rapporto_font",{}).get("sotto_1_99",0) for _,r in ok),
          "spaziatura_non_raggiunta":sum(r["confronto"].get("override_non_raggiunti",0) for _,r in ok),
          "pagine_con_overflow":[{"pagina":n,"base":r["viewport_base"],"px":r["diagnostica"]["overflow_documento_px"]} for n,r in ok if r["diagnostica"]["overflow_documento_px"]>2]}
    return {"riferimento_collaudo19":{"run":49793053732,"commit":"171d3872825112182ed39743e86113c753e8caf2",
      "sha256_zip":"6acaa2006715501cb6e8c0311f889ef3a39e95899a88e86dfcbf6ad5b2c2b3c5",
      "pagine_viewport":46,"violazioni_axe":0,"errori":0,"skip":46,"stop_tab":1043,
      "menu_booleani":88,"link_submenu_in_ordine":32,"misure_base":4,
      "h3_motivo":"rettangolo esteso di 1 pixel sopra crop","rapporti_base":[7.805608498361022,9.460496356188846,9.357529396638341,9.357529396638341]},
      "riquadro_h3":h3.get("misura_complementare",{}),
      "misure_base_complementari":sum("minimo_base" in r.get("misura_complementare",{}) for r in contrast),
      "scenari_registrati":len(cases),"scenari_attesi":len(report["pages"])*3,"riepilogo_scenari":groups,
      "nota":"Candidati geometrici e inventari non equivalgono a perdita confermata. Zoom CSS equivalente e font-size "
          "200% sono simulazioni distinte, da verificare anche con zoom nativo e altri browser; spaziatura applicata solo per test."}

def selftest_layout37(browser):
    context=browser.new_context(viewport={"width":320,"height":844},reduced_motion="reduce")
    try:
        page=context.new_page()
        page.set_content("""<style>body{margin:0;font:16px Arial}
          .clip{width:80px;height:20px;overflow:hidden;white-space:nowrap}
          .wide{width:420px}</style>
          <main><p class="clip">Questo testo non entra nella scatola.</p>
          <p class="wide">Test larghezza</p><button>Conferma</button></main>""")
        base=page.evaluate(LAYOUT_INSPECT_JS)
        assert base["overflow_documento_px"]>=100
        assert base["conteggi"].get("testo_ritaglio_potenziale",0)>0
        page.evaluate(LAYOUT_OVERRIDE_JS,"testo200")
        after=page.evaluate(LAYOUT_INSPECT_JS)
        scale=layout_compare37(base,after,"testo200")
        assert scale["testi_rapporto_font"]["minimo"]>=1.99
        page.evaluate(LAYOUT_OVERRIDE_JS,"spaziatura")
        spaced=layout_compare37(after,page.evaluate(LAYOUT_INSPECT_JS),"spaziatura")
        assert spaced["override_non_raggiunti"]==0
        # Caso sintetico equivalente al crop h3 eccedente di un pixel.
        page.set_content('<p style="margin:30px;background:white;color:black">TEST</p>')
        loc=page.locator("p");cap,geom=fixed_viewport_capture(page,loc,padding=2)
        meta=loc.evaluate(INDEPENDENT_TEXT_JS)
        loc.evaluate("(e)=>e.style.setProperty('-webkit-text-fill-color','transparent','important')")
        measured=page.evaluate(BACKGROUND_RECT_RATIO_JS,{"png":base64.b64encode(cap()).decode("ascii"),
            "fg":[0,0,0],"rects":meta["rects"],"geometry":geom,"threshold":4.5})
        assert abs(measured["minimo_base"]["rapporto"]-21)<.01
        print("SELF-TEST FASE 3.7: crop esteso, overflow, raddoppio font e spaziatura")
    finally:context.close()

# Fase 3.8: verifica semantica dei candidati layout e stati espansi.
# Non escludere silenziosamente gli sr-only dal report geometrico:
# correlare per chiave DOM e scenario soltanto dopo esame del nome accessibile.
SR_ONLY_JS38=r"""e=>{
  const key=n=>{const p=[];for(let v=n;v&&v!==document.body;v=v.parentElement)
    p.unshift([...v.parentElement.children].indexOf(v)+1);return p.join('.')};
  const s=getComputedStyle(e),b=e.getBoundingClientRect(),a=e.closest('a[href]');
  const suffix=e.textContent.trim(),label=a?[...a.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').trim():'';
  const heading=a?.closest('article')?.querySelector('h3')?.textContent.trim()||'';
  const clip=s.clip.replace(/\s/g,'');
  const hiddenAncestor=!!e.closest('[aria-hidden=true],[hidden],[inert]');
  const styleHidden=[e,...(function(n){const p=[];while(n.parentElement){n=n.parentElement;p.push(n)}return p})(e)]
    .some(n=>{const c=getComputedStyle(n);return c.display==='none'||c.visibility==='hidden'||c.contentVisibility==='hidden'});
  let local=false;try{local=!!a&&new URL(a.href,location.href).origin===location.origin}catch(_){}
  return {key:key(e),suffix,label,heading,href:a?.getAttribute('href')||null,
    intenzionalmente_ritagliato:s.position==='absolute'&&b.width<=1.01&&b.height<=1.01&&
      s.overflowX==='hidden'&&s.overflowY==='hidden'&&/^rect\(0px,0px,0px,0px\)$/.test(clip),
    stili:{position:s.position,clip:s.clip,overflowX:s.overflowX,overflowY:s.overflowY,w:b.width,h:b.height},
    non_escluso_da_aria_e_dom:!hiddenAncestor&&!styleHidden,span_non_focusabile:e.tabIndex<0,
    link_focusabile:!!a&&a.tabIndex>=0,href_locale:local};
}"""
DOM_KEY_JS38=r"""e=>{const p=[];for(let n=e;n&&n!==document.body;n=n.parentElement)
    p.unshift([...n.parentElement.children].indexOf(n)+1);return p.join('.')}"""

def normalized38(value):
    return " ".join((value or "").split())

def modes38(width):
    return [("normale",width,844),("testo200",width,844),("spaziatura",width,844),
            ("reflow320",320,844) if width==390 else ("zoom200_viewport",720,422)]

def sr_only_audit38(ctx,origin,name,width):
    if name!="servizi.html":return []
    import re
    rows=[]
    page=ctx.new_page()
    try:
        for mode,w,h in modes38(width):
            case={"scenario":mode,"viewport_base":width,"viewport_test":w,"stato_manuale":"DA VERIFICARE","elementi":[]}
            rows.append(case)
            try:
                page.set_viewport_size({"width":w,"height":h})
                page.goto(origin+"/"+name,wait_until="load")
                page.evaluate("document.fonts.ready")
                case["override"]=page.evaluate(LAYOUT_OVERRIDE_JS,mode)
                page.evaluate("document.fonts.ready")
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                spans=page.locator(".sr-only")
                case["inventario"]=spans.count()
                for i in range(spans.count()):
                    s=spans.nth(i);data=s.evaluate(SR_ONLY_JS38)
                    case["elementi"].append(data)
                    topic=normalized38(data["suffix"]).lstrip(":").strip()
                    visible=normalized38(data["label"])
                    data["argomento"]=topic
                    if not visible or not topic or not data["href"]:
                        data["motivo"]="etichetta o collegamento non determinabile";continue
                    data["coerente_titolo_scheda"]=topic==normalized38(data["heading"])
                    # Non dedurre il nome accessibile dal DOM: verificarlo con get_by_role.
                    # Il parser tollera solo gli spazi variabili intorno ai due punti.
                    pattern=re.compile(r"^"+re.escape(visible)+r"\s*:\s*"+re.escape(topic)+r"$")
                    by_role=page.get_by_role("link",name=pattern)
                    data["nome_atteso"]=visible+": "+topic
                    data["nome_accessibile_univoco"]=by_role.count()==1
                    parent=s.locator("xpath=ancestor::a[1]")
                    data["nome_accessibile_corrisponde_al_link"]=parent.and_(by_role).count()==1
                    data["snapshot_accessibile"]=parent.aria_snapshot(timeout=3000)
                    data["esito_semantico_indicativo"]=all(data.get(k,False) for k in (
                        "intenzionalmente_ritagliato","non_escluso_da_aria_e_dom","span_non_focusabile",
                        "link_focusabile","href_locale","coerente_titolo_scheda","nome_accessibile_univoco",
                        "nome_accessibile_corrisponde_al_link"))
                # Tutti i link target hanno un nome distinto, non solo il CTA generico.
                names=[x.get("nome_atteso") for x in case["elementi"]]
                case["nomi_distinti"]=len(names)==len(set(names)) and None not in names
                case["nomi_accessibili_verificati"]=sum(x.get("esito_semantico_indicativo",False) for x in case["elementi"])
            except Exception as exc:
                case["motivo"]="test sr-only incompleto: "+type(exc).__name__+": "+str(exc).splitlines()[0][:200]
    finally:page.close()
    return rows

def faq_audit38(ctx,origin,name,width):
    if name!="come-lavoriamo.html":return []
    rows=[];baseline=None
    page=ctx.new_page()
    try:
        for mode,w,h in modes38(width):
            case={"scenario":mode,"viewport_base":width,"viewport_test":w,"stato_manuale":"DA VERIFICARE","faq":[]}
            rows.append(case)
            try:
                page.set_viewport_size({"width":w,"height":h})
                page.goto(origin+"/"+name,wait_until="load")
                page.evaluate("document.fonts.ready")
                case["override"]=page.evaluate(LAYOUT_OVERRIDE_JS,mode)
                page.evaluate("document.fonts.ready")
                details=page.locator(".faq-grid details")
                case["faq_totali"]=details.count()
                def active(loc):return loc.evaluate("(e)=>e===document.activeElement")
                def open_state(loc):return loc.evaluate("(e)=>e.open")
                def tab_to(loc):
                    if active(loc):return True
                    for _ in range(120):
                        page.keyboard.press("Tab")
                        if active(loc):return True
                    return False
                for i in range(details.count()):
                    d=details.nth(i);s=d.locator("summary");p=d.locator("p")
                    item={"indice":i+1,"key_summary":s.evaluate(DOM_KEY_JS38),
                          "key_risposta":p.evaluate(DOM_KEY_JS38),"domanda":normalized38(s.text_content()),
                          "risposta":normalized38(p.text_content())}
                    case["faq"].append(item)
                    item["chiuso_iniziale"]=not open_state(d)
                    item["snapshot_chiuso"]=d.aria_snapshot(timeout=3000)
                    prefix=item["risposta"][:45]
                    item["risposta_assente_da_albero_chiuso"]=prefix not in normalized38(item["snapshot_chiuso"])
                    item["raggiunto_tab"]=tab_to(s)
                    if not item["raggiunto_tab"]:continue
                    f=page.evaluate(FOCUS_ACTIVE_JS)
                    item["focus"]=f
                    item["focus_visibile_indicativo"]=bool(f and f["focus_visible"] and f["punti_scoperti"]>0)
                    page.keyboard.press("Enter")
                    item["aperto_enter"]=open_state(d)
                    item["risposta_visibile"]=p.is_visible()
                    item["snapshot_aperto"]=d.aria_snapshot(timeout=3000)
                    item["risposta_nell_albero_aperto"]=prefix in normalized38(item["snapshot_aperto"])
                    item["focus_dopo_enter"]=active(s)
                    if item["aperto_enter"]:
                        page.keyboard.press("Space")
                        item["chiuso_space"]=not open_state(d)
                        item["focus_dopo_chiusura"]=active(s)
                        page.keyboard.press("Space")
                        item["riaperto_space"]=open_state(d)
                        item["focus_dopo_riapertura"]=active(s)
                    # Lasciare aperto per misurare tutte le risposte in uno stato comune.
                    item["aperto_finale"]=open_state(d)
                    if i==0:
                        filename=f"fase38-faq-{width}-{mode}-prima-aperta.png"
                        page.screenshot(path=str(OUT/filename),animations="disabled",scale="css",caret="hide")
                        case["evidenza_prima"]=filename
                keys={item[k] for item in case["faq"] for k in ("key_summary","key_risposta")}
                layout=page.evaluate(LAYOUT_INSPECT_JS)
                faq_layout={**layout,"testi":[x for x in layout["testi"] if x["key"] in keys],
                    "controlli":[x for x in layout["controlli"] if x["key"] in keys]}
                case["faq_tutti_aperti"]=all(x.get("aperto_finale",False) for x in case["faq"]) and len(case["faq"])==4
                case["faq_risposte_rilevate"]=sum(x["key"] in {q["key_risposta"] for q in case["faq"]} for x in faq_layout["testi"])
                case["candidati_faq"]=[x for x in layout["candidati"] if x["key"] in keys]
                case["overflow_documento_px"]=layout["overflow_documento_px"]
                case["testi_faq"]=faq_layout["testi"]
                if mode=="normale":baseline=faq_layout
                elif baseline is not None:case["confronto_aperto"]=layout_compare37(baseline,faq_layout,mode)
                filename=f"fase38-faq-{width}-{mode}-tutte-aperte.png"
                page.screenshot(path=str(OUT/filename),animations="disabled",scale="css",caret="hide")
                case["evidenza_finale"]=filename
            except Exception as exc:
                case["motivo"]="test FAQ incompleto: "+type(exc).__name__+": "+str(exc).splitlines()[0][:200]
    finally:page.close()
    return rows

def phase38_summary(report):
    sr=[c for p in report["pages"] for c in p.get("sr_only_fase38",[])]
    faq=[c for p in report["pages"] for c in p.get("faq_fase38",[])]
    elems=[e for c in sr for e in c["elementi"]]
    questions=[q for c in faq for q in c["faq"]]
    checks=("chiuso_iniziale","risposta_assente_da_albero_chiuso","raggiunto_tab","focus_visibile_indicativo",
        "aperto_enter","risposta_visibile","risposta_nell_albero_aperto","focus_dopo_enter","chiuso_space",
        "focus_dopo_chiusura","riaperto_space","focus_dopo_riapertura","aperto_finale")
    # Collegare i candidati dei 138 scenari ai nomi accessibili concretamente verificati.
    # Il dato originario resta immutato; i casi non correlabili restano aperti.
    candidates=[];missing_faq=[]
    for p in report["pages"]:
        sr_index={c["scenario"]:{e["key"] for e in c["elementi"] if e.get("esito_semantico_indicativo")}
            for c in p.get("sr_only_fase38",[]) if not c.get("motivo")}
        faq_index={c["scenario"]:{q["key_risposta"] for q in c["faq"] if
            all(q.get(k,False) for k in checks)} for c in p.get("faq_fase38",[]) if not c.get("motivo")}
        for l in p.get("layout_fase37",[]):
            mode=l["scenario"]
            for x in l.get("diagnostica",{}).get("candidati",[]):
                candidates.append({"pagina":p["page"],"viewport":p["viewport"],"scenario":mode,
                    "key":x["key"],"tipo":x["tipo"],
                    "ricondotto_a_sr_only_verificato":x["key"] in sr_index.get(mode,set())})
            for x in l.get("confronto",{}).get("dettaglio_testi_non_rilevati",[]):
                missing_faq.append({"pagina":p["page"],"viewport":p["viewport"],"scenario":mode,"key":x["key"],
                    "risposta_rilevata_in_stato_aperto_e_interazione":x["key"] in faq_index.get(mode,set())})
    contrast=[r for p in report["pages"] for r in p.get("contrasto_complementare_fase36",[])]
    valid=[r for r in contrast if "minimo_base" in r.get("misura_complementare",{})]
    return {"riferimento_collaudo20":{"run":49794869124,"commit":"223cf67420835ddf5a4abd1e6799a28a69c4df8c",
       "sha256_zip":"19f5a294102506b6b2e3b52f7e0391c00f2a990d4f57902f17f6a55b5cecd439",
       "scenari":138,"overflow_documento":0,"candidati_sr_only":87,"testi_faq_non_rilevati":8,
       "violazioni_axe":0,"rapporti_base":[5.352332658528412,7.805608498361022,9.460496356188846,9.357529396638341,9.357529396638341]},
       "contrast_base":[{"selettore":r["selettore"],"rapporto":r["misura_complementare"]["minimo_base"]["rapporto"],
         "soglia":r["misura_complementare"]["soglia_indicativa"],"stato_manuale":"DA VERIFICARE"} for r in valid],
       "sr_scenari":len(sr),"sr_scenari_completi":sum("motivo" not in c and c.get("inventario")==13 for c in sr),
       "sr_elementi":len(elems),"sr_elementi_verificati":sum(e.get("esito_semantico_indicativo",False) for e in elems),
       "faq_scenari":len(faq),"faq_scenari_completi":sum("motivo" not in c and c.get("faq_totali")==4 for c in faq),
       "faq":len(questions),"faq_interazioni_indicative_complete":sum(all(q.get(k,False) for k in checks) for q in questions),
       "faq_risposte_rilevate":sum(c.get("faq_risposte_rilevate",0) for c in faq),
       "faq_scenari_tutti_aperti":sum(c.get("faq_tutti_aperti",False) for c in faq),
       "faq_scenari_con_candidati":sum(bool(c.get("candidati_faq")) for c in faq),
       "faq_scenari_con_overflow":sum(c.get("overflow_documento_px",0)>2 for c in faq),
       "faq_scenari_font_sotto_1_99":sum(c.get("confronto_aperto",{}).get("testi_rapporto_font",{}).get("sotto_1_99",0) for c in faq),
       "faq_scenari_override_spaziatura_non_raggiunti":sum(c.get("confronto_aperto",{}).get("override_non_raggiunti",0) for c in faq),
       "candidati_layout_correlati":sum(x["ricondotto_a_sr_only_verificato"] for x in candidates),
       "candidati_layout_totali_dettagliati":len(candidates),"candidati_layout":candidates,
       "testi_non_rilevati_correlati_faq":sum(x["risposta_rilevata_in_stato_aperto_e_interazione"] for x in missing_faq),
       "testi_non_rilevati_totali_dettagliati":len(missing_faq),"testi_non_rilevati":missing_faq,
       "nota":"La correlazione conserva i candidati originali; aria snapshot e get_by_role non sostituiscono "
              "un lettore di schermo. FAQ aperte con tastiera, font-size e viewport simulati, nessuna dichiarazione di conformita."}

def evidence_matrix38(report):
    # Registro dei risultati, non dichiarazione di conformita o sostituto del CSV manuale.
    s34=report["riepilogo_fase34"];s35=report["riepilogo_fase35"];s36=report["riepilogo_fase36"]
    s37=report["riepilogo_fase37"];s38=report["riepilogo_fase38"]
    incomplete=sum(len(v["targets"]) for p in report["pages"] for v in p["axe"]["incomplete"])
    def row(sc,title,evidence,remaining):
        return {"criterio":sc,"titolo":title,"evidenza":evidence,"residuo":remaining,"stato":"EVIDENZA PARZIALE - DA VERIFICARE"}
    return {"standard":"WCAG 2.2 AA","conformita_dichiarata":False,"occorrenze_registro_manual":incomplete,
      "violazioni_axe":report["accessibility_violations"],"errori_audit":len(report["errors"]),
      "criteri":[
      row("1.4.3","Contrasto minimo",s38["contrast_base"],"Contrast base senza ombre, altri stati e verifica manuale 306 occorrenze"),
      row("1.4.4","Ingrandimento del testo",{"scenari":s37["riepilogo_scenari"]["testo200"],"faq":s38["faq_scenari_tutti_aperti"]},"Zoom nativo e altri browser"),
      row("1.4.10","Reflow",s37["riepilogo_scenari"]["reflow320"],"Controllo visivo completo, eccezioni e zoom nativo"),
      row("1.4.12","Spaziatura",s37["riepilogo_scenari"]["spaziatura"],"Controllo visivo e stati dinamici"),
      row("2.1.1","Tastiera",{"stop":s34["stop_tab_osservati"],"faq":s38["faq_interazioni_indicative_complete"],"menu":s36["menu"]},"Interazioni ulteriori e tecnologie assistive"),
      row("2.1.2","Nessun intrappolamento tastiera",s34["fine_sequenze"],"Altri stati e browser"),
      row("2.4.1","Salto blocchi",{"skip":s35["skip_rendering_indicativo"]},"Verifica assistiva e destinazione"),
      row("2.4.3","Ordine del focus",{"shift_tab":s34["shift_tab_ritorno"],"faq":s38["faq_interazioni_indicative_complete"]},"Coerenza logica e visiva"),
      row("2.4.4","Scopo collegamenti",{"sr":s38["sr_elementi_verificati"]},"Contesto e altri collegamenti"),
      row("2.4.7 / 2.4.11","Focus visibile e non occultato",{"focus_css":s34["focus_visible_css"],"totalmente_coperti":s34["stop_senza_punti_scoperti"]},"Controllo visivo di tutti gli stati"),
      row("2.5.3","Etichetta nel nome",{"sr":s38["sr_elementi_verificati"]},"Altri componenti e comandi vocali"),
      row("3.3.1 / 3.3.2","Errori, etichette e istruzioni",s36["moduli"],"Revisione manuale e invio reale non esercitato"),
      row("4.1.2","Nome ruolo valore",{"sr":s38["sr_elementi_verificati"],"faq":s38["faq_interazioni_indicative_complete"]},"Test assistivi reali"),
      row("4.1.3","Messaggi di stato",s36["moduli"],"Annuncio con lettore di schermo")],
      "nota":"Altri criteri e requisiti di conformita non rappresentati qui restano da valutare; nessun esito manuale viene automatizzato."}

def selftest_semantics38(browser):
    context=browser.new_context(viewport={"width":390,"height":844},reduced_motion="reduce")
    try:
        import re
        page=context.new_page()
        page.set_content("""<style>.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;
          clip:rect(0,0,0,0);white-space:nowrap}</style>
          <article><h3>Servizio test</h3><a href="#main">Apri <span aria-hidden="true">→</span>
          <span class="sr-only">: Servizio test</span></a></article>
          <main id="main"><details><summary>Domanda test</summary><p>Risposta test</p></details></main>""")
        a=page.get_by_role("link",name=re.compile(r"^Apri\s*:\s*Servizio test$"))
        assert a.count()==1
        props=page.locator(".sr-only").evaluate(SR_ONLY_JS38)
        assert props["intenzionalmente_ritagliato"] and props["non_escluso_da_aria_e_dom"]
        d=page.locator("details");s=d.locator("summary")
        assert "Risposta test" not in d.aria_snapshot(timeout=3000)
        page.keyboard.press("Tab");page.keyboard.press("Tab")
        assert s.evaluate("(e)=>e===document.activeElement")
        page.keyboard.press("Enter")
        assert d.evaluate("(e)=>e.open") and "Risposta test" in d.aria_snapshot(timeout=3000)
        page.keyboard.press("Space")
        assert not d.evaluate("(e)=>e.open")
        print("SELF-TEST FASE 3.8: nome accessibile sr-only e FAQ con tastiera")
    finally:context.close()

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
            selftest_rendered(browser)
            selftest_segments(browser)
            selftest_keyboard(browser)
            selftest_complementary36(browser)
            selftest_layout37(browser)
            selftest_semantics38(browser)
            layout_evidence_budget=Counter()
            evidence_budget=[12,4]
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
                diagnostics=contrast_diagnostics(page, axe)
                samples=rendered_diagnostics(page,diagnostics,f"{Path(name).stem}-{width}",evidence_budget)
                record={"page":name,"viewport":width,"axe":axe,"metrics":metrics,
                        "diagnostica_contrasto":diagnostics,"campioni_sfondo_fase31":samples,
                        "residui_collaudo14":residual_evidence(page,name,width),
                        "residui_collaudo15":review_phase33(page,name,width)}
                if name=="network-professionale.html":
                    record["regressione_footnote"]=footnote_regression(page,width,errors)
                record["residui_fase34"]=review_phase34(page,origin,name,width)
                record["audit_tastiera_fase34"]=keyboard_focus_audit(page,origin,name,width)
                report["pages"].append(record)
                if not {"DM Sans","Manrope"}.issubset(set(metrics["fonts"])): errors.append(f"{name} {width}: font locali non caricati")
                if not any(r["path"].endswith(".woff2") for r in metrics["font_resources"]): errors.append(f"{name} {width}: font WOFF2 non caricati")
                unsafe=page.locator('a[target="_blank"]').evaluate_all("""links => links.filter(a=>!a.relList.contains("noopener")&&!a.relList.contains("noreferrer")).length""")
                if unsafe: errors.append(f"{name} {width}: collegamenti target blank senza protezione")
                if metrics["cookies"] or metrics["storage_keys"]: errors.append(name+": storage o cookie presenti")
                if not metrics["title"] or not metrics["description"] or not metrics["lang"]: errors.append(name+": metadati mancanti")
                for v in axe["violations"]:
                    print("ACCESSIBILITA",name,width,v["id"],v["impact"],len(v["nodes"]))
                print("RISORSE",name,width,metrics["resource_count"],metrics["transfer_bytes"],"byte",metrics["load_ms"],"ms")
                record["contrasto_complementare_fase36"]=independent_contrast_audit(page,origin,name,width)
                record["interazioni_fase36"]=interaction_audit36(page,origin,name,width)
                record["layout_fase37"]=layout_audit37(ctx,origin,name,width,layout_evidence_budget)
                record["sr_only_fase38"]=sr_only_audit38(ctx,origin,name,width)
                record["faq_fase38"]=faq_audit38(ctx,origin,name,width)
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
    report["riepilogo_fase32"]=phase32_summary(report)
    if len(report["riepilogo_fase32"]["regressione_footnote"])!=2:
        errors.append("Test obbligatorio Network footnote mancante")
    if report["riepilogo_fase32"]["residui_registrati"]!=len(RESIDUAL_14):
        errors.append("Inventario residui collaudo 14 incompleto")
    print("FASE 3.2", {k:v for k,v in report["riepilogo_fase32"].items() if k not in ("regressione_footnote","riferimento_collaudo14")})
    report["riepilogo_fase33"]=phase33_summary(report)
    if report["riepilogo_fase33"]["residui_registrati"]!=len(RESIDUAL_15):
        errors.append("Inventario residui collaudo 15 incompleto")
    print("FASE 3.3",{k:v for k,v in report["riepilogo_fase33"].items() if k!="riferimento_collaudo15"})
    report["riepilogo_fase34"]=phase34_summary(report)
    if report["riepilogo_fase34"]["segmenti_residui_registrati"]!=len(RESIDUAL_16):
        errors.append("Inventario residui collaudo 16 incompleto")
    if report["riepilogo_fase34"]["pagine_viewport_tastiera"]!=len(report["pages"]):
        errors.append("Inventario audit tastiera incompleto")
    print("FASE 3.4",{k:v for k,v in report["riepilogo_fase34"].items() if k!="riferimento_collaudo16"})
    report["riepilogo_fase35"]=phase35_summary(report)
    print("FASE 3.5",{k:v for k,v in report["riepilogo_fase35"].items() if k!="riferimento_collaudo17"})
    report["riepilogo_fase36"]=phase36_summary(report)
    print("FASE 3.6",report["riepilogo_fase36"])
    report["riepilogo_fase37"]=phase37_summary(report)
    print("FASE 3.7",report["riepilogo_fase37"])
    report["riepilogo_fase38"]=phase38_summary(report)
    print("FASE 3.8",{k:v for k,v in report["riepilogo_fase38"].items() if k not in ("candidati_layout","testi_non_rilevati")})
    report["errors"]=errors
    report["matrice_evidenze_wcag22"]=evidence_matrix38(report)
    report["riepilogo_contrasto_fase3"]=contrast_summary(report)
    print("DIAGNOSTICA CONTRASTO",report["riepilogo_contrasto_fase3"]["indicazioni"])
    report["riepilogo_sfondo_fase31"]=rendered_summary(report)
    print("CAMPIONAMENTO SFONDO",report["riepilogo_sfondo_fase31"]["indicazioni"])
    (OUT/"audit-avanzato.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    write_manual_review(report)
    print("AUDIT",len(report["pages"]),"pagine;",len(report["old_urls"]),"URL storici;",len(report["external_requests"]),"richieste esterne;",report["accessibility_violations"],"violazioni axe per pagina/regola")
    for e in errors: print("ERRORE:",e)
    # Le violazioni confermate bloccano il test; gli esiti incompleti richiedono controllo manuale.
    return bool(errors)
if __name__=="__main__":
    raise SystemExit(main())
