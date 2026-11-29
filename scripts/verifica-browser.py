#!/usr/bin/env python3
"""Collaudo Chromium su server locale, senza pubblicazione o invio di email."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".anteprime-collaudo"
OUT.mkdir(exist_ok=True)
pages = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob("*.html") if p.name != "promozioni.html")
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    errors = []
    layouts = 0
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width":1440, "height":900}, reduced_motion="reduce")
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
            # Isola il sito: non contatta fornitori esterni né servizi reali.
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
            page = ctx.new_page()
            page.on("pageerror", lambda exc: errors.append(f"JavaScript {page.url}: {exc}"))
            def response(res):
                if res.url.startswith(origin + "/") and res.status >= 400 and res.request.resource_type in {"document","script","stylesheet","image","font"}:
                    errors.append(f"Risorsa HTTP {res.status}: {res.url}")
            page.on("response", response)
            for width in (1440, 768, 390, 320):
                page.set_viewport_size({"width":width,"height":900})
                for name in pages:
                    try:
                        res = page.goto(origin + "/" + name, wait_until="load", timeout=15000)
                        if not res or res.status != 200:
                            raise AssertionError("pagina non disponibile")
                        metrics = page.evaluate("() => ({width:document.documentElement.scrollWidth, viewport:innerWidth, h1:document.querySelectorAll('h1').length})")
                        if metrics["width"] > metrics["viewport"] + 1:
                            errors.append(f"{name} a {width}px: overflow orizzontale ({metrics['width']}px)")
                        if metrics["h1"] != 1:
                            errors.append(f"{name}: numero titoli H1 non valido")
                        # Regressioni visive riscontrate durante l'ispezione delle anteprime.
                        if width <= 760 and name == "parliamone.html":
                            g = page.locator(".page-hero-in").bounding_box()
                            assert g is not None and g["x"] >= 13 and width - g["x"] - g["width"] >= 13, "Margini del titolo contatti insufficienti"
                            assert page.locator(".page-hero h1").evaluate("(el) => getComputedStyle(el).hyphens") == "none", "Sillabazione indesiderata del titolo"
                            print(f"PASS: margini e titolo Parliamone {width}px")
                        if width <= 700 and name == "network-professionale.html":
                            outer = page.locator(".network-maintenance").bounding_box()
                            inner = page.locator(".network-maintenance-inner").bounding_box()
                            assert outer and inner and 0 <= outer["y"] + outer["height"] - inner["y"] - inner["height"] <= 48, "Spazio vuoto eccessivo sotto il Network"
                            print(f"PASS: spazio Network {width}px")
                        if width in (1440,390) and name in ("index.html","servizi.html","parliamone.html","network-professionale.html"):
                            page.screenshot(path=str(OUT / f"{name[:-5]}-{width}.png"), full_page=True, animations="disabled")
                        layouts += 1
                    except Exception as exc:
                        errors.append(f"{name} a {width}px: {exc}")
            def check(label, test):
                try:
                    test()
                    print("PASS:", label)
                except Exception as exc:
                    errors.append(f"{label}: {exc}")
            def mobile_nav():
                page.set_viewport_size({"width":390,"height":844})
                page.goto(origin+"/index.html")
                btn = page.locator(".nav-toggle")
                expect(btn).to_be_visible()
                btn.click()
                expect(btn).to_have_attribute("aria-expanded","true")
                page.keyboard.press("Escape")
                expect(btn).to_have_attribute("aria-expanded","false")
            def services_nav():
                page.set_viewport_size({"width":1440,"height":900})
                page.goto(origin+"/index.html")
                btn = page.locator(".services-toggle")
                btn.click()
                expect(btn).to_have_attribute("aria-expanded","true")
                page.keyboard.press("Escape")
                expect(btn).to_have_attribute("aria-expanded","false")
            def contact():
                page.goto(origin+"/parliamone.html?servizio=Fractional%20Management")
                expect(page.locator("#service")).to_have_value("Fractional Management")
                page.locator("#copy-contact").click()
                expect(page.locator("#contact-error")).to_be_visible()
                page.locator("#privacy-check").check()
                expect(page.locator("#contact-error")).to_be_hidden()
                page.locator("#message").fill("Test automatico locale — nessun invio.")
                page.locator("#copy-contact").click()
                expect(page.locator("#contact-copy-status")).to_contain_text("copi",ignore_case=True)
                fallback = page.locator("#contact-copy-fallback")
                if fallback.count():
                    assert "Test automatico locale" in fallback.input_value()
                else:
                    copied = page.evaluate("navigator.clipboard.readText()")
                    assert "Test automatico locale" in copied and "Fractional Management" in copied
            def network():
                page.goto(origin+"/network-professionale.html")
                expect(page.locator(".network-maintenance")).to_be_visible()
                expect(page.locator(".network-person")).to_have_count(0)
                for folder in ROOT.glob("profilo-*"):
                    if folder.is_dir():
                        res = ctx.request.get(origin+"/"+folder.name+"/index.html")
                        assert res.status == 404, "Scheda professionale ancora raggiungibile"
            def legacy():
                page.goto(origin+"/promozioni.html")
                page.wait_for_url("**/come-lavoriamo.html")
            def bad_hash():
                page.goto(origin+"/index.html#%")
                expect(page.locator("h1")).to_be_visible()
            def keyboard_navigation():
                page.set_viewport_size({"width":390,"height":844})
                page.goto(origin+"/index.html")
                page.keyboard.press("Tab")
                expect(page.locator(".skip")).to_be_focused()
                page.keyboard.press("Enter")
                assert page.evaluate("location.hash") == "#contenuto", "Salto al contenuto non attivo"
                page.goto(origin+"/index.html")
                btn=page.locator(".nav-toggle")
                btn.focus()
                page.keyboard.press("Enter")
                expect(btn).to_have_attribute("aria-expanded","true")
                page.keyboard.press("Escape")
                expect(btn).to_have_attribute("aria-expanded","false")
                expect(btn).to_be_focused()
            def keyboard_services():
                page.set_viewport_size({"width":1440,"height":900})
                page.goto(origin+"/index.html")
                btn=page.locator(".services-toggle")
                btn.focus()
                page.keyboard.press("Enter")
                expect(btn).to_have_attribute("aria-expanded","true")
                page.keyboard.press("Escape")
                expect(btn).to_have_attribute("aria-expanded","false")
                expect(btn).to_be_focused()
            def keyboard_privacy():
                page.goto(origin+"/parliamone.html")
                consent=page.locator("#privacy-check")
                consent.focus()
                page.keyboard.press("Space")
                expect(consent).to_be_checked()
                page.keyboard.press("Space")
                expect(consent).not_to_be_checked()
            for label, fn in [("Menu mobile",mobile_nav),("Menu servizi",services_nav),("Contatto: privacy e copia",contact),("Network sospeso",network),("Indirizzo storico",legacy),("Hash non valido",bad_hash),("Tastiera: salto al contenuto e menu",keyboard_navigation),("Tastiera: menu servizi",keyboard_services),("Tastiera: informativa privacy",keyboard_privacy)]:
                check(label,fn)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"Layout verificati: {layouts}/{len(pages)*4}")
    for err in errors:
        print("ERRORE:",err)
    print("Esito browser:", "FAIL" if errors else "PASS")
    return bool(errors)

if __name__ == "__main__":
    sys.exit(main())
