"""Measure the visual system on a few screens: type scale, weights, colours, radii, contrast.
Usage: python style_audit.py <port>"""
import json
import sys
from collections import Counter

from playwright.sync_api import sync_playwright

BASE = f"http://127.0.0.1:{sys.argv[1]}"
JS = """() => {
  const lum = (r, g, b) => { const f = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const parse = s => (s.match(/[\\d.]+/g) || []).map(Number);
  const bgOf = el => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c.length >= 3 && (c[3] === undefined || c[3] > 0.5)) return c; } return [21, 23, 27]; };
  const paper = {}, sizes = {}, weights = {}, radii = {}, families = {}, low = [];
  let texts = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (!el.childNodes.length || ![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(el);
    // The paper CV page keeps its own sizes (they match the PDF): count them apart.
    if (el.closest('.paper, .paper-heading, .paper-headline')) { paper[cs.fontSize] = (paper[cs.fontSize] || 0) + 1; continue; }
    texts++;
    sizes[cs.fontSize] = (sizes[cs.fontSize] || 0) + 1; weights[cs.fontWeight] = (weights[cs.fontWeight] || 0) + 1;
    families[cs.fontFamily.split(',')[0]] = (families[cs.fontFamily.split(',')[0]] || 0) + 1;
    const fg = parse(cs.color), bg = bgOf(el);
    const L1 = lum(fg[0], fg[1], fg[2]), L2 = lum(bg[0], bg[1], bg[2]);
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    if (ratio < 4.5) low.push({text: el.textContent.trim().slice(0, 30), ratio: Math.round(ratio * 100) / 100, size: cs.fontSize});
  }
  for (const el of document.querySelectorAll('body *')) { const b = getComputedStyle(el).borderRadius; if (b !== '0px') radii[b] = (radii[b] || 0) + 1; }
  return {texts, paper, sizes, weights, families, radii, lowContrast: low.slice(0, 8), lowCount: low.length};
}"""

out = {}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    for name, path in (("home", "/"), ("job", "/jobs/1"), ("stats", "/stats"), ("settings", "/settings")):
        page.goto(BASE + path)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)
        out[name] = page.evaluate(JS)
    browser.close()
for name, data in out.items():
    print(f"\n== {name}: {data['texts']} text elements")
    print(" font sizes:", dict(sorted(data["sizes"].items(), key=lambda kv: float(kv[0][:-2]))))
    if data["paper"]:
        print(" paper page sizes (exempt):", data["paper"])
    print(" weights:", data["weights"], "| families:", data["families"])
    print(" radii:", data["radii"])
    print(" under 4.5:1:", data["lowCount"], data["lowContrast"][:4])
