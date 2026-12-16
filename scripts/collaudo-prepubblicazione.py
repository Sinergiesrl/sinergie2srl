#!/usr/bin/env python3
"""Fase 4.0: verifica integrata locale, nessun invio, merge o deploy."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from urllib.parse import urlsplit, unquote
from collections import Counter
import json
import re
import statistics
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/".anteprime-collaudo"
OUT.mkdir(exist_ok=True)
PAGES=sorted(p.name for p in ROOT.glob("*.html") if p.name!="promozioni.html")
WIDTHS=(320,390,1440)
ENGINES=("chromium","firefox","webkit")
KEY_PAGES=("index.html","servizi.html","parliamone.html","network-professionale.html")
DOMAIN="https://"+(ROOT/"CNAME").read_text().strip()
SITEMAP=[x.text for x in ET.parse(ROOT/"sitemap.xml").findall("s:url/s:loc",{"s":"http://www.sitemaps.org/schemas/sitemap/0.9"})]
INIT_METRICS=r"""(()=>{
  window.__prepub={supported:[],lcp:null,layoutShifts:[]};
  if(typeof PerformanceObserver==='undefined')return;
  const types=PerformanceObserver.supportedEntryTypes||[];
  window.__prepub.supported=[...types];
  if(types.includes('largest-contentful-paint'))try{
    const observer=new PerformanceObserver(list=>{for(const e of list.getEntries())window.__prepub.lcp=e.startTime});
    observer.observe({type:'largest-contentful-paint',buffered:true});
  }catch(_){}
  if(types.includes('layout-shift'))try{
    const observer=new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)
      window.__prepub.layoutShifts.push({t:e.startTime,v:e.value})});
    observer.observe({type:'layout-shift',buffered:true});
  }catch(_){}
})()"""
METRICS_JS=r"""()=>{
  const n=performance.getEntriesByType('navigation')[0];const rs=performance.getEntriesByType('resource');
  const paints=Object.fromEntries(performance.getEntriesByType('paint').map(e=>[e.name,Math.round(e.startTime)]));
  const observer=window.__prepub||{supported:[],lcp:null,layoutShifts:[]};
  // Session windows per CLS, solo nel periodo di osservazione locale.
  let cls=0,start=null,last=null,score=0;
  for(const e of observer.layoutShifts){
    if(start===null||e.t-last>1000||e.t-start>5000){start=e.t;score=0;}
    score+=e.v;last=e.t;cls=Math.max(cls,score);
  }
  return {navigation:n?{ttfb_ms:Math.round(n.responseStart-n.startTime),dom_ms:Math.round(n.domContentLoadedEventEnd),
      load_ms:Math.round(n.loadEventEnd),transfer_bytes:n.transferSize}:null,
    risorse:rs.map(e=>({path:new URL(e.name).pathname,tipo:e.initiatorType,transfer:e.transferSize||0,encoded:e.encodedBodySize||0,decoded:e.decodedBodySize||0})),
    resource_count:rs.length,resource_transfer_bytes:rs.reduce((a,e)=>a+(e.transferSize||0),0),
    font_resources:rs.filter(e=>/\.(woff2|ttf)(?:[?#]|$)/i.test(e.name)).map(e=>new URL(e.name).pathname),
    fonts_loaded:[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family),
    paint_ms:paints,lcp_observed_ms:observer.lcp===null?null:Math.round(observer.lcp),
    cls_observed:observer.supported.includes('layout-shift')?cls:null,supported_entries:observer.supported,
    sampled_at_ms:Math.round(performance.now())};
}"""
SEO_JS=r"""()=>{
  const attr=(sel,a)=>[...document.querySelectorAll(sel)].map(e=>e.getAttribute(a));
  const ld=[...document.querySelectorAll('script[type="application/ld+json"]')].map(e=>{
    try{const x=JSON.parse(e.textContent);return {valido:true,tipo:x['@type']||null,contesto:x['@context']||null};}
    catch(_){return {valido:false};}
  });
  const image=[...document.images].filter(e=>e.getClientRects().length);
  return {title:document.title,description:attr('meta[name=description]','content'),lang:document.documentElement.lang,
    canonical:attr('link[rel=canonical]','href'),og_url:attr('meta[property="og:url"]','content'),
    og_title:attr('meta[property="og:title"]','content'),og_image:attr('meta[property="og:image"]','content'),
    robots:attr('meta[name=robots]','content'),h1:[...document.querySelectorAll('h1')].map(e=>e.innerText.trim()),
    jsonld:ld,images_visible:image.length,images_alt_missing:image.filter(e=>!e.hasAttribute('alt')).length,
    visible_broken_images:image.filter(e=>e.complete&&e.naturalWidth===0).map(e=>e.getAttribute('src')),
    internal_links:[...document.querySelectorAll('a[href]')].filter(e=>{try{return new URL(e.href).origin===location.origin}catch(_){return false}}).length};
}"""
FOCUS_JS=r"""()=>{
 const e=document.activeElement;if(!e||e===document.body)return null;
 const s=getComputedStyle(e),r=e.getBoundingClientRect();
 const l=Math.max(0,r.left),t=Math.max(0,r.top),rr=Math.min(innerWidth,r.right),b=Math.min(innerHeight,r.bottom);
 let tested=0,uncovered=0;
 if(rr>l&&b>t)for(const fx of [.1,.5,.9])for(const fy of [.1,.5,.9]){
   tested++;const hit=document.elementFromPoint(l+(rr-l)*fx,t+(b-t)*fy);
   if(hit&&(hit===e||e.contains(hit)))uncovered++;
 }
 return {id:e.id,classe:String(e.className),tag:e.tagName,text:(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,100),
    focus_visible:e.matches(':focus-visible'),outline:s.outlineStyle+' '+s.outlineWidth+' '+s.outlineColor,
    points:tested,uncovered,rect:{x:r.x,y:r.y,w:r.width,h:r.height}};
}"""
LAYOUT_JS=r"""()=>({width:innerWidth,client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,
    height:innerHeight,horizontal_overflow:Math.max(0,document.documentElement.scrollWidth-document.documentElement.clientWidth)})"""
AXE_JS=r"""async()=>{const r=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
 return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,targets:v.nodes.map(n=>n.target)})),
 incomplete:r.incomplete.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)})),passes:r.passes.length};}"""

TARGETS_JS=r"""()=>{
 const selector='a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[tabindex]';
 const visible=e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();
 return r.width>0&&r.height>0&&s.visibility==='visible'&&s.display!=='none'&&!e.closest('[inert],[hidden]')};
 const all=[...document.querySelectorAll(selector)].filter(e=>visible(e)&&!e.disabled&&e.tabIndex>=0);
 const fixedSelector='.guide-breadcrumb a,.guide-return a,.guide-aside-more a,.faq-grid summary,#privacy-check,.parliamone-centered .premium-contact-info a[href^="tel:"],.footer p > a[href^="mailto:"]';
 const context=e=>{
  const p=e.closest('p');
  if(!p||getComputedStyle(e).display!=='inline'||e.tagName!=='A')return null;
  const walker=document.createTreeWalker(p,NodeFilter.SHOW_TEXT);let parts=[];
  while(walker.nextNode()){const n=walker.currentNode;if(!n.parentElement.closest('a,button'))parts.push(n.textContent);}
  const outside=parts.join(' ').replace(/\s+/g,' ').trim();
  return {testo_non_interattivo:outside.slice(0,200),frase_indicativa:/[a-zA-ZÀ-ÿ]{3,}/.test(outside)};
 };
 const desc=e=>({tag:e.tagName,id:e.id,classe:String(e.className),testo:(e.getAttribute('aria-label')||e.innerText||e.getAttribute('name')||'').trim().slice(0,100)});
 const targets=all.map(e=>{const r=e.getBoundingClientRect();return {e,r,cx:r.x+r.width/2,cy:r.y+r.height/2,small:r.width<24||r.height<24}});
 const small=targets.filter(t=>t.small).map(t=>{
  const near=targets.filter(u=>u!==t&&!t.e.contains(u.e)&&!u.e.contains(t.e)).filter(u=>{
   if(u.small)return Math.hypot(u.cx-t.cx,u.cy-t.cy)<24;
   const dx=Math.max(u.r.left-t.cx,0,t.cx-u.r.right),dy=Math.max(u.r.top-t.cy,0,t.cy-u.r.bottom);
   return Math.hypot(dx,dy)<12;
  });
  return {...desc(t.e),width:t.r.width,height:t.r.height,vicini:near.map(u=>desc(u.e)),
          inline:getComputedStyle(t.e).display==='inline',contesto:context(t.e),intervento:t.e.matches(fixedSelector),stato:'DA VERIFICARE'};
 });
 const corrected=targets.filter(t=>t.e.matches(fixedSelector)).map(t=>({...desc(t.e),width:t.r.width,height:t.r.height,almeno24:!t.small,
 categoria:t.e.matches('.guide-breadcrumb a,.guide-return a,.guide-aside-more a')?'guide':t.e.matches('.faq-grid summary')?'faq':t.e.matches('#privacy-check')?'checkbox':t.e.matches('.premium-contact-info a')?'contatto':'footer'}));
 return {totali:targets.length,sotto24:small,interventi_fase42:corrected,nota:'Geometria indicativa; eccezioni inline, equivalenti, agente utente e forme reali da valutare manualmente.'};
}"""
PLACEHOLDER_JS=r"""()=>{
 const e=document.querySelector('#message');if(!e)return null;
 const s=getComputedStyle(e),p=getComputedStyle(e,'::placeholder');
 return {testo:e.getAttribute('placeholder'),colore:p.color,opacita:p.opacity,
 sfondo:s.backgroundColor,immagine_sfondo:s.backgroundImage,colore_testo:s.color,
 font_px:s.fontSize,stato:'DA VERIFICARE'};
}"""

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def first_tab(page,selector,limit=100):
    loc=page.locator(selector)
    if loc.count()!=1:return False
    for _ in range(limit):
        if loc.evaluate("(e)=>e===document.activeElement"):return True
        page.keyboard.press("Tab")
    return loc.evaluate("(e)=>e===document.activeElement")

def seo_assess(name,data):
    expected=DOMAIN+"/"+("" if name=="index.html" else name)
    noindex=any("noindex" in (x or "").lower() for x in data["robots"])
    result={"expected":expected,"noindex":noindex,"in_sitemap":expected in SITEMAP,"issues":[]}
    def issue(condition,label):
        if condition:result["issues"].append(label)
    issue(not data["title"].strip(),"title mancante")
    issue(len(data["description"])!=1 or not (data["description"][0] or "").strip(),"description mancante o multipla")
    issue(not data["lang"],"lang mancante")
    issue(len(data["h1"])!=1,"h1 non univoco")
    issue(any(not x["valido"] for x in data["jsonld"]),"JSON-LD non valido")
    issue(data["images_alt_missing"]>0,"alt mancante su immagini visibili")
    if name=="network-professionale.html":
        issue(not noindex or result["in_sitemap"],"Network sospeso indicizzabile o presente in sitemap")
    else:
        issue(noindex or not result["in_sitemap"],"indicizzazione/sitemap non coerente")
        issue(data["canonical"]!=[expected],"canonical non coerente")
        issue(data["og_url"]!=[expected],"og:url non coerente")
    # Open Graph e lunghezze sono diagnosticati, non soglie SEO arbitrarie.
    result["title_chars"]=len(data["title"])
    result["description_chars"]=len(data["description"][0] or "") if data["description"] else 0
    result["og_image_locale_esistente"]=[]
    for src in data["og_image"]:
        if not src:continue
        u=urlsplit(src)
        if u.netloc.lower()==urlsplit(DOMAIN).netloc.lower():
            path=(ROOT/unquote(u.path).lstrip("/")).resolve()
            result["og_image_locale_esistente"].append({"url":src,"esiste":path.is_relative_to(ROOT) and path.is_file()})
    return result

def functional(page,ctx,origin,width):
    result={}
    def fresh(name):
        page.goto(origin+"/"+name,wait_until="load",timeout=20000)
        page.evaluate("document.fonts.ready")
    def check(label,fn):
        try:result[label]=fn()
        except Exception as exc:result[label]={"motivo":type(exc).__name__+": "+str(exc).splitlines()[0][:180]}
    def nav():
        fresh("index.html")
        mobile=width<1000
        out={}
        if mobile:
            b=page.locator(".nav-toggle")
            out["menu_tab"]=first_tab(page,".nav-toggle")
            if not out["menu_tab"]:return out
            page.keyboard.press("Enter")
            out["menu_aperto"]=b.get_attribute("aria-expanded")=="true" and page.locator("#main-nav").is_visible()
        sub=page.locator(".services-toggle")
        out["submenu_tab"]=first_tab(page,".services-toggle")
        if not out["submenu_tab"]:return out
        page.keyboard.press("Space")
        out["submenu_aperto"]=sub.get_attribute("aria-expanded")=="true" and page.locator("#services-submenu").is_visible()
        if out["submenu_aperto"]:
            a=page.locator('#services-submenu a[href="servizi.html#servizi-imprese"]')
            out["link_raggiunto_tab"]=first_tab(page,'#services-submenu a[href="servizi.html#servizi-imprese"]',25)
            if out["link_raggiunto_tab"]:
                page.keyboard.press("Enter")
                try:page.wait_for_url("**/servizi.html#servizi-imprese",timeout=4000)
                except Exception:pass
                out["destinazione_interna"]=page.url==origin+"/servizi.html#servizi-imprese"
        fresh("index.html")
        if mobile and first_tab(page,".nav-toggle"):page.keyboard.press("Enter")
        if first_tab(page,".services-toggle"):
            page.keyboard.press("Enter");page.keyboard.press("Escape")
            out["submenu_chiuso_escape"]=sub.get_attribute("aria-expanded")=="false"
            out["focus_restituito"]=sub.evaluate("(e)=>e===document.activeElement") or (mobile and page.locator(".nav-toggle").evaluate("(e)=>e===document.activeElement"))
        return out
    def faq():
        fresh("come-lavoriamo.html")
        out={"faq_totali":page.locator(".faq-grid details").count(),"faq":[]}
        out["inventario_completo"]=out["faq_totali"]==4
        for i in range(out["faq_totali"]):
            d=page.locator(".faq-grid details").nth(i)
            selector=f".faq-grid details:nth-of-type({i+1}) > summary"
            s=d.locator("summary")
            r={"tab":first_tab(page,selector)}
            if r["tab"]:
                page.keyboard.press("Enter")
                r["aperto"]=d.evaluate("(e)=>e.open")
                r["risposta_visibile"]=d.locator("p").is_visible()
                r["risposta_albero"]=d.locator("p").text_content().strip()[:40] in " ".join(d.aria_snapshot(timeout=3000).split())
                page.keyboard.press("Space")
                r["chiuso"]=not d.evaluate("(e)=>e.open")
                r["focus_restituito"]=s.evaluate("(e)=>e===document.activeElement")
            out["faq"].append(r)
        return out
    def labels():
        fresh("servizi.html")
        rows=[]
        for s in page.locator(".sr-only").all():
            a=s.locator("xpath=ancestor::a[1]")
            topic=" ".join((s.text_content() or "").split()).lstrip(":").strip()
            visible=a.evaluate("e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').trim()")
            role=page.get_by_role("link",name=re.compile(r"^"+re.escape(visible)+r"\s*:\s*"+re.escape(topic)+r"$"))
            rows.append({"etichetta":visible+": "+topic,"nome_univoco":role.count()==1,"corrisponde":a.and_(role).count()==1})
        return {"attesi":13,"inventario_completo":len(rows)==13,"elementi":rows}
    def contact():
        fresh("parliamone.html?servizio=Fractional%20Management")
        out={"preselezione":page.locator("#service").input_value()=="Fractional Management",
             "invio_non_esercitato":True,"clipboard_simulata":True}
        page.evaluate("""()=>{window.__prepubDraft=[];
          Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>{
            window.__prepubDraft.push(text);if(window.__rejectCopy)throw Error('test fallback');}}});
        }""")
        out["copia_tab"]=first_tab(page,"#copy-contact")
        if not out["copia_tab"]:return out
        page.keyboard.press("Enter")
        out["errore_consenso"]=page.locator("#contact-error").is_visible()
        out["focus_consenso"]=page.locator("#privacy-check").evaluate("(e)=>e===document.activeElement")
        if not out["focus_consenso"]:return out
        page.keyboard.press("Space")
        out["consenso_space"]=page.locator("#privacy-check").is_checked()
        if not out["consenso_space"]:return out
        page.locator("#message").fill("TEST LOCALE PRE-PUBBLICAZIONE")
        out["copia_dopo_consenso_tab"]=first_tab(page,"#copy-contact")
        if out["copia_dopo_consenso_tab"]:
            page.keyboard.press("Enter")
            page.wait_for_timeout(100)
            drafts=page.evaluate("window.__prepubDraft")
            out["bozza_copia"]=bool(drafts and "TEST LOCALE PRE-PUBBLICAZIONE" in drafts[-1] and "Fractional Management" in drafts[-1])
            page.evaluate("window.__rejectCopy=true")
            page.keyboard.press("Space")
            fallback=page.locator("#contact-copy-fallback")
            try:fallback.wait_for(state="visible",timeout=2500)
            except Exception:pass
            out["fallback_visibile"]=fallback.count()==1 and fallback.is_visible()
            if out["fallback_visibile"]:
                out["fallback_focus"]=fallback.evaluate("(e)=>e===document.activeElement")
                out["fallback_testo"]=bool(drafts and fallback.input_value()==drafts[-1])
        return out
    def network():
        fresh("network-professionale.html")
        return {"sospensione_visibile":page.locator(".network-maintenance").is_visible(),
                "nessuna_scheda":page.locator(".network-person").count()==0,
                "noindex":any("noindex" in (x or "").lower() for x in page.locator('meta[name=robots]').evaluate_all("e=>e.map(n=>n.content)"))}
    def legacy():
        fresh("promozioni.html")
        try:page.wait_for_url("**/come-lavoriamo.html",timeout=4000)
        except Exception:pass
        return {"redirect":page.url==origin+"/come-lavoriamo.html"}
    for k,f in (("menu",nav),("faq",faq),("sr_only",labels),("contatto",contact),("network",network),("legacy",legacy)):check(k,f)
    return result

def collect_false(value,path=""):
    # Record dei falsi e delle prove incomplete, escluse le metriche numeriche.
    rows=[]
    if isinstance(value,dict):
        for k,v in value.items():
            name=f"{path}.{k}" if path else k
            if k=="motivo":rows.append({"prova":path,"motivo":v})
            elif isinstance(v,bool) and not v:rows.append({"prova":name,"esito":False})
            elif isinstance(v,(dict,list)):rows.extend(collect_false(v,name))
    elif isinstance(value,list):
        for i,v in enumerate(value):rows.extend(collect_false(v,f"{path}[{i}]"))
    return rows

def summarize(report):
    """Il verde CI certifica l'esecuzione, non la conformita o l'autorizzazione alla pubblicazione."""
    rows=report["pages"]
    engines={}
    for engine in ENGINES:
        cases=[r for r in rows if r["engine"]==engine]
        completed=[r for r in cases if r.get("status")==200 and "motivo" not in r]
        ax=[r for r in completed if "axe" in r]
        engines[engine]={"attesi":len(PAGES)*len(WIDTHS),"eseguiti":len(completed),
            "axe_eseguiti":len(ax),"axe_violazioni":sum(len(r["axe"]["violations"]) for r in ax),
            "overflow":sum(r.get("layout",{}).get("horizontal_overflow",0)>1 for r in completed),
            "skip_primo_focus_visibile":sum(r.get("skip",{}).get("indicativo",False) for r in completed),
            "skip_salto_attivo":sum(r.get("skip",{}).get("hash_attivo",False) for r in completed),
            "seo_con_issues":sum(bool(r.get("seo_evidenza",{}).get("issues")) for r in completed)}
    perf=[]
    for engine in ENGINES:
        for width in (390,1440):
            for name in KEY_PAGES:
                a=[r["performance"] for r in report["performance_samples"] if r["engine"]==engine and r["width"]==width and r["page"]==name and "performance" in r]
                loads=[x["navigation"]["load_ms"] for x in a if x.get("navigation") and x["navigation"]["load_ms"]>0]
                perf.append({"engine":engine,"width":width,"page":name,"campioni":len(a),"median_load_ms":statistics.median(loads) if loads else None,
                    "max_load_ms":max(loads) if loads else None,
                    "median_resource_transfer_bytes":statistics.median(x["resource_transfer_bytes"] for x in a) if a else None})
    return {"engines":engines,"scenari_attesi":len(PAGES)*len(WIDTHS)*len(ENGINES),
       "scenari_completati":sum(x["eseguiti"] for x in engines.values()),"prove_funzionali":len(report["functional"]),
       "anomalie_funzioni":[{"engine":x["engine"],"width":x["width"],"segnalazioni":collect_false(x["results"])}
          for x in report["functional"] if collect_false(x["results"])],
       "prestazioni_campioni":len(report["performance_samples"]),"prestazioni_riepilogo":perf,
       "nota_prestazioni":"Timing da server loopback, senza throttling e senza traffico reale; paint/LCP/CLS solo se supportati e osservati. Non Core Web Vitals sul campo.",
       "blocchi_tecnici":len(report["hard_errors"]),"candidati_da_riesaminare":len(report["review"]),
       "pubblicazione_autorizzata":False,"conformita_wcag_dichiarata":False}

def checklist(report):
    s=report["summary"];a=report.get("audit_chromium",{})
    lines=["# Sinergie Srl — checklist pre-pubblicazione Fase 4.0",
      "", "Generata dal collaudo locale. Nessun merge, pubblicazione o dichiarazione di conformita.",
      "", "## Risultati tecnici","", "| Browser | Pagine-viewport | axe (esecuzioni / violazioni) | Overflow | Skip visibile |",
      "|---|---:|---:|---:|---:|"]
    for engine,e in s["engines"].items():
        lines.append(f"| {engine} | {e['eseguiti']}/{e['attesi']} | {e['axe_eseguiti']} / {e['axe_violazioni']} | {e['overflow']} | {e['skip_primo_focus_visibile']} |")
    lines+=["",f"- Interazioni browser: {s['prove_funzionali']} gruppi; gruppi con esiti da rivedere: {len(s['anomalie_funzioni'])}.",
      f"- Blocchi tecnici: {s['blocchi_tecnici']}; candidati da riesaminare: {s['candidati_da_riesaminare']}.",
      f"- Campioni prestazioni locali: {s['prestazioni_campioni']}.",
      f"- Registro WCAG corrente: {a.get('occorrenze_registro_manual','non disponibile')} occorrenze da verificare manualmente.",
      "", "## Condizioni prima di qualsiasi rilascio",
      "- [ ] Esaminare tutte le anomalie multibrowser e confermare la correzione o motivare l'eccezione.",
      "- [ ] Riesaminare il registro WCAG e documentare le verifiche manuali senza marcarle automaticamente conformi.",
      "- [ ] Provare con lettori di schermo reali (es. NVDA/Firefox, VoiceOver/Safari su dispositivo Apple).",
      "- [ ] Verificare zoom nativo al 200% e al 400%, testo, focus e contenuti sui dispositivi reali.",
      "- [ ] Verificare prestazioni su rete/dispositivo rappresentativi e, dopo eventuale rilascio, dati sul campo.",
      "- [ ] Esaminare canonical, sitemap, robots, anteprime social, link esterni senza dichiarare indicizzazione effettiva.",
      "- [ ] Revisionare contenuti, recapiti, privacy e dati societari con il titolare; conservare sospensione Network.",
      "- [ ] Verificare end-to-end il contatto con un test autorizzato; nessun invio e-mail in questo collaudo.",
      "- [ ] Verificare branch di produzione, configurazione hosting, dominio HTTPS e piano di rollback.",
      "- [ ] Acquisire approvazione esplicita al merge e alla pubblicazione; nessuna azione automatica.",
      "", "La matrice WCAG nel report precedente e questa checklist costituiscono evidenze parziali, non un'attestazione di conformita."]
    (OUT/"checklist-prepubblicazione.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

def main():
    report={"fase":"4.2","riferimento_collaudo21":{"run":49799759462,"commit":"4e38cd2beb72f5ab2be6944dbcd92d9a6d854b51",
      "sha256_zip":"dff75804b9b6ac467e3067f8e985e3a4fdd8fcdf1968133255f6d2357223ae2c","sr":104,"faq":32,"scenari_layout":138,"violazioni_axe":0},
      "pages":[],"functional":[],"performance_samples":[],"engine_versions":{},"hard_errors":[],"review":[],"external_requests":[],
      "seo_static":{"sitemap_count":len(SITEMAP),"sitemap_unique":len(SITEMAP)==len(set(SITEMAP)),
        "robots_sitemap":f"Sitemap: {DOMAIN}/sitemap.xml" in (ROOT/"robots.txt").read_text()}}
    hard=report["hard_errors"]
    audit_file=OUT/"audit-avanzato.json"
    try:
        audit=json.loads(audit_file.read_text())
        report["audit_chromium"]=audit["matrice_evidenze_wcag22"]
        report["baseline_chromium"]={"errors":audit["errors"],"violazioni":audit["accessibility_violations"],"scenari":audit["riepilogo_fase37"]["scenari_registrati"]}
    except Exception as exc:hard.append("Audit Chromium corrente non disponibile: "+type(exc).__name__)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(ROOT)))
    Thread(target=server.serve_forever,daemon=True).start()
    origin=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw:
            for engine in ENGINES:
                try:
                    browser=getattr(pw,engine).launch()
                    report["engine_versions"][engine]=browser.version
                except Exception as exc:
                    hard.append(engine+": avvio non riuscito: "+str(exc).splitlines()[0][:200]);continue
                try:
                    for width in WIDTHS:
                        ctx=browser.new_context(viewport={"width":width,"height":844},reduced_motion="reduce")
                        ctx.add_init_script(INIT_METRICS)
                        active={"page":"", "stage":""}
                        def route(r):
                            if r.request.url.startswith(origin+"/"):r.continue_()
                            else:
                                report["external_requests"].append({"engine":engine,"width":width,**active,"url":r.request.url})
                                r.abort()
                        ctx.route("**/*",route)
                        page=ctx.new_page()
                        page.on("pageerror",lambda e:hard.append({"engine":engine,"width":width,**active,"js":str(e)[:250]}))
                        def response(res):
                            if res.url.startswith(origin+"/") and res.status>=400 and res.request.resource_type in ("document","script","stylesheet","image","font"):
                                hard.append({"engine":engine,"width":width,**active,"risorsa":res.url,"http":res.status})
                        page.on("response",response)
                        def load(name,stage):
                            active.update(page=name,stage=stage)
                            res=page.goto(origin+"/"+name,wait_until="load",timeout=20000)
                            page.evaluate("document.fonts.ready")
                            page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                            if not res or res.status!=200:raise RuntimeError("HTTP non 200")
                            return res
                        for name in PAGES:
                            row={"engine":engine,"width":width,"page":name}
                            report["pages"].append(row)
                            try:
                                res=load(name,"layout")
                                row["status"]=res.status
                                row["layout"]=page.evaluate(LAYOUT_JS)
                                row["seo"]=page.evaluate(SEO_JS)
                                row["target_size_fase41"]=page.evaluate(TARGETS_JS)
                                if name=="parliamone.html":row["placeholder_fase41"]=page.evaluate(PLACEHOLDER_JS)
                                row["seo_evidenza"]=seo_assess(name,row["seo"])
                                row["performance"]=page.evaluate(METRICS_JS)
                                if name in KEY_PAGES and width in (390,1440):
                                    report["performance_samples"].append({"engine":engine,"width":width,"page":name,"attempt":1,"performance":row["performance"]})
                                    file=f"fase40-{engine}-{width}-{Path(name).stem}.png"
                                    page.screenshot(path=str(OUT/file),animations="disabled",scale="css",caret="hide")
                                    row["evidenza_png"]=file
                                if width in (390,1440):
                                    page.add_script_tag(path=str(ROOT/"node_modules/axe-core/axe.min.js"))
                                    row["axe"]=page.evaluate(AXE_JS)
                                    if row["axe"]["violations"]:
                                        hard.append({"engine":engine,"width":width,"pagina":name,"violazioni_axe":row["axe"]["violations"]})
                                page.keyboard.press("Tab")
                                f=page.evaluate(FOCUS_JS)
                                loc=page.locator(".skip")
                                first=loc.count()==1 and loc.evaluate("(e)=>e===document.activeElement")
                                row["skip"]={"primo_tab":first,"focus":f,"indicativo":bool(first and f and f["focus_visible"] and f["uncovered"]>0)}
                                if first:
                                    href=loc.get_attribute("href");page.keyboard.press("Enter")
                                    row["skip"]["hash_attivo"]=page.evaluate("location.hash")==href
                                for label,failed in (("overflow",row["layout"]["horizontal_overflow"]>1),
                                    ("skip",not row["skip"]["indicativo"] or not row["skip"].get("hash_attivo")),
                                    ("SEO",bool(row["seo_evidenza"]["issues"])),("immagini",bool(row["seo"]["visible_broken_images"]))):
                                    if failed:report["review"].append({"engine":engine,"width":width,"pagina":name,"tipo":label})
                            except Exception as exc:
                                row["motivo"]=type(exc).__name__+": "+str(exc).splitlines()[0][:200]
                                hard.append({"engine":engine,"width":width,"pagina":name,"incompleto":row["motivo"]})
                        if width in (390,1440):
                            for name in KEY_PAGES:
                                for attempt in (2,3):
                                    sample={"engine":engine,"width":width,"page":name,"attempt":attempt}
                                    try:
                                        load(name,"prestazioni")
                                        sample["performance"]=page.evaluate(METRICS_JS)
                                    except Exception as exc:
                                        sample["motivo"]=type(exc).__name__+": "+str(exc).splitlines()[0][:160]
                                        report["review"].append({"engine":engine,"width":width,"pagina":name,"tipo":"prestazione incompleta"})
                                    report["performance_samples"].append(sample)
                            active.update(page="funzionalita",stage="interazioni")
                            result=functional(page,ctx,origin,width)
                            report["functional"].append({"engine":engine,"width":width,"results":result})
                        ctx.close()
                except Exception as exc:
                    hard.append(engine+": sessione incompleta: "+str(exc).splitlines()[0][:200])
                finally:browser.close()
    except Exception as exc:hard.append("Errore infrastruttura: "+str(exc).splitlines()[0][:200])
    finally:server.shutdown();server.server_close()
    if report["external_requests"]:hard.append("Richieste esterne tentate e bloccate")
    if len(report["pages"])!=len(PAGES)*len(WIDTHS)*len(ENGINES):hard.append("Inventario browser incompleto")
    if sum("axe" in r for r in report["pages"])!=len(PAGES)*2*len(ENGINES):hard.append("Inventario axe multibrowser incompleto")
    if len(report["functional"])!=2*len(ENGINES):hard.append("Inventario gruppi funzionali incompleto")
    report["summary"]=summarize(report)
    (OUT/"prepubblicazione.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    checklist(report)
    print("FASE 4.0",json.dumps({k:v for k,v in report["summary"].items() if k!="prestazioni_riepilogo"},ensure_ascii=False))
    for e in hard:print("BLOCCO TECNICO:",e)
    # Mantiene i gate storici; fallisce per impossibilita di esecuzione, errori HTTP/JS,
    # tentativi esterni e violazioni axe. I candidati qualitativi restano espliciti in checklist.
    return bool(hard)

if __name__=="__main__":
    raise SystemExit(main())
