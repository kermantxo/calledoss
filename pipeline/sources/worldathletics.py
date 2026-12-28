"""World Athletics — worldathletics.org

Desde diciembre de 2026 la web es nueva (Next.js con «app router») y ya no trae __NEXT_DATA__:
* Calendario: la API pública que usa su propio buscador, /en/api/competitions (100 por página).
  - toggle=custom&from&to: lo que empieza desde hace ~5 días en adelante (el pasado lo recorta).
  - toggle=results&from&to: lo ya disputado que tiene resultados publicados.
* Resultados de un día: la «acción de servidor» getCompetitionResultsView(id, día) de la página
  /en/competitions/calendar-results/results/<id>. Su código interno cambia cuando WA publica una
  versión nueva de la web: se busca solo en los scripts públicos de la página (y se guarda).
"""
import json
import re

from ..common import clean, load_json, save_json, today

BASE = "https://worldathletics.org"
CAL = "https://www.worldathletics.org/en/competitions/calendar-results"
API = "https://www.worldathletics.org/en/api/competitions"

# Categorías de World Athletics que siempre nos interesan (OW = JJOO/Mundiales,
# DF = final Diamond League, GW/GL = Diamond League y Continental Tour Gold, A = área).
TOP_CATEGORIES = {"OW", "DF", "GW", "GL", "A"}
TOP_GROUPS = ("diamond league", "world athletics championships", "world athletics indoor",
              "european athletics", "olympic games", "continental tour gold", "world athletics relays",
              "world athletics road running", "world athletics cross country", "world athletics race walking",
              "mediterranean games", "ibero-american", "iberoamerican", "european cup", "european team",
              "world athletics u20", "european athletics u2", "european athletics u18", "world university")

DISCIPLINE_ES = {
    "Outdoor": "Pista Aire libre", "Indoor": "Short Track", "Road Running": "Ruta",
    "Cross Country": "Cross", "Race Walking": "Marcha", "Mountain Running": "Trail",
    "Trail Running": "Trail", "Combined Events": "Pista Aire libre",
}


# ------------------------------------------------------------------ calendario (API)

_CACHE = {}


def competitions(http, toggle="custom", frm=None, to=None, max_pages=150):
    """Todas las competiciones de la API del calendario (documentos tal cual los da WA)."""
    key = (toggle, frm, to)
    if key in _CACHE:
        return _CACHE[key]
    out, seen, skip, count = [], set(), 0, None
    for _ in range(max_pages):
        params = {"toggle": toggle, "today": today().isoformat(), "top": 100, "skip": skip}
        if frm:
            params["from"] = frm
        if to:
            params["to"] = to
        d = http.get(API, params=params, headers={"Accept": "application/json"}).json()
        docs = d.get("documents") or []
        count = d.get("count") or 0
        for x in docs:
            if x.get("Id") not in seen:
                seen.add(x.get("Id"))
                out.append(x)
        skip += 100
        if not docs or skip >= count:
            break
    if count and len(out) < count * 0.95:
        raise RuntimeError("World Athletics dio %d de %d competiciones" % (len(out), count))
    _CACHE[key] = out
    return out


def results_url(cid):
    return "%s/results/%s" % (CAL, cid)


def _groups(doc):
    return [g.get("Name") or "" for g in doc.get("CompetitionGroups") or []]


def _relevant(doc):
    if ((doc.get("Venue") or {}).get("CountryCode") or "") == "ESP":
        return True
    if ((doc.get("RankingCategory") or {}).get("Label") or "") in TOP_CATEGORIES:
        return True
    grp = " ".join(_groups(doc)).lower() + " " + (doc.get("Name") or "").lower()
    return any(g in grp for g in TOP_GROUPS)


def _to_item(doc):
    cats = [c.get("Label") for c in doc.get("CompetitionDisciplineCategories") or []]
    disc = cats[0] if cats else ""
    venue = clean((doc.get("Venue") or {}).get("DisplayName"))
    spain = ((doc.get("Venue") or {}).get("CountryCode") or "") == "ESP"
    place = re.sub(r"\s*\(ESP\)$", "", venue) if spain else venue
    links = {"info": results_url(doc["Id"])}
    if doc.get("WebsiteUrl"):
        links["web"] = doc["WebsiteUrl"]
    return {
        "id": "wa-%s" % doc["Id"],
        "name": clean(doc.get("Name")),
        "date": doc.get("ISOStartDate"),
        "end_date": doc.get("ISOEndDate") if doc.get("ISOEndDate") != doc.get("ISOStartDate") else None,
        "place": place,
        "type": DISCIPLINE_ES.get(disc, disc or "Internacional") if spain else "Internacional",
        "cat": "WA · %s" % ((doc.get("RankingCategory") or {}).get("Label") or "—"),
        "intl": not spain,
        "source": "World Athletics",
        "links": links,
        "live": [{"kind": "wa", "id": int(doc["Id"])}],
    }


def calendar(http, start=None, end=None, past=False):
    """Competiciones de World Athletics que nos interesan (en España, o de categoría alta).

    Como antes del cambio de web: lo que viene (desde hace unos días). Con past=True también lo
    ya disputado con resultados (lo usa la búsqueda de resultados atrasados)."""
    import datetime as dt
    t = today()
    start = start or t.replace(month=1, day=1).isoformat()
    end = end or t.replace(year=t.year + (1 if t.month >= 10 else 0), month=12, day=31).isoformat()
    docs = {}
    if past and start <= t.isoformat():
        for x in competitions(http, "results", start, min(end, t.isoformat())):
            docs[x["Id"]] = x
    if end >= (t - dt.timedelta(days=5)).isoformat():
        for x in competitions(http, "custom", t.isoformat(), end):
            docs[x["Id"]] = x
    return [_to_item(x) for x in sorted(docs.values(), key=lambda x: x.get("ISOStartDate") or "")
            if _relevant(x) and start <= (x.get("ISOStartDate") or "") <= end]


# ------------------------------------------------------------------ resultados (acción de servidor)

def fuera_de_espana(item):
    """Internacional de World Athletics: las que salen en azul en la web (su fuente es World Athletics)
    o cualquiera fuera de España (lugar con código de país que no es ESP)."""
    if not item:
        return False
    return item.get("source") == "World Athletics" or bool(item.get("intl") and not re.search(r"\(ESP\)", item.get("place") or ""))


def solo_espanoles(res):
    """Kerman (28/12/2026): en las internacionales, en los resultados solo los españoles (sin podio extranjero)."""
    if not res:
        return res
    evs = []
    for e in res.get("events", []):
        rounds = [dict(r, rows=[x for x in r["rows"] if x.get("nat") == "ESP"]) for r in e.get("rounds", [])]
        rounds = [r for r in rounds if r["rows"]]
        if rounds:
            evs.append(dict(e, rounds=rounds))
    return dict(res, events=evs)


ACTION_NAME = "getCompetitionResultsView"
_ACTION = {}


def _find_action(http, comp_id):
    """Busca el código de la acción getCompetitionResultsView en los scripts públicos de la página."""
    html = http.get(results_url(comp_id)).text
    for js in sorted(set(re.findall(r'/en/_next/static/chunks/[A-Za-z0-9_.-]+\.js', html))):
        try:
            code = http.get("https://www.worldathletics.org" + js, timeout=30).text
        except Exception:
            continue
        m = re.search(r'createServerReference\)?\("([0-9a-f]{30,})"[^;]{0,200}?"' + ACTION_NAME + '"', code)
        if m:
            return m.group(1)
    raise RuntimeError("No encuentro la acción %s en la web de World Athletics" % ACTION_NAME)


def view(http, comp_id, day=1):
    """Resultados de un día tal como los pinta la web: {header, dayOptions, selectedDay, groups...}."""
    if "id" not in _ACTION:
        _ACTION["id"] = (load_json("state/wa_action.json", {}) or {}).get("id") or _find_action(http, comp_id)
    for intento in range(2):
        r = http.post(results_url(comp_id), data=json.dumps([int(comp_id), int(day)]),
                      headers={"Next-Action": _ACTION["id"], "Content-Type": "text/plain;charset=UTF-8",
                               "Accept": "text/x-component"}, retries=1)
        for line in r.content.decode("utf-8", "replace").split("\n"):  # no splitlines: los nombres pueden traer separadores Unicode
            if line.startswith("1:"):
                v = json.loads(line[2:])
                if isinstance(v, dict) and "groups" in v:
                    save_json("state/wa_action.json", {"id": _ACTION["id"]}, compact=True)
                    return v
                if v is None:
                    return None  # la competición no tiene resultados ese día
        if intento == 0:  # la web cambió de versión: código nuevo
            _ACTION["id"] = _find_action(http, comp_id)
    raise RuntimeError("World Athletics no devolvió resultados de %s (día %s)" % (comp_id, day))


_MON = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}


def day_date(label):
    """'06 DEC 2026' -> '2026-12-06'."""
    m = re.match(r"(\d{1,2}) ([A-Z]{3}) (\d{4})", label or "")
    return "%s-%02d-%02d" % (m.group(3), _MON.get(m.group(2), 1), int(m.group(1))) if m else None


def races(v):
    """Cada carrera de un día: (prueba en castellano, ronda en castellano, es_final, filas)."""
    for g in (v or {}).get("groups") or []:
        for d in g.get("disciplines") or []:
            for race in d.get("races") or []:
                label = (race.get("roundLabel") or "").title()
                if race.get("heatNumber"):  # «Round 1 - Heat» + 3 -> «Round 1 - Heat 3»
                    label = (label if re.search(r"heat$", label, re.I) else label + " Heat") + " %s" % race["heatNumber"]
                is_final = bool(re.search(r"\bfinal\b", label, re.I)) and not re.search(r"semi|qualification", label, re.I)
                rows = []
                for r in race.get("rows") or []:
                    a = r.get("athlete") or {}
                    name = " ".join(x for x in [a.get("firstName") or "", a.get("lastName") or ""] if x).strip()
                    nat = a.get("nationalityCode") or r.get("nationalityCode") or r.get("countryCode") or ""
                    if not name:  # relevos: el equipo
                        team = r.get("team") or {}
                        name = (team.get("name") if isinstance(team, dict) else team) or r.get("teamName") or nat
                        nat = nat or (team.get("countryCode") if isinstance(team, dict) else "") or ""
                    recs = r.get("records") or []
                    recs = " ".join(x if isinstance(x, str) else (x.get("label") or x.get("code") or "") for x in recs)
                    rows.append({
                        "pos": str(r.get("rank") or "").rstrip("."),
                        "name": _nice_name(name),
                        "nat": nat,
                        "mark": r.get("result") or "",
                        "wind": r.get("wind") or "",
                        "note": " ".join(x for x in [recs, "Q" if r.get("qualified") else ""] if x),
                    })
                yield _event_es(race.get("disciplineName") or ""), _round_es(label), is_final, rows


def results(http, comp_id, only_day=None):
    """Todos los días de resultados de una competición.

    Devuelve las pruebas con: podio de cada final + todos los españoles (ESP) de cualquier ronda.
    """
    first = view(http, comp_id, 1)
    if not first:
        return None
    days = [int(d["value"]) for d in first.get("dayOptions") or [] if str(d.get("value", "")).isdigit()] or [1]
    if only_day is not None and only_day in days:
        days = [only_day]  # modo directo: solo el día en curso
    events = {}
    for day in days:
        data = first if day == 1 else (view(http, comp_id, day) or {})
        for name, rnd, is_final, rows in races(data):
            e = events.setdefault(name, {"name": name, "rounds": []})
            keep = [x for x in rows if x["nat"] == "ESP"]
            if is_final:
                top = rows[:3]
                keep = top + [x for x in keep if x not in top]
            if keep:
                e["rounds"].append({"round": rnd, "final": is_final, "rows": keep})
    evs = [e for e in events.values() if e["rounds"]]
    h = first.get("header") or {}
    return {"competition": {"name": h.get("name"), "venue": h.get("venue"), "start": None, "end": None},
            "events": evs}


def program(http, comp_id):
    """Programa prueba a prueba de una competición, día a día: [{d, t, e, r, done}].

    World Athletics no publica la hora de cada prueba en estas competiciones (t queda vacío),
    pero sí qué pruebas y rondas hay cada día y cuáles tienen ya resultados."""
    first = view(http, comp_id, 1) or {}
    out = []
    for dd in first.get("dayOptions") or []:
        date = day_date(dd.get("label"))
        if not date:
            continue
        data = first if str(dd.get("value")) == "1" else (view(http, comp_id, dd["value"]) or {})
        seen = set()
        for name, rnd, _, rows in races(data):
            rnd = re.sub(r"\s*-?\s*serie \d+$", "", rnd)
            if (name, rnd) in seen:
                continue  # varias series de la misma ronda: una sola línea
            seen.add((name, rnd))
            out.append({"d": date, "t": "", "e": name, "r": rnd, "done": any(r["mark"] for r in rows)})
    return out


def _nice_name(n):
    # 'Gift LEOTLELA' -> 'Gift Leotlela'
    return " ".join(w if not w.isupper() or len(w) <= 2 else w.capitalize() for w in n.split())


EVENT_WORDS = [
    (r"^Men's ", "", " Hombres"), (r"^Women's ", "", " Mujeres"), (r"^Mixed ", "", " Mixto"),
]
EVENT_ES = {
    "Metres Hurdles": "m vallas", "Metres Steeplechase": "m obstáculos", "Metres Race Walk": "m marcha",
    "Kilometres Race Walk": "km marcha", "Metres": "m", "Kilometres": "km", "Half Marathon": "Media maratón",
    "Marathon": "Maratón", "High Jump": "Altura", "Pole Vault": "Pértiga", "Long Jump": "Longitud",
    "Triple Jump": "Triple salto", "Shot Put": "Peso", "Discus Throw": "Disco", "Hammer Throw": "Martillo",
    "Javelin Throw": "Jabalina", "Decathlon": "Decatlón", "Heptathlon": "Heptatlón", "Pentathlon": "Pentatlón",
    "Relay": "relevos", "Road Mile": "Milla en ruta", "Mile": "Milla", "Road": "ruta", "Cross Country": "Cross",
    "Race Walk": "marcha", "Heats": "Series", "Half Marathon Race Walk": "Media maratón marcha",
}


def _event_es(name):
    suffix = ""
    for pat, rep, suf in EVENT_WORDS:
        if re.match(pat, name):
            name = re.sub(pat, rep, name)
            suffix = suf
            break
    # la web nueva escribe «60 metres», «Long jump»: mayúscula inicial como en la antigua
    name = " ".join(w[:1].upper() + w[1:] for w in name.split())
    for en, es in sorted(EVENT_ES.items(), key=lambda kv: -len(kv[0])):
        name = name.replace(en, es)
    name = re.sub(r"(\d),(\d{3})", r"\1.\2", name)
    name = re.sub(r"(\d) m\b", r"\1m", name)
    return clean(name + suffix)


ROUND_ES = [("Final", "Final"), ("Semi-Final", "Semifinal"), ("Round 1", "Ronda 1"), ("Heat", "serie"),
            ("Qualification", "Clasificación"), ("Preliminary Round", "Ronda preliminar"), ("Group", "Grupo")]


def _round_es(r):
    for en, es in ROUND_ES:
        r = r.replace(en, es)
    return r
