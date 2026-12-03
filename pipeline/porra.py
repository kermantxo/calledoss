"""PORRA VALENCIA (Maratón Valencia 2026): datos para la página /porra y para la hoja de Google.

Escribe porra_valencia.json en la rama datos con:
  - los atletas españoles de la entry list oficial (valenciaciudaddelrunning.com), hombres y mujeres,
    con el nombre tal cual lo escribe la organización y sin las liebres;
  - cuando hay resultados oficiales guardados en la web (results/<id>.json, World Athletics u otra
    fuente oficial con nacionalidad), los tres primeros españoles de cada categoría.

Si la entry list no se puede leer, se conserva la última lista buena y se marca el fallo (nunca se
inventa nada). Si los resultados no traen la nacionalidad o no hay tres españoles, quedan «pendientes».
La hoja de Google (Apps Script) lee este archivo para calcular los puntos.
"""
import html
import re

from .common import iso_now, load_json, save_json, strip_accents

ARCHIVO = "porra_valencia.json"
CAL_ID = "rfea-2026-12-06-maraton-valencia-trinidad-alfonso-zurich"
ENTRY_URL = "https://www.valenciaciudaddelrunning.com/listado-atletas-entry-list-del-maraton-valencia-2026/"
BASE = {
    "carrera": "Maratón Valencia Trinidad Alfonso Zurich 2026",
    "fecha": "2026-12-06",
    "salida": "08:15",
    "cierre": "2026-12-06T08:00:00+01:00",
}
# Liebres: «PACER» en el nombre de dorsal, o en la marca «GROUP 1», «2º grupo», «L. Personal»
LIEBRE = re.compile(r"grupo|group|personal|pacer", re.I)


def _celdas(tr):
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]


def leer_entry_list(http):
    """{'masculino': [...], 'femenino': [...]} con los españoles de cada tabla (hombres primero)."""
    s = http.get(ENTRY_URL).text
    partes = re.split(r"<h2[^>]*>", s)
    out = {}
    for p in partes:
        titulo = strip_accents(html.unescape(re.sub(r"<[^>]+>", "", p.split("</h2>")[0]))).lower()
        sexo = "masculino" if "elite hombres" in titulo else "femenino" if "elite mujeres" in titulo else None
        tabla = re.search(r"<table.*?</table>", p, re.S)
        if not sexo or not tabla:
            continue
        lista = []
        for tr in re.findall(r"<tr.*?</tr>", tabla.group(0), re.S):
            c = _celdas(tr)
            if len(c) < 5 or c[3] != "ESP" or not c[2]:
                continue
            if c[1].upper() == "PACER" or LIEBRE.search(c[4]):
                continue
            nombre = re.sub(r"\s+", " ", c[2])
            if nombre not in [a["nombre"] for a in lista]:
                lista.append({"nombre": nombre, "dorsal": c[0], "marca": c[4]})
        out[sexo] = lista
    if len(out.get("masculino", [])) < 3 or len(out.get("femenino", [])) < 3:
        raise RuntimeError("La entry list del Maratón de Valencia ha cambiado: no salen 3 españoles por sexo")
    return out


def _tokens(nombre):
    return set(re.sub(r"[^a-z ]", " ", strip_accents(nombre).lower()).split())


def _de_la_lista(nombre, lista):
    """El nombre de la entry list que corresponde al de la clasificación (o None si no está)."""
    t = _tokens(nombre)
    for a in lista:
        u = _tokens(a["nombre"])
        if len(t & u) >= 2 and (t <= u or u <= t):
            return a["nombre"]
    return None


def podio_espanol(lista_entry):
    """Tres primeros españoles de cada sexo según los resultados oficiales guardados, o None."""
    res = load_json("results/%s.json" % CAL_ID, None)
    if not res:
        return None
    podio = {}
    for e in res.get("events", []):
        nombre_ev = strip_accents(e.get("name", "")).lower()
        if "marat" not in nombre_ev or "medio" in nombre_ev or "media" in nombre_ev:
            continue
        sexo = {"M": "masculino", "F": "femenino"}.get(e.get("sex"))
        if not sexo:
            continue
        for rnd in e.get("rounds", []):
            r = strip_accents(rnd.get("round", "")).lower()
            if "provisional" in r or "espan" in r or "categ" in r:
                continue
            filas = [f for f in rnd.get("rows", []) if str(f.get("pos", "")).isdigit()]
            # sin nacionalidad en (casi) todas las filas no se puede saber quién es español
            if not filas or sum(1 for f in filas if f.get("nat")) < len(filas) * 0.9:
                continue
            esp = sorted((f for f in filas if f.get("nat") == "ESP"), key=lambda f: int(f["pos"]))[:3]
            if len(esp) == 3:
                podio[sexo] = [{"puesto": i + 1, "pos_general": int(f["pos"]), "nombre": f["name"],
                                "nombre_lista": _de_la_lista(f["name"], lista_entry.get(sexo, [])),
                                "marca": f.get("mark", "")} for i, f in enumerate(esp)]
                break
    if "masculino" not in podio or "femenino" not in podio:
        return None
    return {"estado": "oficial", "fuente": res.get("source", ""), "url": res.get("url", ""),
            "leido": iso_now(), **podio}


def run(http, health=None):
    prev = load_json(ARCHIVO, {}) or {}
    data = dict(BASE)
    entry = dict(prev.get("entry_list") or {})
    try:
        lista = leer_entry_list(http)
        entry = {"ok": True, "url": ENTRY_URL, "leida": iso_now(), **lista}
    except Exception as e:  # se queda la última lista buena, avisando del fallo
        entry.update({"ok": False, "url": ENTRY_URL, "error": "No se ha podido leer la entry list oficial (%s)" % e})
        if health:
            health.note("porra", "warning", entry["error"])
    data["entry_list"] = entry
    data["resultados"] = podio_espanol(entry) if entry.get("masculino") else None
    data["actualizado"] = iso_now()
    save_json(ARCHIVO, data)
    n = len(entry.get("masculino", [])) + len(entry.get("femenino", []))
    print("porra Valencia: %d españoles en la entry list; resultados %s" % (n, "sí" if data["resultados"] else "pendientes"))
    return n
