"""World Athletics al completo (fuera de España), en tres ficheros de la rama datos:

* wa_calendario.json — TODAS las competiciones de su calendario oficial que se celebran fuera de
  España, desde hace unos días hasta dentro de ~13 meses. Se rehace entera cada día: lo que
  World Athletics añade, cambia de fecha o quita (cancelada) se ve en la web al día siguiente.
  La web las enseña en Calendario → Localidad «Internacional» (o Calendario «World Athletics»),
  sin repetir las que ya están en el calendario de siempre.
* wa_resultados.json — las competiciones ya disputadas este año con resultados publicados en
  World Athletics, cada una con sus españoles (nacionalidad ESP) o vacía si no compitió ninguno.
  Los resultados se leen poco a poco (tope por pasada) y se guardan en state/wa_results.json.
* espanoles_hoy.json — españoles que compiten hoy en competiciones de fuera de España: solo los
  que salen en los datos oficiales del día en World Athletics (prueba y ronda). Si una competición
  de hoy aún no tiene nada publicado, va a «pendientes» (sin inventar nombres).
"""
import datetime as dt
import re

from .common import iso_now, load_json, save_json, today
from .sources import worldathletics as W

CAL_FILE = "wa_calendario.json"
RES_FILE = "wa_resultados.json"
HOY_FILE = "espanoles_hoy.json"
STATE = "state/wa_results.json"

CANCELADA = re.compile(r"\b(cancel+ed|cancelad[ao]|annul+ed|postponed|aplazad[ao])\b", re.I)


def _fuera(doc):
    return ((doc.get("Venue") or {}).get("CountryCode") or "") != "ESP"


def _base(doc):
    """Lo mínimo para la web (claves cortas: el fichero tiene miles de competiciones)."""
    x = {"i": int(doc["Id"]), "n": (doc.get("Name") or "").strip(), "d": doc.get("ISOStartDate"),
         "p": ((doc.get("Venue") or {}).get("DisplayName") or "").strip()}
    if doc.get("ISOEndDate") and doc["ISOEndDate"] != doc.get("ISOStartDate"):
        x["e"] = doc["ISOEndDate"]
    if doc.get("WebsiteUrl"):
        x["w"] = doc["WebsiteUrl"]
    if any("diamond league" in (g.get("Name") or "").lower() for g in doc.get("CompetitionGroups") or []):
        x["g"] = "DL"  # para no repetirla con las reuniones de la Diamond League ya puestas a mano
    if CANCELADA.search(x["n"]):
        x["x"] = 1  # World Athletics la marca como cancelada / aplazada en el nombre
    return x


# ------------------------------------------------------------------ calendario completo

def calendario(http, health=None):
    t = today()
    docs = W.competitions(http, "custom", t.isoformat(), (t + dt.timedelta(days=400)).isoformat())
    items = sorted((_base(x) for x in docs if _fuera(x) and x.get("ISOStartDate")),
                   key=lambda x: (x["d"], x["n"]))
    antes = (load_json(CAL_FILE, {}) or {}).get("items") or []
    if antes and len(items) < len(antes) * 0.6:  # respuesta a medias: mejor lo de ayer
        raise RuntimeError("World Athletics dio solo %d competiciones (ayer %d)" % (len(items), len(antes)))
    save_json(CAL_FILE, {"generated": iso_now(), "source": "World Athletics", "count": len(items), "items": items},
              compact=True)
    return len(items)


# ------------------------------------------------------------------ resultados con españoles

def _nombre(r):
    """En relevos World Athletics da el país («Spain»), no los componentes."""
    return "Relevo de España" if r["name"].lower() in ("spain", "españa", "esp") else r["name"]


def _espanoles(http, cid):
    """Españoles de todos los días de una competición: ([{n, ev, r, pos, m, d}], filas totales)."""
    first = W.view(http, cid, 1)
    if not first:
        return [], 0, 1
    days = first.get("dayOptions") or [{"value": "1", "label": ""}]
    out, total, calls = [], 0, 1
    for dd in days:
        v = first if str(dd.get("value")) == "1" else W.view(http, cid, dd["value"])
        if str(dd.get("value")) != "1":
            calls += 1
        fecha = W.day_date(dd.get("label"))
        for ev, rnd, _, rows in W.races(v or {}):
            total += len(rows)
            for r in rows:
                if r["nat"] != "ESP":
                    continue
                x = {"n": _nombre(r), "ev": ev, "r": rnd, "pos": r["pos"], "m": r["mark"]}
                if fecha:
                    x["d"] = fecha
                if x not in out:
                    out.append(x)
    return out, total, calls


def resultados(http, health=None, budget=150):
    t = today()
    docs = [x for x in W.competitions(http, "results", t.replace(month=1, day=1).isoformat(), t.isoformat())
            if _fuera(x) and x.get("HasResults")]
    state = load_json(STATE, {}) or {}
    ahora = dt.datetime.now()

    def toca(doc):
        st = state.get(str(doc["Id"]))
        if not st:
            return True
        end = doc.get("ISOEndDate") or doc.get("ISOStartDate") or ""
        if end >= (t - dt.timedelta(days=3)).isoformat():  # recién acabada: se revisa cada 3 horas
            return st.get("at", "") < (ahora - dt.timedelta(hours=3)).isoformat(timespec="seconds")
        return False

    pend = sorted((x for x in docs if toca(x)), key=lambda x: x.get("ISOEndDate") or "", reverse=True)
    hechas = errores = 0
    for doc in pend:
        if budget <= 0:
            break
        try:
            esp, total, calls = _espanoles(http, doc["Id"])
        except Exception as e:
            errores += 1
            budget -= 1
            if health is not None and errores <= 3:
                health.note("wa_resultados", "warning", "%s: %s" % (doc.get("Name"), str(e)[:80]))
            if errores >= 15:
                break
            continue
        budget -= calls
        state[str(doc["Id"])] = {"at": ahora.isoformat(timespec="seconds"), "rows": total, "esp": esp}
        hechas += 1
    save_json(STATE, state, compact=True)

    items = []
    for doc in docs:
        x = _base(doc)
        x.pop("w", None)  # en Resultados basta el enlace a World Athletics (el fichero es grande)
        st = state.get(str(doc["Id"]))
        if st is None:
            x["s"] = "p"      # aún no revisada (la primera vez se recorre todo el año poco a poco)
        elif not st.get("rows"):
            x["s"] = "v"      # WA dice que tiene resultados pero no trae ninguna fila
        else:
            x["esp"] = st.get("esp") or []
        items.append(x)
    items.sort(key=lambda x: (x["d"], x["n"]))
    save_json(RES_FILE, {"generated": iso_now(), "source": "World Athletics", "count": len(items),
                         "revisadas": sum(1 for x in items if "esp" in x), "items": items}, compact=True)
    return hechas


# ------------------------------------------------------------------ españoles que compiten hoy

def hoy_toca(minutos=15):
    """¿Toca rehacer espanoles_hoy.json? (desde el directo: como mucho cada 15 minutos)."""
    d = load_json(HOY_FILE, {}) or {}
    if d.get("date") != today().isoformat() or not d.get("generated"):
        return True
    gen = dt.datetime.fromisoformat(d["generated"])
    return dt.datetime.now(gen.tzinfo) - gen >= dt.timedelta(minutes=minutos)


def espanoles_hoy(http, health=None, hoy=None, docs=None, guardar=True):
    """hoy/docs/guardar solo para pruebas (p. ej. repetir un día ya pasado de un campeonato)."""
    t = today()
    hoy = hoy or t.isoformat()
    if docs is None:
        docs = W.competitions(http, "custom", hoy, hoy)  # las que se disputan hoy (y las empezadas estos días)
    docs = [x for x in docs
            if _fuera(x) and (x.get("ISOStartDate") or "") <= hoy <= (x.get("ISOEndDate") or x.get("ISOStartDate") or "")
            and not CANCELADA.search(x.get("Name") or "")]
    con, pendientes, sin = [], [], 0
    for doc in docs:
        base = _base(doc)
        try:
            v = W.view(http, doc["Id"], 1)
            if v:
                dia = next((d for d in v.get("dayOptions") or [] if W.day_date(d.get("label")) == hoy), None)
                if dia is None:
                    v = None  # hay días publicados, pero no el de hoy
                elif str(dia.get("value")) != "1":
                    v = W.view(http, doc["Id"], dia["value"])
        except Exception as e:
            if health is not None:
                health.note("espanoles_hoy", "warning", "%s: %s" % (doc.get("Name"), str(e)[:80]))
            v = None
        filas = list(W.races(v or {}))
        if not any(rows for _, _, _, rows in filas):
            pendientes.append(base)  # nada oficial publicado todavía para hoy
            continue
        atletas = {}
        for ev, rnd, _, rows in filas:
            for r in rows:
                if r["nat"] == "ESP":
                    pr = atletas.setdefault(_nombre(r), [])
                    if {"ev": ev, "r": rnd} not in pr:
                        pr.append({"ev": ev, "r": rnd})
        if atletas:
            base["atletas"] = [{"n": n, "pruebas": p} for n, p in atletas.items()]
            con.append(base)
        else:
            sin += 1  # ya hay datos oficiales de hoy y ningún español en ellos
    out = {"generated": iso_now(), "date": hoy, "source": "World Athletics",
           "competiciones": con, "pendientes": pendientes, "sin_espanoles": sin}
    if not guardar:
        return out
    save_json(HOY_FILE, out, compact=True)
    return sum(len(x["atletas"]) for x in con)
