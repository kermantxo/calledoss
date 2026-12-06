"""TRACX: el cronometraje en directo de la app oficial de grandes carreras (p. ej. Maratón Valencia).

API pública de su web (tracx.events), la misma que usa la página de clasificaciones:
  /v1/web/events/<evento>/races/<carrera>?include=timelines,waves,rankings   puntos de control y clasificaciones
  /v1/web/events/<evento>/rankings/<clasificación>/results?itemsPerPage=..   atletas (sexo, país, estado, dorsal)
  /v1/web/events/<evento>/participants/<atleta>?include=splits              paso por cada punto (ms desde su salida)

Con los pasos de cada atleta se calcula, en cada punto (5 km, 10 km... meta), la clasificación general y la de
españoles, masculina y femenina. Se consultan todos los atletas de la salida élite y los primeros de la popular.
"""
import datetime as dt
import html
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from ..common import MADRID, load_json, save_json, strip_accents, iso_now, USER_AGENT
from ..names import _cap

API = "https://api.tracx.events/v1/web"
WEB = "https://tracx.events/es/events/%s/races/%s"
ESTADO = "state/tracx.json"
TOP_GENERAL = 10   # filas de la general en cada paso
TOP_ESP = 15       # filas de españoles en cada paso
OPEN_TOP = 200     # de la salida popular, los primeros de cada sexo
VIGILAR_ELITE = 25  # en cada vuelta se piden los pasos de los 25 primeros de cada clasificación élite,
VIGILAR_OPEN = 10   # los 10 primeros de cada popular y todos los españoles (TRACX corta si se le pide mucho)
GUARDAR = 100      # filas de la general que pasan a Resultados

# códigos de país de TRACX (ISO de 2 letras) → los de atletismo (COI / World Athletics)
IOC = {"ES": "ESP", "KE": "KEN", "ET": "ETH", "UG": "UGA", "ER": "ERI", "TZ": "TAN", "MA": "MAR", "FR": "FRA",
       "GB": "GBR", "DE": "GER", "IT": "ITA", "PT": "POR", "NL": "NED", "BE": "BEL", "US": "USA", "JP": "JPN",
       "BH": "BRN", "IL": "ISR", "SD": "SUD", "ZA": "RSA", "CH": "SUI", "NO": "NOR", "SE": "SWE", "DK": "DEN",
       "FI": "FIN", "IE": "IRL", "PL": "POL", "AU": "AUS", "CA": "CAN", "MX": "MEX", "BR": "BRA", "AR": "ARG",
       "CL": "CHI", "CO": "COL", "PE": "PER", "EC": "ECU", "CN": "CHN", "KR": "KOR", "TR": "TUR", "RO": "ROU",
       "AT": "AUT", "CZ": "CZE", "HU": "HUN", "GR": "GRE", "BI": "BDI", "RW": "RWA", "DJ": "DJI", "LS": "LES",
       "NZ": "NZL", "HR": "CRO", "SI": "SLO", "SK": "SVK", "BG": "BUL", "LT": "LTU", "LV": "LAT", "EE": "EST",
       "UA": "UKR", "IN": "IND", "QA": "QAT", "AE": "UAE", "DZ": "ALG", "TN": "TUN", "EG": "EGY", "LU": "LUX",
       "IS": "ISL", "BY": "BLR", "RS": "SRB", "MD": "MDA", "VE": "VEN", "UY": "URU", "GT": "GUA", "CR": "CRC",
       "PR": "PUR", "SA": "KSA", "MN": "MGL", "ZW": "ZIM", "NA": "NAM", "BW": "BOT", "NG": "NGR", "AD": "AND",
       "SO": "SOM", "YE": "YEM", "LY": "LBA", "TW": "TPE", "ID": "INA", "MY": "MAS", "PH": "PHI", "VN": "VIE"}

# clasificación en vivo oficial de la organización, para la meta (por evento de TRACX)
OFICIAL = {"2181": "https://resultados.valenciaciudaddelrunning.com/live-results-api/maraton/"}

# no corren a pie (handbike / ciclismo adaptado): fuera de todas las clasificaciones
EXCLUIR = ["Mikel Goicoechea", "Mikel Goiokoetxea"]

LIEBRE = re.compile(r"grupo|group|personal|pacer", re.I)


def _get(s, url, **params):
    import time
    for intento in range(4):
        r = s.get(url, params=params, timeout=30)
        if r.status_code == 429 and intento < 3:  # TRACX corta si se le pide mucho seguido: se espera y se reintenta
            time.sleep(5 * (intento + 1))
            continue
        r.raise_for_status()
        return r.json()


def _session():
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return s


def _entry_list(http, url):
    """Dorsal → (nombre, país, liebre) de la entry list oficial (tablas de élite), guardada para el día."""
    st = load_json(ESTADO, {}) or {}
    hoy = dt.datetime.now(MADRID).date().isoformat()
    if (st.get("entry") or {}).get("fecha") == hoy and (st["entry"].get("url") == url):
        return {k: tuple(v) for k, v in st["entry"]["dorsales"].items()}
    out = {}
    try:
        s = http.get(url, timeout=30).text
        for tabla in re.findall(r"<table.*?</table>", s, re.S):
            for tr in re.findall(r"<tr.*?</tr>", tabla, re.S):
                c = [html.unescape(re.sub(r"<[^>]+>", "", x)).replace("\xa0", " ").strip()
                     for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                if len(c) >= 5 and c[0].isdigit() and c[2]:
                    out[c[0]] = (re.sub(r"\s+", " ", c[2]), c[3], bool(c[1].upper() == "PACER" or LIEBRE.search(c[4])))
    except Exception:
        return {}
    if out:
        st["entry"] = {"fecha": hoy, "url": url, "dorsales": out}
        save_json(ESTADO, st, compact=True)
    return out


def _ms(t):
    """«02:07:40» (o «2:07:40.3») → milisegundos."""
    m = re.match(r"^(\d+):(\d\d):(\d\d)(?:[.,](\d+))?$", (t or "").strip())
    if not m:
        return None
    return ((int(m.group(1)) * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000


def _seg(ms):
    """Segundos de la marca oficial: en ruta se redondea siempre hacia arriba (2:03:10,59 → 2:03:11)."""
    return -(-int(ms) // 1000)


def _llegada(i):
    """Tiempo de llegada en milisegundos (salida y llegada exactas; si no, el que trae redondeado)."""
    try:
        a = dt.datetime.fromisoformat(i["start_time"].replace("Z", "+00:00"))
        b = dt.datetime.fromisoformat(i["finish_time"].replace("Z", "+00:00"))
        return int((b - a).total_seconds() * 1000)
    except Exception:
        return _ms(i.get("race_time"))


def _mark(ms):
    s = _seg(ms)
    h, m, sec = s // 3600, s // 60 % 60, s % 60
    return "%d:%02d:%02d" % (h, m, sec) if h else "%d:%02d" % (m, sec)


def _gap(ms, lider):
    d = _seg(ms) - _seg(lider)  # con los segundos que se ven en las marcas
    return "+" + _mark(d * 1000) if d >= 1 else ""


def _nombre(full):
    full = re.sub(r"\s+", " ", full or "").strip()
    return " ".join(_cap(w) for w in full.split())


def _punto(nombre, dist, final):
    if final:
        return "Meta"
    if 21000 <= dist <= 21200:
        return "Media maratón (21,1 km)"
    return re.sub(r"(?i)^km\s*", "Km ", nombre).strip()


def _oficial(http, url, entry, fuera):
    """Llegados a meta según la clasificación en vivo oficial de la organización (p. ej.
    resultados.valenciaciudaddelrunning.com/live-results-api/maraton/): cuatro tablas de 100 (élite y popular,
    hombres y mujeres) con puesto, dorsal, «NOMBRE (país)», tiempo y último punto. Se juntan élite y popular de
    cada sexo y se ordenan por tiempo. Como cada tabla tiene solo 100, el puesto en la general solo se da hasta
    donde están todos (el tiempo del último de una tabla llena); los españoles de después salen sin puesto."""
    try:
        s = http.get(url, timeout=30).content.decode("utf-8", "replace")
    except Exception:
        return {}
    out = {}
    for div, sx in (("divelitemen", "M"), ("divopenmen", "M"), ("divelitewomen", "F"), ("divopenwomen", "F")):
        m = re.search(r'<div id="%s"[^>]*>(.*?)</table>' % div, s, re.S)
        if not m:
            continue
        filas = []
        for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1), re.S):
            c = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(c) >= 5:
                filas.append(c)
        d = out.setdefault(sx, {"rows": [], "corte": None})
        llegados = [_ms(c[3]) for c in filas if c[4].lower() == "finish" and _ms(c[3])]
        if len(filas) >= 100 and llegados:  # tabla llena: más allá de su último llegado puede faltar gente
            ult = max(llegados)
            d["corte"] = min(d["corte"], ult) if d["corte"] else ult
        for c in filas:
            if c[4].lower() != "finish":
                continue
            ms = _ms(c[3])
            nm = re.match(r"^(.*?)\s*\((\w{2,3})\)$", c[2])
            full, cc = (nm.group(1), nm.group(2)) if nm else (c[2], "")
            nombre = (entry.get(c[1]) or (None,))[0] or _nombre(full)
            if ms is None or fuera(nombre) or fuera(_nombre(full)):
                continue
            d["rows"].append((ms, nombre, IOC.get(cc.upper(), cc.upper())))
    res = {}
    for sx, d in out.items():
        rows = sorted(d["rows"], key=lambda x: x[0])
        if not rows:
            continue
        lider = rows[0][0]
        res[sx] = [{"pos": str(i + 1) if d["corte"] is None or ms <= d["corte"] else "", "name": n, "nat": nat,
                    "mark": _mark(ms), "note": _gap(ms, lider)} for i, (ms, n, nat) in enumerate(rows)]
    return res


def live(http, lv, at=None):
    """Directo de una carrera TRACX: {timeline, events, store} en el formato de live.json."""
    ev, race = lv["event"], lv["race"]
    s = _session()
    rd = _get(s, "%s/events/%s/races/%s" % (API, ev, race), include="timelines,waves,rankings")
    rd = rd.get("data", rd)
    # puntos de paso, en orden (sin la salida; los repetidos, una vez)
    puntos, vistos = [], set()
    for t in sorted(rd.get("timelines") or [], key=lambda t: t.get("distance_from_start") or 0):
        if t.get("type") == "start" or t["name"] in vistos:
            continue
        vistos.add(t["name"])
        puntos.append({"id": t["name"], "dist": t.get("distance_from_start") or 0, "final": t.get("type") == "finish"})
    if puntos and not any(p["final"] for p in puntos):
        puntos[-1]["final"] = True
    try:
        salida = min(dt.datetime.fromisoformat(w["start"].replace("Z", "+00:00")) for w in rd.get("waves") or [])
    except ValueError:
        salida = dt.datetime.fromisoformat(rd["start"].replace("Z", "+00:00"))
    salida_local = salida.astimezone(MADRID)
    entry = _entry_list(http, lv["entry_list"]) if lv.get("entry_list") else {}

    # atletas: todos los de las clasificaciones élite y los primeros de las populares
    atletas = {}
    for rk in rd.get("rankings") or []:
        elite = "lit" in rk["name"].lower()
        page, total_pages = 1, 1
        while page <= total_pages:
            d = _get(s, "%s/events/%s/rankings/%s/results" % (API, ev, rk["id"]), itemsPerPage=200 if elite else OPEN_TOP, page=page)
            total_pages = d["meta"]["pagination"]["total_pages"] if elite else 1
            for n, i in enumerate(d.get("items") or []):
                pid = (i.get("participant") or {}).get("id")
                orden = (page - 1) * 200 + n if elite else n
                vigilar = orden < (VIGILAR_ELITE if elite else VIGILAR_OPEN) or (i.get("country_code") or "").upper() == "ES" and (elite or n < 30)
                # tiempo de llegada que da la propia clasificación (todos los llegados de golpe, sin pedirlos uno a uno)
                rt = _llegada(i) if i.get("status") in ("finished", "after") else None
                if pid and pid in atletas:
                    atletas[pid]["vigilar"] = atletas[pid]["vigilar"] or vigilar
                    atletas[pid]["rt"] = atletas[pid].get("rt") or rt
                elif pid:
                    atletas.setdefault(pid, {"id": pid, "full": i.get("full_name"), "cc": i.get("country_code") or "",
                                             "sex": "M" if i.get("gender") == "male" else "F" if i.get("gender") == "female" else "",
                                             "bib": str(i.get("start_number") or ""), "status": i.get("status") or "",
                                             "vigilar": vigilar, "rt": rt, "fin_t": i.get("finish_time")})
            page += 1

    # pasos de cada atleta (los que ya han llegado a meta se guardan y no se vuelven a pedir)
    st = load_json(ESTADO, {}) or {}
    clave = "%s/%s" % (ev, race)
    cache = (st.get("splits") or {}).get(clave) or {}
    empezada = (at or dt.datetime.now(MADRID)) >= salida
    # se piden los que se vigilan (primeros y españoles) y, una vez, los demás que ya están en carrera;
    # quien ha llegado a meta (o se ha retirado) ya no se vuelve a pedir
    import time
    ahora = time.time()
    pendientes = [a for a in atletas.values() if empezada and not (cache.get(str(a["id"])) or {}).get("fin")]
    pedir = [a for a in pendientes if a["vigilar"]]
    resto = sorted((a for a in pendientes if not a["vigilar"] and a["status"] not in ("before", "")
                    and ahora - (cache.get(str(a["id"])) or {}).get("t", 0) > 900),
                   key=lambda a: (cache.get(str(a["id"])) or {}).get("t", 0))
    pedir += resto[:60]  # el resto, poco a poco: cada uno, como mucho cada 15 minutos

    def uno(a):
        try:
            d = _get(s, "%s/events/%s/participants/%s" % (API, ev, a["id"]), include="splits")
            return a["id"], d
        except Exception:
            return a["id"], None

    with ThreadPoolExecutor(4) as pool:
        for pid, d in pool.map(uno, pedir):
            if not d:
                continue
            pasos = {}
            for sp in d.get("splits") or []:
                if sp.get("passing") and sp["split_name"] not in pasos:
                    pasos[sp["split_name"]] = sp["passing"]
            fin = d.get("state") in ("finished", "after", "did_not_finish", "disqualified")
            cache[str(pid)] = {"p": pasos, "fin": fin, "start": d.get("start"), "t": ahora}
    st.setdefault("splits", {})[clave] = cache
    st["leido"] = iso_now()
    save_json(ESTADO, st, compact=True)

    def ficha(a):
        nombre, nat, liebre = entry.get(a["bib"], (None, None, False))
        nat = IOC.get(a["cc"].upper(), a["cc"].upper()) if a["cc"] else (nat or "")
        return (nombre or _nombre(a["full"])), nat, liebre

    # atletas que no son de la carrera a pie (p. ej. handbike): «excluir» en extra_links.json, por apellidos
    excluir = [set(strip_accents(x).lower().split()) for x in list(EXCLUIR) + list(lv.get("excluir") or [])]

    def fuera(nombre):
        t = set(strip_accents(nombre or "").lower().split())
        return any(x <= t for x in excluir)

    url_oficial = lv.get("oficial") or OFICIAL.get(str(ev))
    oficial = _oficial(http, url_oficial, entry, fuera) if url_oficial else {}
    timeline, store_rounds, ultimo = [], {}, None
    sexos = [("M", "General masculina", "Españoles"), ("F", "General femenina", "Españolas")]
    for p in puntos:
        grupos, hora = [], None
        filas_meta = {}
        for sx, tg, te in sexos:
            pasan = []
            for a in atletas.values():
                c = cache.get(str(a["id"]))
                if a["sex"] != sx:
                    continue
                if p["final"] and a.get("rt"):
                    ms, t0 = a["rt"], None  # meta: el tiempo de la clasificación de llegada
                elif c and p["id"] in c["p"]:
                    ms, t0 = c["p"][p["id"]], c.get("start")
                else:
                    continue
                nombre, nat, liebre = ficha(a)
                if liebre or fuera(nombre):
                    continue
                pasan.append((ms, nombre, nat, t0))
            pasan.sort(key=lambda x: x[0])
            if not pasan:
                continue
            lider = pasan[0][0]
            try:
                t0 = dt.datetime.fromisoformat(pasan[0][3].replace("Z", "+00:00")) if pasan[0][3] else salida
            except ValueError:
                t0 = salida
            h = (t0 + dt.timedelta(milliseconds=lider)).astimezone(MADRID).strftime("%H:%M")
            hora = min(hora, h) if hora else h
            gen = [{"pos": str(i + 1), "name": n, "nat": nat, "mark": _mark(ms), "note": _gap(ms, lider)}
                   for i, (ms, n, nat, _) in enumerate(pasan)]
            if p["final"] and oficial.get(sx):
                gen = oficial[sx]  # meta: la clasificación en vivo oficial de la organización
            esp = [dict(r, pos=str(j + 1), note="%sº de la general" % r["pos"] if r["pos"] else "")
                   for j, r in enumerate(x for x in gen if x["nat"] == "ESP")]
            gen = [r for r in gen if r["pos"]]
            grupos.append({"name": tg, "rows": gen[:TOP_GENERAL]})
            if esp:
                grupos.append({"name": te, "rows": esp[:TOP_ESP]})
            filas_meta[sx] = (gen, esp)
        est = (salida_local + dt.timedelta(seconds=p["dist"] * 0.175)).strftime("%H:%M")  # ~2:55/km
        timeline.append({"time": hora or est, "event": _punto(p["id"], p["dist"], p["final"]),
                         "round": "Clasificación provisional" if p["final"] else "Paso",
                         "state": "provisional" if grupos else ("en marcha" if empezada else "pendiente"),
                         "groups": grupos})
        if grupos:
            ultimo = timeline[-1]
        for sx, (gen, esp) in filas_meta.items():
            store_rounds.setdefault(sx, []).append((p, gen, esp))

    events = [{"name": "Maratón · %s" % ultimo["event"], "round": g["name"], "rows": g["rows"][:8]}
              for g in ultimo["groups"]] if ultimo else []
    out = {"timeline": timeline, "events": events}

    # a Resultados, en cuanto hay llegados a meta: la general, los españoles y cada paso
    if any(p["final"] for sx in store_rounds for p, _, _ in store_rounds[sx]):
        evs = []
        for sx, nombre in (("M", "Maratón Hombres"), ("F", "Maratón Mujeres")):
            rounds = []
            fin = [(g, e) for p, g, e in store_rounds.get(sx, []) if p["final"]]
            if not fin:
                continue
            gen, esp = fin[0]
            rows = gen[:GUARDAR] + [r for r in gen[GUARDAR:] if r["nat"] == "ESP"]
            rounds.append({"round": "Final", "final": True, "rows": [dict(r, note="") for r in rows]})
            rounds.append({"round": "Españoles" if sx == "M" else "Españolas", "final": False, "rows": esp})
            for p, g, e in store_rounds.get(sx, []):
                if not p["final"]:
                    rounds.append({"round": "Paso · " + _punto(p["id"], p["dist"], False), "final": False,
                                   "rows": g[:TOP_GENERAL] + [r for r in g[TOP_GENERAL:] if r["nat"] == "ESP"]})
            evs.append({"name": nombre, "sex": sx, "rounds": rounds})
        if evs:
            out["store"] = {"events": evs, "source": "Cronometraje oficial en directo (TRACX, app del maratón) · provisional",
                            "url": WEB % (ev, race)}
    return out
