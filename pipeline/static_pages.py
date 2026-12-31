"""PÁGINAS DE RESULTADOS PARA GOOGLE: una página HTML por competición con resultados.

calledoss.com/resultados/<competición>-<fecha>  (archivo public/resultados/<...>.html)
calledoss.com/en/results/<competición>-<fecha>  (la misma en inglés, public/en/results/<...>.html)

Cada página lleva su título, su descripción, la fecha, el lugar, la fuente oficial, los podios
femeninos y masculinos y los españoles, todo escrito en el propio HTML (Google lo lee sin
esperar a que cargue nada). También se rehace sitemap.xml con todas las páginas.

Se ejecuta una vez al día (GitHub Actions) y el resultado se guarda en la rama main, que es la
que publica Cloudflare.   Uso:  python -m pipeline.run paginas
"""
import html
import json
import os
import re

from .common import load_json, slugify

BASE = "https://calledoss.com"
ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "public", "resultados")
OUT_EN = os.path.join(ROOT, "public", "en", "results")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
SECTIONS = [("", "1.0", "hourly"), ("calendario", "0.9", "daily"), ("resultados", "0.9", "hourly"),
            ("directo", "0.7", "hourly"), ("proximas", "0.8", "daily"), ("ranking", "0.8", "daily"),
            ("contacto", "0.3", "monthly"), ("cookies", "0.2", "yearly"), ("porras", "0.6", "daily"), ("porra", "0.6", "daily"), ("porra-europeo", "0.6", "daily"), ("privacidad", "0.2", "yearly"),
            ("en/", "0.9", "hourly"), ("en/calendar", "0.8", "daily"), ("en/results", "0.8", "hourly"),
            ("en/live", "0.6", "hourly"), ("en/upcoming", "0.7", "daily"), ("en/rankings", "0.7", "daily"),
            ("en/contact", "0.3", "monthly"), ("en/cookies", "0.2", "yearly")]
NAV = {
    "es": [("/", "Inicio"), ("/calendario", "Calendario"), ("/resultados", "Resultados"), ("/directo", "En directo"),
           ("/proximas", "Próximas"), ("/ranking", "Ranking"), ("/contacto", "Contacto")],
    "en": [("/en/", "Home"), ("/en/calendar", "Calendar"), ("/en/results", "Results"), ("/en/live", "Live"),
           ("/en/upcoming", "Upcoming"), ("/en/rankings", "Rankings"), ("/en/contact", "Contact")],
}
# Textos fijos de la página en cada idioma
TXT = {
    "es": {"results": "Resultados", "title": "%s%s: resultados · Calledoss", "source": "Fuente", "women": "Femenino",
           "men": "Masculino", "events": "Pruebas", "spaniards": "Españoles", "all": "← Todos los resultados de la temporada",
           "home": "Ir a la página principal de Calledoss", "sections": "Secciones", "sport": "Atletismo",
           "switch": ("EN", "en", "English version")},
    "en": {"results": "Results", "title": "%s%s: results · Calledoss", "source": "Source", "women": "Women",
           "men": "Men", "events": "Events", "spaniards": "Spaniards", "all": "← All results this season",
           "home": "Go to the Calledoss home page", "sections": "Sections", "sport": "Athletics",
           "switch": ("ES", "es", "Versión en español")},
}


def e(s):
    return html.escape(str(s or ""), quote=True)


# ------------------------------------------------------------------ inglés (mismo diccionario que la web: en.js)
_EN = None


def _en():
    """Diccionario y reglas de en.js, con las expresiones pasadas a Python."""
    global _EN
    if _EN is None:
        with open(os.path.join(ROOT, "en.js"), encoding="utf-8") as f:
            src = f.read()
        d = json.loads(src[src.index("{"):src.rindex("}") + 1])

        def rx(p, flags=re.I):
            return re.compile(p.replace("«", r"(?<![^\W\d_])").replace("»", r"(?![^\W\d_])"), flags)

        def rep(r):
            return re.sub(r"\$(\d)", r"\\g<\1>", r)
        d["_rules"] = [(rx(r[0]), rep(r[1]), len(r) > 2 and bool(r[2])) for r in d["rules"]]
        d["_reasons"] = [(re.compile(p), rep(r)) for p, r in d["reasons"]]
        d["_title"] = rx(d["title_re"])
        _EN = d
    return _EN


def td(s, lang="en"):
    """Traduce un texto de los datos (prueba, ronda, aviso) igual que td() de script.js."""
    if lang != "en" or not s:
        return s
    d = _en()
    s = str(s)
    if s in d["text"]:
        return d["text"][s]
    titulo = bool(d["_title"].search(s))
    for regex, r, solo_generico in d["_rules"]:
        if not (solo_generico and titulo):
            s = regex.sub(r, s)
    return s


def fecha(iso, lang="es"):
    y, m, d = iso.split("-")
    if lang == "en":
        return "%d %s %s" % (int(d), MONTHS[int(m) - 1], y)
    return "%d de %s de %s" % (int(d), MESES[int(m) - 1], y)


def page_slug(item):
    return "%s-%s" % (slugify(item["name"], 60), item["date"])


def page_url(item, lang="es"):
    return "%s/%s/%s" % (BASE, "en/results" if lang == "en" else "resultados", page_slug(item))


def _medal(r):
    return " m%s" % r["pos"] if str(r.get("pos")) in ("1", "2", "3") else ""


def _rows(rows):
    out = []
    for r in rows:
        esp = " 🇪🇸" if r.get("nat") == "ESP" else ""
        extra = " · ".join(x for x in (r.get("club") if r.get("club") != "—" else "", r.get("note")) if x)
        club = '<small>%s</small>' % e(extra) if extra else ""
        out.append('<tr><td class="rk%s">%s</td><td><b>%s</b>%s%s</td><td class="mark">%s</td></tr>'
                   % (_medal(r), e(r.get("pos")), e(r.get("name")), esp, club, e(r.get("mark"))))
    return "".join(out)


def _events(events, lang="es"):
    T = TXT[lang]
    blocks = {"F": [], "M": [], "X": []}
    for ev in events:
        rounds = ev.get("rounds") if ev.get("rounds") is not None else [ev]
        body = ""
        for rnd in rounds:
            rows = rnd.get("rows") or []
            if not rows:
                continue
            body += '<h4>%s</h4><table class="rank"><tbody>%s</tbody></table>' % (e(td(rnd.get("round") or "Final", lang)), _rows(rows))
        if body:
            blocks[ev.get("sex") if ev.get("sex") in ("F", "M") else "X"].append(
                '<div class="event-block"><h3>%s</h3>%s</div>' % (e(td(ev.get("name"), lang)), body))
    out = ""
    for sex, label in (("M", T["men"]), ("F", T["women"]), ("X", T["events"])):  # primero masculino (Kerman)
        if blocks[sex]:
            out += '<h2>%s</h2><div class="roster-grid">%s</div>' % (label, "".join(blocks[sex]))
    return out


def _desc(item, lang):
    name, date = item["name"], item["date"]
    esp = item.get("espanoles") or []
    sexes = item.get("n_sexo") or {}
    place = ", " + item["place"] if item.get("place") else ""
    if lang == "en":
        which = " and ".join(x for x, k in (("women's", "F"), ("men's", "M")) if sexes.get(k))
        return "Results from %s (%s%s): %spodiums%s." % (
            name, fecha(date, "en"), place, which + " " if which else "", " and the %d Spaniards" % len(esp) if esp else "")
    which = " y ".join(x for x, k in (("femenino", "F"), ("masculino", "M")) if sexes.get(k))
    return "Resultados de %s (%s%s): podios%s%s." % (
        name, fecha(date), place, " " + which if which else "", " y los %d españoles" % len(esp) if esp else "")


def render(item, res, lang="es"):
    T = TXT[lang]
    name, date = item["name"], item["date"]
    year = date[:4]
    title = T["title"] % (name, "" if year in name else " " + year)
    esp = item.get("espanoles") or []
    desc = _desc(item, lang)
    url, url_es, url_en = page_url(item, lang), page_url(item, "es"), page_url(item, "en")
    corta = SHORT.get(item.get("cal_id") or item["id"])
    if corta:  # en castellano, la página de la competición es la de la dirección corta
        url_es = "%s/%s" % (BASE, corta)
        if lang == "es":
            url = url_es
    ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": name, "startDate": date,
          "sport": T["sport"], "url": url, "eventStatus": "https://schema.org/EventScheduled", "inLanguage": "en-GB" if lang == "en" else "es-ES",
          "location": {"@type": "Place", "name": item.get("place") or name}}
    source, note, esp_block = _res_parts(item, res, lang)
    return _render_res_page(item, res, lang, T, title, desc, url, url_es, url_en, ld, source, note, esp_block)


def _res_parts(item, res, lang):
    T = TXT[lang]
    esp = item.get("espanoles") or []
    source = ('%s: <a href="%s" target="_blank" rel="noopener">%s</a>' % (T["source"], e(item.get("url")), e(item.get("source")))
              if item.get("url") else "%s: %s" % (T["source"], e(item.get("source"))))
    note = '<p class="data-note">%s</p>' % e(td(res.get("incomplete"), lang)) if res.get("incomplete") else ""
    esp_block = ""
    if esp:
        # por prueba (categoría y género), primero masculino: cada carrera por separado
        from .quality import event_sex
        evs = list(dict.fromkeys(r.get("event", "") for r in esp))
        evs.sort(key=lambda n: {"M": 0, "F": 1}.get(event_sex({"name": n}), 2))
        esp_block = '<h2>🇪🇸 %s</h2><div class="roster-grid">%s</div>' % (T["spaniards"], "".join(
            '<div class="event-block"><h3>%s</h3><table class="rank"><tbody>%s</tbody></table></div>' % (e(td(ev, lang)), "".join(
                '<tr><td class="rk%s">%s</td><td><b>%s</b>%s</td><td class="mark">%s</td></tr>'
                % (_medal(r), e(r.get("pos")), e(r.get("name")),
                   '<small>%s</small>' % e(td(r.get("round", ""), lang)) if r.get("round") and r.get("round").lower() != "final" else "",
                   e(r.get("mark"))) for r in esp if r.get("event", "") == ev)) for ev in evs))
    return source, note, esp_block


def _render_res_page(item, res, lang, T, title, desc, url, url_es, url_en, ld, source, note, esp_block):
    name, date = item["name"], item["date"]
    home = NAV[lang][0][0]
    results = NAV[lang][2][0]
    nav = "".join('<a href="%s">%s</a>' % (h, t) for h, t in NAV[lang])
    sw_text, sw_lang, sw_label = T["switch"]
    nav += '<a class="lang-switch" href="%s" hreflang="%s" lang="%s" aria-label="%s">%s</a>' % (
        (url_en if lang == "es" else url_es)[len(BASE):], sw_lang, sw_lang, sw_label, sw_text)
    return """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="es" href="{url_es}">
<link rel="alternate" hreflang="en" href="{url_en}">
<link rel="alternate" hreflang="x-default" href="{url_es}">
<link rel="icon" type="image/png" sizes="32x32" href="/images/favicon-32.png">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Calledoss">
<meta property="og:locale" content="{locale}">
<meta property="og:locale:alternate" content="{locale_alt}">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{base}/images/compartir.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="/fonts/fonts.css">
<link rel="stylesheet" href="/styles.css?v={v}">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header>
  <div class="nav-wrap">
    <a class="logo" href="{home}" aria-label="{home_label}"><img src="/images/logo.png" alt="Calledoss"><small>CALLEDOSS</small></a>
    <nav class="tabs tabs-static" aria-label="{sections}">
      {nav}
    </nav>
  </div>
</header>
<main class="static-results">
  <section class="view active">
    <div class="hero">
      <div class="eyebrow"><a href="{results}">{results_label}</a> · {fecha}</div>
      <h1>{h1}</h1>
      <p>{place}{source}</p>
    </div>
    {note}
    {esp_block}
    {events}
    <p class="data-note"><a href="{results}">{all}</a></p>
  </section>
</main>
<script src="/salidas.js" defer></script>
</body>
</html>
""".format(lang=lang, title=e(title), desc=e(desc), url=e(url), url_es=e(url_es), url_en=e(url_en),
           locale="en_GB" if lang == "en" else "es_ES", locale_alt="es_ES" if lang == "en" else "en_GB",
           base=BASE, v=STYLE_VERSION, ld=json.dumps(ld, ensure_ascii=False), home=home, home_label=T["home"],
           sections=T["sections"], nav=nav, results=results, results_label=T["results"], all=T["all"],
           fecha=e(fecha(date, lang)), h1=e(name), place=e(item["place"]) + " · " if item.get("place") else "",
           source=source, note=note, esp_block=esp_block, events=_events(res.get("events", []), lang))


def _style_version():
    """Versión de styles.css que usa la web (index.html), para que el navegador cargue siempre la buena."""
    try:
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            return re.search(r"styles\.css\?v=(\w+)", f.read()).group(1)
    except (OSError, AttributeError):
        return "1"


STYLE_VERSION = _style_version()


def sitemap(pages):
    urls = ['  <url><loc>%s/%s</loc><changefreq>%s</changefreq><priority>%s</priority></url>' % (BASE, p, f, pr)
            for p, pr, f in SECTIONS]
    urls += ['  <url><loc>%s</loc><lastmod>%s</lastmod><priority>0.6</priority></url>' % (u, d) for u, d in pages]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % "\n".join(urls)
    for path in (os.path.join(ROOT, "sitemap.xml"), os.path.join(ROOT, "public", "sitemap.xml")):
        with open(path, "w", encoding="utf-8") as f:
            f.write(xml)


def run():
    idx = (load_json("results/index.json", {}) or {}).get("items", [])
    comp_items = _comp_items()
    old_short = build_short(comp_items)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(OUT_EN, exist_ok=True)
    keep, pages = set(), []
    for item in sorted(idx, key=lambda x: (x.get("date") or "", x["name"])):
        if not item.get("date") or item.get("link_only") or not item.get("n_podios"):
            continue
        res = load_json("results/%s.json" % item["id"], {}) or {}
        if not res.get("events"):
            continue
        fname = page_slug(item) + ".html"
        if fname in keep:
            continue  # misma competición dos veces en el índice
        keep.add(fname)
        lastmod = (item.get("fetched") or item["date"])[:10]
        for lang, folder in (("es", OUT), ("en", OUT_EN)):
            with open(os.path.join(folder, fname), "w", encoding="utf-8") as f:
                f.write(render(item, res, lang))
            pages.append((page_url(item, lang), lastmod))
    for folder in (OUT, OUT_EN):  # competiciones que ya no tienen resultados (retiradas por estar mal)
        for f in os.listdir(folder):
            if f.endswith(".html") and f not in keep:
                os.remove(os.path.join(folder, f))
    pages = [p for p in pages if "/en/results/" in p[0]]  # en castellano, la página de cada competición es la corta
    pages += run_comps(comp_items, old_short)
    pages += run_wa()
    sitemap(pages)
    return len(keep)


# ------------------------------------------------------------------ PÁGINA DE CADA COMPETICIÓN (Kerman, 21/12/2026)
# calledoss.com/competiciones/<competición>-<fecha> (y /en/competitions/...): una por cada cita del calendario
# que todavía no ha pasado, con fecha, lugar, horario, enlaces oficiales y la previa (inscritos / atletas a
# destacar, con los desplegables por grupo, p. ej. por ritmo en los Tresmiles de Anoeta). Las ya disputadas
# tienen su página de resultados.
OUT_C = os.path.join(ROOT, "public", "competiciones")
OUT_C_EN = os.path.join(ROOT, "public", "en", "competitions")
CTXT = {
    "es": {"title": "%s%s: inscritos, horario y previa · Calledoss", "comps": "Próximas", "comps_href": "/proximas",
           "previa": "Inscritos y atletas a destacar", "men": "Masculino", "women": "Femenino", "other": "Sin sexo indicado en la lista",
           "complete": "Lista oficial completa de inscritos", "dest": "Atletas a destacar", "total": "hay %d inscritos en total",
           "updated": "actualizado", "orig": "Ver la lista de inscritos original", "nopub": "Inscritos no publicados aún. Se revisa cada día: en cuanto la organización publique la lista, aquí aparecerán.",
           "time": "Hora de inicio", "until": "hasta el", "links": "Enlaces oficiales", "res": "Ver los resultados →",
           "all": "← Todas las próximas competiciones", "regs": "%d inscritos", "none": "Sin destacados según los criterios.",
           "desc": "%s (%s%s): horario, enlaces oficiales e inscritos.",
           "pending": "Ya se ha disputado. Los resultados aparecerán aquí en cuanto se publiquen.",
           "schedule": "Horario por series", "serie": "Serie", "pace": "ritmo", "runners": "atletas", "heats": "series",
           "tap": "pulsa una serie para ver quién corre", "pacer": "Liebre", "f_date": "Fecha", "f_place": "Lugar",
           "f_time": "Horario", "f_regs": "Inscritos", "men_s": "hombres", "women_s": "mujeres",
           "f_dest": "A destacar", "f_dest_s": "atletas de la lista oficial", "winner": "Ganador", "winner_f": "Ganadora", "res_heats": "Resultados por series", "tap_res": "pulsa una serie para ver todos los tiempos",
           "general": "Clasificación general",
           "L": {"inscritos": "📋 Inscritos", "resultados": "🏁 Resultados", "directo": "🔴 Directo", "streaming": "📺 Streaming",
                 "horario": "🕒 Horario", "web": "🌐 Web oficial", "info": "ℹ️ Ficha oficial"}},
    "en": {"title": "%s%s: entries, schedule and preview · Calledoss", "comps": "Upcoming", "comps_href": "/en/upcoming",
           "previa": "Entries and athletes to watch", "men": "Men", "women": "Women", "other": "Sex not given in the list",
           "complete": "Full official entry list", "dest": "Athletes to watch", "total": "%d entries in total",
           "updated": "updated", "orig": "See the original entry list", "nopub": "Entries not published yet. Checked every day: they will appear here as soon as the organisers publish the list.",
           "time": "Start time", "until": "until", "links": "Official links", "res": "See the results →",
           "all": "← All upcoming competitions", "regs": "%d entries", "none": "No athletes to watch by our criteria.",
           "desc": "%s (%s%s): schedule, official links and entries.",
           "pending": "Already held. The results will appear here as soon as they are published.",
           "schedule": "Schedule by heat", "serie": "Heat", "pace": "pace", "runners": "runners", "heats": "heats",
           "tap": "tap a heat to see who runs", "pacer": "Pacemaker", "f_date": "Date", "f_place": "Venue",
           "f_time": "Schedule", "f_regs": "Entries", "men_s": "men", "women_s": "women",
           "f_dest": "Featured", "f_dest_s": "athletes from the official list", "winner": "Winner", "winner_f": "Winner", "res_heats": "Results by heat", "tap_res": "tap a heat to see all the times",
           "general": "Overall results",
           "L": {"inscritos": "📋 Entries", "resultados": "🏁 Results", "directo": "🔴 Live", "streaming": "📺 Streaming",
                 "horario": "🕒 Schedule", "web": "🌐 Official website", "info": "ℹ️ Official page"}},
}


SHORT = {}  # id de la cita -> dirección corta (calledoss.com/<corta>), la rellena run_comps
SHORT_FILE = os.path.join(ROOT, "public", "competiciones-cortas.json")
RESERVED = {"index", "panel", "calendario", "contacto", "cookies", "directo", "porra-europeo", "porra", "porras", "privacidad",
            "proximas", "ranking", "resultados", "competiciones", "competiciones-cortas", "en", "data", "images", "fonts",
            "story", "story-inscritos", "sitemap", "robots", "404"}
ROMAN = re.compile(r"^(?=[mdclxvi])m{0,3}(c[md]|d?c{0,3})(x[cl]|l?x{0,3})(i[xv]|v?i{0,3})$")


def short_slug(name):
    """«XLVI Cross Internacional de Venta de Baños» -> «cross-internacional-de-venta-de-banos»:
    el nombre sin números de edición, ordinales ni año."""
    from .common import norm
    w = [x for x in norm(name).split() if not (ROMAN.match(x) or re.match(r"^\d+[aoº]?$", x) or x in ("edicion", "ed"))]
    while w and w[0] in ("de", "del", "la", "el"):
        w = w[1:]
    return "-".join(w)[:60].strip("-") or slugify(name, 60)


def comp_url(item, lang="es"):
    if lang != "en" and SHORT.get(item["id"]):
        return "%s/%s" % (BASE, SHORT[item["id"]])
    return "%s/%s/%s" % (BASE, "en/competitions" if lang == "en" else "competiciones", page_slug(item))


def tdr(s, lang="en"):
    """Motivo de un atleta destacado traducido (como tdr() de script.js)."""
    if lang != "en" or not s:
        return s
    d = _en()
    if s in d["text"]:
        return d["text"][s]
    for regex, r in d["_reasons"]:
        if regex.search(s):
            return re.sub(r"⟦(.*?)⟧", lambda m: td(m.group(1)), regex.sub(r, s))
    return s


def _ath(a, lang):
    nat = ' <small>%s</small>' % e(a["nat"]) if a.get("nat") and a["nat"] != "ESP" else ""
    why = " · ".join(e(tdr(x, lang)) for x in a.get("reasons", []) if x != a.get("grupo"))
    return ('<div class="previa-ath"><b>%s</b>%s%s%s</div>'
            % (e(a["name"]), nat, '<span class="why">%s</span>' % why if why else "",
               '<span class="why">%s</span>' % e(a["club"]) if a.get("club") else ""))


def _col(title, lst, lang):
    T = CTXT[lang]
    if not lst:
        return '<div class="previa-col"><h4>%s</h4><span style="color:var(--gray)">%s</span></div>' % (title, T["none"])
    if all(a.get("grupo") for a in lst):
        grupos = list(dict.fromkeys(a["grupo"] for a in lst))
        body = "".join('<details class="previa-grupo"%s><summary>%s <span>%d</span></summary>%s</details>'
                       % (" open" if i == 0 else "", e(tdr(g, lang)), sum(1 for a in lst if a["grupo"] == g),
                          "".join(_ath(a, lang) for a in lst if a["grupo"] == g)) for i, g in enumerate(grupos))
        return '<div class="previa-col"><h4>%s <small>· %d</small></h4>%s</div>' % (title, len(lst), body)
    return '<div class="previa-col"><h4>%s</h4>%s</div>' % (title, "".join(_ath(a, lang) for a in lst))


HORA_GRUPO = re.compile(r"(\d{1,2}:\d\d) h")


def _cards(ev, M, F, O, solo_f, lang, solo_anun=False):
    """Previa con el diseño de las tarjetas de los Tresmiles para cualquier competición: una tarjeta por
    sexo (o por grupo/ritmo si los hay), con el número grande, la prueba y la lista de atletas dentro."""
    T = CTXT[lang]
    prueba = td(ev.get("name") or "", lang)
    bloques = []
    for sx, lst, lab in (("M", M, T["men"]), ("F", F, T["women"]), ("O", O, T["other"])):
        if sx == "M" and solo_f:
            continue
        if not lst:
            if sx != "O":
                bloques.append((sx, lab, None, []))
            continue
        if all(a.get("grupo") for a in lst):
            for g in dict.fromkeys(a["grupo"] for a in lst):
                bloques.append((sx, lab, tdr(g, lang), [a for a in lst if a["grupo"] == g]))
        else:
            bloques.append((sx, lab, None, lst))
    if not bloques:
        return ""
    cards = []
    for sx, lab, grupo, lst in bloques:
        cls = {"M": "m", "F": "f", "O": "o"}[sx]
        if not lst:
            cards.append('<div class="serie-card %s empty"><div class="sc-head"><span class="sc-hora">0</span>'
                         '<span class="sc-main"><span class="sc-title">%s</span><span class="sc-sub">%s</span></span></div></div>'
                         % (cls, e(lab), T["none"]))
            continue
        filas = ""
        for a in lst:
            nat = ' <span class="sc-nat">%s</span>' % e(a["nat"]) if a.get("nat") and a["nat"] != "ESP" else ""
            why = " · ".join(e(tdr(x, lang)) for x in a.get("reasons", []) if x != a.get("grupo"))
            liebre = "Liebre" in (a.get("reasons") or [])
            filas += ('<div class="sc-ath%s"><span class="sc-who"><b>%s%s</b>%s</span>%s</div>'
                      % (" liebre" if liebre else "", e(a["name"]), nat, '<span class="sc-why">%s</span>' % why if why else "",
                         '<small>%s</small>' % e(a["club"]) if a.get("club") else ""))
        titulo = e(lab) + (" · " + e(grupo) if grupo else "")
        cards.append('<details class="serie-card %s"%s><summary><span class="sc-hora">%d</span>'
                     '<span class="sc-main"><span class="sc-title">%s</span><span class="sc-sub">%s</span></span>'
                     '<span class="sc-n"></span></summary><div class="sc-list">%s</div></details>'
                     % (cls, " open" if len(lst) <= 25 and len(bloques) <= 4 else "", len(lst), titulo, e(prueba), filas))
    return ('<div class="previa-event"><h3>%s%s</h3><div class="serie-timeline">%s</div></div>'
            % (e(prueba), ' <small>· %s</small>' % (T["regs"] % ev["n"]) if ev.get("n") and not solo_anun else "", "".join(cards)))


def _timeline(M, F, lang):
    """Series con hora (p. ej. Tresmiles de Anoeta): una tarjeta por serie, en el orden en que se corren,
    con la hora grande, el sexo en color, el ritmo y los atletas dentro (desplegable)."""
    todos = [(a, "M") for a in M] + [(a, "F") for a in F]
    if not todos or not all(a.get("grupo") and HORA_GRUPO.search(a["grupo"]) for a, _ in todos):
        return ""
    T = CTXT[lang]
    series = {}
    for a, sx in todos:
        series.setdefault(a["grupo"], {"sx": sx, "ath": []})["ath"].append(a)
    orden = sorted(series, key=lambda g: tuple(int(x) for x in HORA_GRUPO.search(g).group(1).split(":")))
    cards = []
    for g in orden:
        sx, ath = series[g]["sx"], series[g]["ath"]
        hora = HORA_GRUPO.search(g).group(1)
        m = re.match(r"Serie (\S+(?: [AB])?)", g)
        num = m.group(1) if m else ""
        ritmo = g.split("ritmo", 1)[1].strip() if "ritmo" in g else ""
        liebres = [a for a in ath if "Liebre" in (a.get("reasons") or [])]
        corredores = [a for a in ath if a not in liebres]
        chips = "".join('<div class="sc-ath%s"><b>%s</b>%s</div>' % (
            " liebre" if a in liebres else "", e(a["name"]),
            '<small>%s%s</small>' % (T["pacer"] + (" · " if a.get("club") else "") if a in liebres else "", e(a.get("club") or ""))
            if a.get("club") or a in liebres else "") for a in liebres + corredores)
        cards.append(
            '<details class="serie-card %s"><summary>'
            '<span class="sc-hora">%s</span>'
            '<span class="sc-main"><span class="sc-title">%s %s · %s</span>%s</span>'
            '<span class="sc-n"><b>%d</b>%s</span></summary><div class="sc-list">%s</div></details>'
            % ("m" if sx == "M" else "f", hora, T["serie"], e(num), T["men"] if sx == "M" else T["women"],
               '<span class="sc-pace">%s %s</span>' % (T["pace"], e(ritmo)) if ritmo else "",
               len(corredores), T["runners"], chips))
    nM, nF = [len({a["name"] for a in L if "Liebre" not in (a.get("reasons") or [])}) for L in (M, F)]  # sin liebres
    leyenda = ('<div class="sc-legend"><span class="m">%s · %d</span><span class="f">%s · %d</span><span>%d %s · %s</span></div>'
               % (T["men"], nM, T["women"], nF, len(orden), T["heats"], T["tap"]))
    return '<h2>%s</h2>%s<div class="serie-timeline">%s</div>' % (T["schedule"], leyenda, "".join(cards))


def _secs(mark):
    """«8:05.23» -> 485.23 (para ordenar por tiempo); None si no es un tiempo."""
    m = re.match(r"^(?:(\d+):)?(\d+)(?:[.,](\d+))?$", (mark or "").strip())
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + int(m.group(2)) + float("0." + m.group(3)) if m.group(3) else int(m.group(1) or 0) * 60 + int(m.group(2))


def _timeline_results(pv, res, lang):
    """Resultados de una competición por series con hora (Tresmiles de Anoeta): las mismas tarjetas que la
    previa, pero con el ganador de cada serie y su lista ordenada por tiempo. Cada atleta se coloca en su
    serie por el nombre (de la lista de series de la previa)."""
    from .common import norm
    if not pv or pv.get("status") != "publicados":
        return ""
    series, sx_of, by_key, inscritos = {}, {}, {}, {}
    for ev in pv.get("events") or []:
        for sx in ("M", "F"):
            for a in ev.get(sx) or []:
                g = a.get("grupo") or ""
                if not HORA_GRUPO.search(g) or "Liebre" in (a.get("reasons") or []):
                    continue
                series.setdefault(g, [])
                inscritos.setdefault(g, []).append(a)  # las que aún no se han corrido enseñan su lista de salida
                sx_of[g] = sx
                by_key[frozenset(norm(a["name"]).split())] = (g, a)
    if not series:
        return ""

    def buscar(name):
        k = frozenset(norm(name).split())
        if k in by_key:
            return by_key[k]
        cand = [v for kk, v in by_key.items() if len(k & kk) >= 2 and (k <= kk or kk <= k)]
        return cand[0] if len(cand) == 1 else None
    # cada serie tiene su hora: si la clasificación trae la hora de una serie, va entera a esa serie
    # (aunque alguien haya cambiado de serie a última hora); si no, cada atleta a la suya por el nombre
    por_hora = {}
    for g in series:
        por_hora.setdefault((sx_of[g], HORA_GRUPO.search(g).group(1).zfill(5)), []).append(g)
    vistos, total, puestos = set(), 0, 0
    for ev in res.get("events") or []:
        for rnd in (ev.get("rounds") if ev.get("rounds") is not None else [ev]):
            sx_ev = "F" if re.search(r"(?i)\bfem|women|mujer", ev.get("name") or "") else "M"
            gs = por_hora.get((sx_ev, (rnd.get("time") or "").strip().zfill(5))) or []
            for r in rnd.get("rows") or []:
                k = norm(r.get("name", ""))
                if not k or k in vistos:
                    continue
                vistos.add(k)
                total += 1
                hit = buscar(r["name"])
                if len(gs) == 1:
                    puestos += 1
                    series[gs[0]].append(dict(r, club=r.get("club") or (hit[1].get("club", "") if hit else "")))
                elif hit:
                    puestos += 1
                    series[hit[0]].append(dict(r, club=r.get("club") or hit[1].get("club", "")))
    if not total or puestos < total * 0.5:
        return ""  # los resultados no casan con la lista de series: se queda la clasificación normal
    T = CTXT[lang]
    cards = []
    for g in sorted(series, key=lambda g: tuple(int(x) for x in HORA_GRUPO.search(g).group(1).split(":"))):
        for r in series[g]:  # «11:19.4- MMP» -> «11:19.4» (la RFEA pega el récord personal a la marca)
            r["mark"] = re.sub(r"-$", "", ((r.get("mark") or "").split() or [""])[0])
        rows = sorted(series[g], key=lambda r: (_secs(r.get("mark")) is None, _secs(r.get("mark")) or 0))
        sx = sx_of[g]
        m = re.match(r"Serie (\S+(?: [AB])?)", g)
        ritmo = g.split("ritmo", 1)[1].strip() if "ritmo" in g else ""
        if not rows:  # todavía sin correr: hora, ritmo y quién sale, como en la previa
            ins = inscritos.get(g) or []
            lista = "".join('<div class="sc-ath"><b>%s</b>%s</div>' % (e(a["name"]), '<small>%s</small>' % e(a["club"]) if a.get("club") else "")
                            for a in ins)
            cards.append(
                '<details class="serie-card %s pend"><summary><span class="sc-hora">%s</span>'
                '<span class="sc-main"><span class="sc-title">%s %s · %s</span>%s</span>'
                '<span class="sc-n"><b>%d</b>%s</span></summary><div class="sc-list">%s</div></details>'
                % ("m" if sx == "M" else "f", HORA_GRUPO.search(g).group(1), T["serie"], e(m.group(1) if m else ""),
                   T["men"] if sx == "M" else T["women"], '<span class="sc-pace">%s %s</span>' % (T["pace"], e(ritmo)) if ritmo else "",
                   len(ins), T["runners"], lista))
            continue
        lista = "".join('<div class="sc-ath res"><span class="sc-pos%s">%d</span><b>%s</b><small>%s</small><span class="sc-mark">%s</span></div>'
                        % (" m%d" % (i + 1) if i < 3 and _secs(r.get("mark")) is not None else "", i + 1, e(r["name"]),
                           e(r.get("club") or ""), e(r.get("mark") or "—")) for i, r in enumerate(rows))
        w = rows[0]
        cards.append(
            '<details class="serie-card %s"><summary><span class="sc-hora">%s</span>'
            '<span class="sc-main"><span class="sc-title">%s %s · %s</span>%s</span>'
            '<span class="sc-win"><small>🏆 %s</small><b>%s</b><span>%s</span></span></summary><div class="sc-list">%s</div></details>'
            % ("m" if sx == "M" else "f", HORA_GRUPO.search(g).group(1), T["serie"], e(m.group(1) if m else ""),
               T["men"] if sx == "M" else T["women"], '<span class="sc-pace">%s %s</span>' % (T["pace"], e(ritmo)) if ritmo else "",
               T["winner"] if sx == "M" else T["winner_f"], e(w["name"]), e(w.get("mark") or ""), lista))
    leyenda = ('<div class="sc-legend"><span class="m">%s</span><span class="f">%s</span><span>%d %s · %s</span></div>'
               % (T["men"], T["women"], len(cards), T["heats"], T["tap_res"]))
    return '<h2>%s</h2>%s<div class="serie-timeline">%s</div>' % (T["res_heats"], leyenda, "".join(cards))


def _facts(item, pv, lang):
    """Franja de datos clave arriba de la página: fecha, lugar, horario e inscritos."""
    T = CTXT[lang]
    tiles = [("📅", T["f_date"], fecha(item["date"], lang).rsplit(" ", 2)[0] if lang == "es" else fecha(item["date"], lang).rsplit(" ", 1)[0], "")]
    if item.get("place"):
        tiles.append(("📍", T["f_place"], item["place"], ""))
    if item.get("time"):
        h = item["time"] + ("–" + item["time_end"] if item.get("time_end") and item["time_end"] != item["time"] else "")
        tiles.append(("🕒", T["f_time"], h, ""))
    if pv and pv.get("status") == "publicados" and (pv.get("n_inscritos") or pv.get("lista_completa")):
        n = pv.get("n_inscritos") or sum(e_.get("n") or 0 for e_ in pv.get("events") or [])
        corre = lambda l: [a for a in (l or []) if "Liebre" not in (a.get("reasons") or [])]  # sin las liebres
        nM = sum(len(corre(e_.get("M"))) for e_ in pv.get("events") or [])
        nF = sum(len(corre(e_.get("F"))) for e_ in pv.get("events") or [])
        if pv.get("lista_completa") and nM + nF:
            n = nM + nF
        if n:
            tiles.append(("👟", T["f_regs"], str(n), "%d %s · %d %s" % (nM, T["men_s"], nF, T["women_s"]) if pv.get("lista_completa") and nM and nF else ""))
    if pv and pv.get("status") == "publicados" and not pv.get("lista_completa"):
        nd = sum(len(e_.get(k) or []) for e_ in pv.get("events") or [] for k in ("M", "F", "otros"))
        if nd:
            tiles.append(("⭐", T["f_dest"], str(nd), T["f_dest_s"]))
    return '<div class="comp-facts">%s</div>' % "".join(
        '<div class="cf"><span class="cf-l">%s %s</span><span class="cf-v">%s</span>%s</div>'
        % (ic, lab, e(v), '<span class="cf-s">%s</span>' % e(sub) if sub else "") for ic, lab, v, sub in tiles)


def _previa(pv, lang):
    T = CTXT[lang]
    if not pv or pv.get("status") != "publicados":
        return '<p class="data-note">📋 %s</p>' % T["nopub"]
    ver = lambda l: [a for a in (l or []) if not a.get("nat") or a["nat"] == "ESP" or a.get("elite_anunciada")]
    head = '⭐ <b>%s</b>' % (T["complete"] if pv.get("lista_completa") else T["dest"])
    if not pv.get("lista_completa") and pv.get("n_inscritos"):
        head += " · " + T["total"] % pv["n_inscritos"]
    if pv.get("updated"):
        head += " · %s %s" % (T["updated"], fecha(pv["updated"][:10], lang))
    if pv.get("sources"):
        head += '<br><a href="%s" target="_blank" rel="noopener">%s</a>' % (e(pv["sources"][0]), T["orig"])
    out = '<p class="data-note">%s</p>' % head
    from .quality import event_sex  # noqa: F401  (mismo criterio de sexo que el resto)
    solo_f = bool(re.search(r"\b(mujer(es)?|femenin[oa]s?|iberdrola)\b", pv.get("name", ""), re.I))
    for ev in pv.get("events") or []:
        M, F, O = ver(ev.get("M")), ver(ev.get("F")), ver(ev.get("otros"))
        if not (M or F or O):
            continue
        tl = _timeline(M, F, lang)
        if tl:
            out += tl
            continue
        out += _cards(ev, M, F, O, solo_f, lang, not (pv.get("n_inscritos") or pv.get("lista_completa")))
    return out


PATRO_FILE = os.path.join(ROOT, "pipeline", "patrocinios.json")
_PATRO = None


def patrocinios():
    """Patrocinadores activos (con web y banner), por id de competición."""
    global _PATRO
    if _PATRO is None:
        d = load_json_file(PATRO_FILE) or {}
        _PATRO = {k: v for k, v in d.items() if not k.startswith("_") and v.get("url") and v.get("banner") and v.get("marca_corta")}
    return _PATRO


def _sponsor(cid, lang):
    p = patrocinios().get(cid)
    if not p:
        return ""
    href = "/ir/%s/%s" % (p["marca_corta"], SHORT.get(cid) or "web")
    lab = "Cobertura patrocinada por" if lang == "es" else "Coverage sponsored by"
    logo = ('<img src="/%s" alt="%s" height="48">' % (e(p["logo"].lstrip("/")), e(p.get("marca") or "")) if p.get("logo") else "<b>%s</b>" % e(p.get("marca") or ""))
    return ('<div class="sponsor"><span class="sponsor-l">%s</span><a href="%s" target="_blank" rel="sponsored noopener">%s</a></div>'
            '<a class="sponsor-banner" href="%s" target="_blank" rel="sponsored noopener"><img src="/%s" alt="%s" width="1200" height="300" loading="lazy"></a>'
            % (lab, href, logo, href, e(p["banner"].lstrip("/")), e(p.get("marca") or "")))


def _video(links, lang):
    """Si hay enlace de retransmisión en YouTube: botón «Streaming» que lleva a YouTube (no se incrusta el vídeo)."""
    u = (links or {}).get("streaming") or ""
    if not re.search(r"(?:youtube\.com|youtu\.be)/", u):
        return ""
    lab = "Streaming"
    return ('<div class="video-directo"><a class="btn-directo" href="%s" target="_blank" rel="noopener">🔴 %s'
            '<span class="ext-arrow" aria-hidden="true">↗</span></a></div>' % (e(u), lab))


# Porras que van dentro de la página de su carrera (id del calendario -> programa de la porra)
PORRA_COMP = {"rfea-2026-12-31-lxii-nationale-nederlanden-san-silvestre-vallecana": "porra-vallecana.js?v=2"}
# Resultados de otra carrera del mismo evento que van en la página (debajo de los atletas a seguir, antes de la porra)
RES_EXTRA = {"rfea-2026-12-31-lxii-nationale-nederlanden-san-silvestre-vallecana": ["manual-2026-12-31-san-silvestre-vallecana-popular"]}


def render_comp(item, pv, res_item, lang="es", res=None, today="", body_wa=None, noindex=False):
    T, R = CTXT[lang], TXT[lang]
    name, date = item["name"], item["date"]
    con_res = bool(res and res.get("events"))
    pasada = (item.get("end_date") or date) < today
    title = (TXT[lang]["title"] if con_res else T["title"]) % (name, "" if date[:4] in name else " " + date[:4])
    place = item.get("place") or ""
    desc = _desc(res_item, lang) if con_res else T["desc"] % (name, fecha(date, lang), ", " + place if place else "")
    url, url_es, url_en = comp_url(item, lang), comp_url(item, "es"), comp_url(item, "en")
    ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": name, "startDate": date,
          "sport": R["sport"], "url": url, "eventStatus": "https://schema.org/EventScheduled",
          "inLanguage": "en-GB" if lang == "en" else "es-ES", "location": {"@type": "Place", "name": place or name}}
    if item.get("end_date"):
        ld["endDate"] = item["end_date"]
    when = fecha(date, lang)
    if item.get("end_date") and item["end_date"] != date:
        when += " %s %s" % (T["until"], fecha(item["end_date"], lang))
    info = []
    if item.get("time"):
        info.append("🕒 <b>%s:</b> %s%s" % (T["time"], e(item["time"]), "–" + e(item["time_end"]) if item.get("time_end") and item["time_end"] != item["time"] else ""))
    links = item.get("links") or {}
    lk = "".join('<a class="ext-link" href="%s" target="_blank" rel="noopener">%s<span class="ext-arrow" aria-hidden="true">↗</span></a>'
                 % (e(links[k]), lab) for k, lab in T["L"].items() if links.get(k) and k != "resultados")
    if lk:
        info.append(lk)
    if body_wa is not None:
        body = body_wa
    elif con_res:
        # ya disputada y con resultados: la página pasa a ser la de resultados
        source, note, esp_block = _res_parts(res_item, res, lang)
        tl = _timeline_results(pv, res, lang)
        general = _events(res.get("events", []), lang)
        if tl:  # por series (como la previa) y debajo la clasificación general
            general = '<h2 class="res-general">%s</h2>%s' % (T["general"], general)
        body = _facts(item, None, lang) + '<p class="data-note">🏁 <b>%s</b> · %s</p>%s%s%s%s' % (TXT[lang]["results"], source, note, esp_block, tl, general)
        if links.get("completa"):  # solo se enseña el podio: la clasificación entera, dentro de la página (clasificacion.js)
            body += ('<details class="clasif-completa" data-id="%s"><summary>%s</summary><div class="clasif-body">%s</div></details>'
                     '<script src="/clasificacion.js?v=1" defer></script>') % (
                e(item["id"]), "See the full results" if lang == "en" else "Ver la clasificación completa",
                "Loading…" if lang == "en" else "Cargando…")
        if lk:
            body += '<p class="data-note">%s</p>' % lk
    else:
        if pasada:
            info.insert(0, "🏁 " + T["pending"])
        info = [x for x in info if not x.startswith("🕒")]  # la hora ya va en la franja de datos
        body = _facts(item, pv, lang) + "".join('<p class="data-note">%s</p>' % x for x in info)
        body += "<h2>%s</h2>%s" % (T["previa"], _previa(pv, lang))
    rf = next((v for v in links.values() if isinstance(v, str) and "atletismorfea.es" in v), None)
    if rf and item.get("source") == "RFEA" and body_wa is None:  # pruebas del calendario de la RFEA: fuente con enlace
        body += '<p class="data-note">%s: <a href="%s" target="_blank" rel="noopener">%s</a></p>' % (
            "Source" if lang == "en" else "Fuente", e(rf), "RFEA calendar" if lang == "en" else "Calendario RFEA")
    vid = _video(links, lang)
    if vid and body_wa is None:  # botón «Streaming» a la retransmisión, justo debajo de la franja de datos
        lk_s = re.compile(r'<a class="ext-link" href="[^"]*" target="_blank" rel="noopener">%s<span class="ext-arrow" aria-hidden="true">↗</span></a>' % re.escape(T["L"]["streaming"]))
        body = lk_s.sub("", body)
        k = body.find('<p class="data-note">')
        body = body[:k] + vid + body[k:] if k >= 0 else vid + body
    if body_wa is None:
        for rid in RES_EXTRA.get(item["id"], []):
            rx = load_json("results/%s.json" % rid, {}) or {}
            if rx.get("events"):
                prov = "provisional" in (rx.get("source") or "").lower()
                body += '<h2>%s · %s</h2>%s%s' % ("Results" if lang == "en" else "Resultados", e(rx.get("name") or ""),
                    '<p class="data-note">%s</p>' % (("Provisional results" if lang == "en" else "Clasificación provisional") + (" · " + e(rx["source"]) if rx.get("source") else "")),
                    _events(rx["events"], lang))
    if item["id"] in PORRA_COMP and lang == "es" and body_wa is None:  # porra dentro de la página, debajo de los inscritos
        body += '<div id="porraVallecana" class="porra porra-comp"></div><script src="/%s" defer></script>' % PORRA_COMP[item["id"]]
    spon = _sponsor(item["id"], lang)
    if spon:  # banner del patrocinador, justo debajo de la franja de datos
        k = body.find('<p class="data-note">')
        body = body[:k] + spon + body[k:] if k >= 0 else spon + body
    nav = "".join('<a href="%s">%s</a>' % (h, t) for h, t in NAV[lang])
    sw_text, sw_lang, sw_label = R["switch"]
    nav += '<a class="lang-switch" href="%s" hreflang="%s" lang="%s" aria-label="%s">%s</a>' % (
        "/en/calendar" if body_wa is not None else (url_en if lang == "es" else url_es)[len(BASE):], sw_lang, sw_lang, sw_label, sw_text)
    return """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
{robots}<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="es" href="{url_es}">
<link rel="alternate" hreflang="en" href="{url_en}">
<link rel="alternate" hreflang="x-default" href="{url_es}">
<link rel="icon" type="image/png" sizes="32x32" href="/images/favicon-32.png">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Calledoss">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{base}/images/compartir.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="/fonts/fonts.css">
<link rel="stylesheet" href="/styles.css?v={v}">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header>
  <div class="nav-wrap">
    <a class="logo" href="{home}" aria-label="{home_label}"><img src="/images/logo.png" alt="Calledoss"><small>CALLEDOSS</small></a>
    <nav class="tabs tabs-static" aria-label="{sections}">
      {nav}
    </nav>
  </div>
</header>
<main class="static-results static-comp">
  <section class="view active">
    <div class="hero">
      <div class="eyebrow"><a href="{sec_href}">{sec}</a> · {when}</div>
      <h1>{h1}</h1>
      <p>{place}</p>
    </div>
    {body}
    <p class="data-note"><a href="{sec_href}">{all}</a></p>
  </section>
</main>
<script src="/salidas.js" defer></script>
</body>
</html>
""".format(sec_href=NAV[lang][2][0] if con_res or pasada else T["comps_href"],
           sec=TXT[lang]["results"] if con_res or pasada else T["comps"], lang=lang, title=e(title), desc=e(desc), url=e(url), url_es=e(url_es), url_en=e(url_en), base=BASE,
           v=STYLE_VERSION, ld=json.dumps(ld, ensure_ascii=False), home=NAV[lang][0][0], home_label=R["home"],
           sections=R["sections"], nav=nav, when=e(when), h1=e(name),
           place=e(place), body=body, all=TXT[lang]["all"] if con_res or pasada else T["all"],
           robots='<meta name="robots" content="noindex, follow">\n' if noindex else "")


def _comp_items():
    """Todas las competiciones: las del calendario y las que solo están en resultados. [(item, resultado o None)]"""
    cal = (load_json("calendar.json", {}) or {}).get("items", [])
    idx = (load_json("results/index.json", {}) or {}).get("items", [])
    res_by = {}
    for r in idx:
        if r.get("date") and not r.get("link_only") and r.get("n_podios"):
            res_by.setdefault(r.get("cal_id") or r["id"], r)
    out, seen, ids = [], set(), set()
    for it in sorted(cal, key=lambda x: (x.get("date") or "", x.get("name") or "")):
        if not it.get("date") or not it.get("name") or page_slug(it) in seen:
            continue
        seen.add(page_slug(it))
        ids.add(it["id"])
        out.append((it, res_by.get(it["id"])))
    for key, r in res_by.items():  # resultados sin cita en el calendario
        if key in ids or r["id"] in ids or page_slug(r) in seen:
            continue
        seen.add(page_slug(r))
        out.append(({"id": key, "name": r["name"], "date": r["date"], "place": r.get("place", ""), "links": {}}, r))
    return out


def _fijas(alias, old):
    """Direcciones de las competiciones con patrocinador: para siempre (ni se borran ni se dan a otra)."""
    return {alias.get(k) or old.get(k) for k in patrocinios()} - {None, ""}


def build_short(items):
    """Dirección corta de cada competición (calledoss.com/<nombre>). Una vez dada no cambia nunca
    (se guarda en competiciones-cortas.json); las puestas a mano (urls_cortas.json) mandan."""
    alias = {k: v for k, v in (load_json_file(os.path.join(ROOT, "pipeline", "urls_cortas.json")) or {}).items() if not k.startswith("_")}
    old = load_json_file(SHORT_FILE) or {}
    SHORT.clear()
    used = set(RESERVED)
    ids = {it["id"] for it, _ in items}
    for k, v in alias.items():
        if k in ids:
            SHORT[k] = v
            used.add(v)
    used |= _fijas(alias, old)  # las páginas con patrocinador no ceden nunca su dirección
    for k, v in old.items():
        if k in ids and k not in SHORT and v not in used:
            SHORT[k] = v
            used.add(v)
    for it, _ in items:
        if it["id"] in SHORT:
            continue
        s_ = short_slug(it["name"])
        if s_ in used:  # otra edición u otra cita con el mismo nombre: con el año, y si no basta, con la fecha
            s_ = "%s-%s" % (s_, it["date"][:4])
        if s_ in used:
            s_ = "%s-%s" % (s_[:-5], it["date"])
        if s_ in used:
            s_ = page_slug(it)
        used.add(s_)
        SHORT[it["id"]] = s_
    return old


def run_comps(items, old, today=None):
    """Una página por competición en calledoss.com/<corta>: antes de disputarse, inscritos y previa;
    cuando tiene resultados, los resultados. En inglés: /en/competitions/<nombre>-<fecha>."""
    import datetime as dt
    today = today or dt.date.today().isoformat()
    prev = {x["id"]: x for x in (load_json("previas.json", {}) or {}).get("items", [])}
    os.makedirs(OUT_C_EN, exist_ok=True)
    pub = os.path.join(ROOT, "public")
    keep_en, pages = set(), []
    for it, r in items:
        res = (load_json("results/%s.json" % r["id"], {}) or {}) if r else {}
        pv = prev.get(it["id"])
        fname = page_slug(it) + ".html"
        keep_en.add(fname)
        for lang, path in (("es", os.path.join(pub, SHORT[it["id"]] + ".html")), ("en", os.path.join(OUT_C_EN, fname))):
            with open(path, "w", encoding="utf-8") as f:
                f.write(render_comp(it, pv, r, lang, res=res, today=today))
            pages.append((comp_url(it, lang), ((r or {}).get("fetched") or (pv or {}).get("updated") or it["date"])[:10]))
    fijas = _fijas({k: v for k, v in (load_json_file(os.path.join(ROOT, "pipeline", "urls_cortas.json")) or {}).items() if not k.startswith("_")}, old)
    for s_ in set(old.values()) - set(SHORT.values()) - fijas:  # una página con patrocinador no se borra nunca
        if s_ not in RESERVED and os.path.exists(os.path.join(pub, s_ + ".html")):
            os.remove(os.path.join(pub, s_ + ".html"))
    for f in os.listdir(OUT_C_EN):
        if f.endswith(".html") and f not in keep_en:
            os.remove(os.path.join(OUT_C_EN, f))
    if os.path.isdir(OUT_C):  # la primera versión (calledoss.com/competiciones/...), sustituida por las cortas
        for f in os.listdir(OUT_C):
            os.remove(os.path.join(OUT_C, f))
        os.rmdir(OUT_C)
    with open(SHORT_FILE, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(SHORT.items())), f, ensure_ascii=False, indent=0)
    _redirects(items, old)
    with open(os.path.join(pub, "patrocinios.json"), "w", encoding="utf-8") as f:  # lo lee el contador de clics
        json.dump({k: {x: v[x] for x in ("marca", "marca_corta", "url")} for k, v in patrocinios().items()}, f, ensure_ascii=False)
    return pages


REDIR_FILE = os.path.join(ROOT, "pipeline", "redirecciones-cortas.json")


def _redirects(items, old):
    """Si una competición cambia de dirección corta (p. ej. se le pone un nombre a mano como /sansileonesa),
    la dirección anterior sigue funcionando y lleva a la nueva (public/_redirects de Cloudflare)."""
    red = load_json_file(REDIR_FILE) or {}
    for k, v in old.items():
        if k in SHORT and SHORT[k] != v:
            red[v] = SHORT[k]
    for it, _ in items:  # la dirección automática de las que tienen un nombre puesto a mano
        auto = short_slug(it["name"])
        if it["id"] in SHORT and auto != SHORT[it["id"]] and auto not in SHORT.values():
            red[auto] = SHORT[it["id"]]
    vivos = set(SHORT.values())
    red = {a: b for a, b in red.items() if a not in vivos and b in vivos and a not in RESERVED}
    with open(REDIR_FILE, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(red.items())), f, ensure_ascii=False, indent=0)
    with open(os.path.join(ROOT, "public", "_redirects"), "w", encoding="utf-8") as f:
        f.write("# Direcciones cortas antiguas de competiciones -> la actual (lo genera pipeline/static_pages.py)\n")
        f.writelines("/%s /%s 301\n" % (a, b) for a, b in sorted(red.items()))
        f.write("# Banners de patrocinadores: cada clic pasa por el contador (worker) y va a la web de la marca\n"
                "/ir/:marca/:comp https://calledoss-panel.kermantxo.workers.dev/ir/:marca?c=:comp 302\n")
        f.write("# Páginas retiradas\n/milla-donostia-2027 / 301\n/milla-donostia-2027.html / 301\n")


def load_json_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ COMPETICIONES DE WORLD ATHLETICS (Kerman, 21/12/2026)
# «Cuando digo todos es todos»: también cada competición internacional del calendario de World Athletics
# (wa_calendario.json, lo que viene) y de sus resultados del año (wa_resultados.json) tiene su página en
# calledoss.com/<nombre-corto>, con el mismo diseño. Solo en castellano (en inglés serían el doble de archivos
# y Cloudflare admite 20.000). Las que no tienen españoles no se indexan en Google (páginas casi vacías).
WA_SHORT_FILE = os.path.join(ROOT, "public", "competiciones-wa.json")
WA_URL = "https://worldathletics.org/en/competitions/calendar-results/results/%s"


def _wa_body(x, pasada):
    T = CTXT["es"]
    corta = lambda d: fecha(d, "es").rsplit(" ", 2)[0]
    tiles = [("📅", T["f_date"], corta(x["d"]) + (" – " + corta(x["e"]) if x.get("e") and x["e"] != x["d"] else ""), "")]
    lugar = x.get("p") or ""
    m = re.search(r"\(([A-Z]{3})\)\s*$", lugar)
    if lugar:
        sin_pais = re.sub(r"\s*-?\s*\([A-Z]{3}\)\s*$", "", lugar)
        tiles.append(("📍", T["f_place"], sin_pais.split(",")[-1].strip() or lugar, sin_pais if "," in sin_pais else ""))
    if m:
        tiles.append(("🌍", "País", m.group(1), ""))
    esp = x.get("esp")
    if pasada and esp:
        tiles.append(("🇪🇸", "Españoles", str(len({r["n"] for r in esp})), "en los resultados oficiales"))
    body = '<div class="comp-facts">%s</div>' % "".join(
        '<div class="cf"><span class="cf-l">%s %s</span><span class="cf-v">%s</span>%s</div>'
        % (ic, lab, e(v), '<span class="cf-s">%s</span>' % e(sub) if sub else "") for ic, lab, v, sub in tiles)
    links = '<a class="ext-link" href="%s" target="_blank" rel="noopener">🌐 World Athletics<span class="ext-arrow" aria-hidden="true">↗</span></a>' % (WA_URL % x["i"])
    if x.get("w"):
        links += ' <a class="ext-link" href="%s" target="_blank" rel="noopener">🌐 Web oficial<span class="ext-arrow" aria-hidden="true">↗</span></a>' % e(x["w"])
    body += '<p class="data-note">%s</p>' % links
    if x.get("x"):
        body += '<p class="data-note">⚠️ <b>Cancelada</b> según World Athletics.</p>'
    if not pasada:
        return body + ('<h2>Españoles</h2><p class="data-note">🌍 Competición internacional del calendario de World Athletics. '
                       'Cuando se dispute, aquí aparecerán los resultados de los atletas españoles que participen.</p>')
    body += "<h2>Resultados de los españoles</h2>"
    if x.get("s") == "p":
        return body + '<p class="data-note">🔎 <b>Revisando resultados.</b> World Athletics ya ha publicado los resultados; se están leyendo para buscar a los españoles.</p>'
    if x.get("s") == "v" or esp is None:
        return body + '<p class="data-note">World Athletics no ha publicado la clasificación completa de esta competición.</p>'
    if not esp:
        return body + '<p class="data-note">Ningún atleta con nacionalidad española aparece en los resultados oficiales.</p>'
    por = {}
    for r in esp:
        por.setdefault(r["n"], []).append(r)
    cards = ""
    for n, rs in por.items():
        filas = "".join('<div class="sc-ath res"><span class="sc-pos%s">%s</span><span class="sc-who"><b>%s</b><span class="sc-why">%s</span></span><small></small><span class="sc-mark">%s</span></div>'
                        % (" m%s" % r["pos"] if r.get("pos") in ("1", "2", "3") else "", e(r.get("pos") or "–"), e(r.get("ev") or ""),
                           e(r["r"]) if r.get("r") and not re.match(r"^final$", r["r"], re.I) else "", e(r.get("m") or "")) for r in rs)
        sx = "f" if any("Mujeres" in (r.get("ev") or "") for r in rs) else "m"
        cards += ('<details class="serie-card %s" open><summary><span class="sc-hora">🇪🇸</span><span class="sc-main"><span class="sc-title">%s</span>'
                  '<span class="sc-sub">%d %s</span></span><span class="sc-n"></span></summary><div class="sc-list">%s</div></details>'
                  % (sx, e(n), len(rs), "prueba" if len(rs) == 1 else "pruebas", filas))
    return body + '<div class="serie-timeline">%s</div>' % cards


def run_wa(today=None):
    import datetime as dt
    today = today or dt.date.today().isoformat()
    cal = (load_json("wa_calendario.json", {}) or {}).get("items", [])
    res = (load_json("wa_resultados.json", {}) or {}).get("items", [])
    todos = {}
    for x in res + cal:  # si está en los dos, manda la de resultados
        todos.setdefault(x["i"], x)
    old = {int(k): v for k, v in (load_json_file(WA_SHORT_FILE) or {}).items()}
    used = set(RESERVED) | set(SHORT.values())
    short = {}
    for i, v in old.items():
        if i in todos and v not in used:
            short[i] = v
            used.add(v)
    for x in sorted(todos.values(), key=lambda x: (x["d"], x["i"])):
        if x["i"] in short:
            continue
        s_ = short_slug(x["n"])[:60].strip("-") or "competicion"
        for cand in (s_, "%s-%s" % (s_, x["d"][:4]), "%s-%s" % (s_, x["d"]), "%s-%s" % (s_, x["i"])):
            if cand not in used:
                break
        used.add(cand)
        short[x["i"]] = cand
    pub = os.path.join(ROOT, "public")
    pages = []
    for i, x in todos.items():
        pasada = (x.get("e") or x["d"]) < today or "s" in x or "esp" in x
        item = {"id": "wa-%s" % i, "name": x["n"], "date": x["d"], "end_date": x.get("e"), "place": x.get("p") or ""}
        SHORT[item["id"]] = short[i]
        con_esp = bool(x.get("esp"))
        html = render_comp(item, None, None, "es", today=today if pasada else "0000", body_wa=_wa_body(x, pasada), noindex=not con_esp)
        path = os.path.join(pub, short[i] + ".html")
        if not os.path.exists(path) or open(path, encoding="utf-8").read() != html:
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
        if con_esp:
            pages.append(("%s/%s" % (BASE, short[i]), x["d"]))
    for i, v in old.items():  # las que ya no están en los datos de World Athletics
        if i not in short and v not in SHORT.values() and v not in RESERVED and os.path.exists(os.path.join(pub, v + ".html")):
            os.remove(os.path.join(pub, v + ".html"))
    with open(WA_SHORT_FILE, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(short.items())}, f, ensure_ascii=False, separators=(",", ":"))
    return pages
