#!/usr/bin/env python3
"""Collaudo HTTP in sola lettura del sito pubblico; nessun invio di moduli."""
import ast, concurrent.futures, hashlib, json, os, ssl, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
ORIGIN="https://www.sinergie2srl.it"
EXPECTED="e067dd5bafbd02820a353bc92b9f7415bde7dc7b"
HEADERS={"User-Agent":"Sinergie-Premium-Elite-Verification/1.0","Cache-Control":"no-cache","Accept-Encoding":"identity"}
def fetch(url,api=False):
    headers=dict(HEADERS)
    if api: headers.update({"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=15,context=ssl.create_default_context()) as r:
            return {"status":r.status,"url":r.geturl(),"headers":dict(r.headers.items()),"body":r.read()}
    except urllib.error.HTTPError as e: return {"status":e.code,"url":e.geturl(),"headers":dict(e.headers.items()),"body":b""}
    except Exception as e: return {"status":None,"error":str(e),"body":b""}
def check(item):
    path,expected_status=item
    r=fetch(ORIGIN+"/"+path)
    result={"path":path,"expected_status":expected_status,"status":r["status"],"final_url":r.get("url"),"error":r.get("error")}
    if expected_status==200 and r["status"]==200:
        local=ROOT/(path or "index.html")
        result["same_content"]=hashlib.sha256(r["body"]).digest()==hashlib.sha256(local.read_bytes()).digest()
        result["bytes"]=len(r["body"])
    if expected_status==404: result["ok"]=r["status"] in (404,410)
    else: result["ok"]=r["status"]==200 and result.get("same_content",False) and urlsplit(r.get("url","")).hostname=="www.sinergie2srl.it"
    return result
def main():
    tree=ast.parse((ROOT/"scripts/audit-avanzato.py").read_text())
    old=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="OLD" for t in n.targets))
    urls=[urlsplit(x.text).path.lstrip("/") for x in ET.parse(ROOT/"sitemap.xml").findall("{*}url/{*}loc")]
    active=list(dict.fromkeys(urls+["network-professionale.html","robots.txt","sitemap.xml","sinergie-base.css","assets/fonts/dm-sans-latin.woff2","assets/fonts/manrope-latin.woff2","hero-premium-sinergie.webp"]))
    # Stato Pages: solo API in lettura; nessun dato di autenticazione nei risultati.
    api="https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]
    pages=fetch(api+"/pages",True); build=fetch(api+"/pages/builds/latest",True)
    def fields(r,keys):
        try: d=json.loads(r["body"])
        except Exception: d={}
        return {"http_status":r["status"],**{k:d.get(k) for k in keys}}
    page_state=fields(pages,["status","html_url","cname","https_enforced","build_type","source"])
    build_state=fields(build,["status","commit","created_at","updated_at","duration"])
    home=fetch(ORIGIN+"/")
    h={k.lower():v for k,v in home.get("headers",{}).items()}
    security={k:h.get(k) for k in ["strict-transport-security","content-security-policy","x-content-type-options","x-frame-options","referrer-policy","permissions-policy","cache-control","content-type","server"]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        checks=list(pool.map(check,[(p,200) for p in active]+[(p,404) for p in old]))
    report={"expected_commit":EXPECTED,"pages":page_state,"build":build_state,"home_https":home["status"],"security_headers":security,"checks":checks}
    Path("collaudo-pubblico.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PAGES",json.dumps(page_state,ensure_ascii=False))
    print("BUILD",json.dumps(build_state,ensure_ascii=False))
    print("HEADERS",json.dumps(security,ensure_ascii=False))
    for r in checks: print("HTTP",json.dumps(r,ensure_ascii=False))
    print("RIEPILOGO",sum(r["ok"] for r in checks if r["expected_status"]==200),"/",len(active),"risorse attive;",sum(r["ok"] for r in checks if r["expected_status"]==404),"/",len(old),"URL storici")
    return int(not all(r["ok"] for r in checks))
if __name__=="__main__": raise SystemExit(main())
