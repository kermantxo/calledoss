"""Lista de inscritos en la web del organizador (competiciones de World Athletics fuera de España).

Se entra en la web oficial que da World Athletics, se buscan las páginas y PDF de inscritos
(«Elite field», «Start list», «Entries», «Teilnehmer», «Iscritti», «Engagés», «Deelnemers»...)
y se leen sus tablas (o líneas, en los PDF). La nacionalidad se reconoce como código (ESP), como
nombre del país en varios idiomas («Spain», «Spanje», «Espagne», «Spagna»...) o por la bandera
(imagen con alt/title/archivo «esp» o «es»). Sin IA: reglas fijas.

Devuelve filas {event, name, sex, nat, ...}: nat = 'ESP' para España, otro código si se reconoce
el país, '' si no. Así se sabe si la lista dice la nacionalidad (y si no, no se adivina).
"""
import io
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..common import clean
from ..names import COUNTRIES

LIST_WORDS = re.compile(
    r"elite[ -]?(field|athletes|runners|l[äa]ufer)|\bfield\b|start ?lists?|startlist|entry ?lists?|\bentries\b|"
    r"\bentrants\b|participants?|teilnehmer|startliste|meldeliste|melderliste|iscritti|partecipanti|startlist[ae]|"
    r"engag[ée]s|inscrits|deelnemers|deelnemerslijst|startlijst|inscritos|inscri[cç][õo]es|atletas|athletes|"
    r"favou?rites|line-?up|top runners", re.I)
SKIP = re.compile(r"results|ergebnisse|risultati|r[ée]sultats|uitslagen|resultados|archive|archiv|"
                  r"privacy|cookie|login|register|anmeld|iscriviti|inscription|shop|news|press|sponsor", re.I)

SPAIN = re.compile(r"^(esp|spain|espa[ñn]a|spanje|spanien|spagna|espagne|espanha|hiszpania|[šs]pan[ěe]lsko|"
                   r"spanyolorsz[áa]g|ispanija|испания|西班牙)$", re.I)
OTHER = re.compile(r"^(kenya|kenia|ethiopia|ethiopi[eë]|[äa]thiopien|etiopia|[ée]thiopie|uganda|ouganda|eritrea|"
                   r"morocco|maroc|marokko|marocco|marrocos|france|frankrijk|frankreich|francia|fran[çc]a|"
                   r"belgium|belgi[eë]|belgien|belgique|belgio|germany|duitsland|deutschland|allemagne|germania|"
                   r"italy|itali[eë]|italien|italie|italia|netherlands|nederland|niederlande|pays-bas|paesi bassi|"
                   r"portugal|portogallo|switzerland|zwitserland|schweiz|suisse|svizzera|austria|oostenrijk|"
                   r"[öo]sterreich|autriche|great britain|united kingdom|groot-brittanni[eë]|gro[ßs]britannien|"
                   r"grande-bretagne|gran bretagna|ireland|ierland|irland|irlande|irlanda|norway|noorwegen|"
                   r"norwegen|norv[èe]ge|norvegia|sweden|zweden|schweden|su[èe]de|svezia|usa|united states|"
                   r"verenigde staten|vereinigte staaten|[ée]tats-unis|stati uniti|japan|japon|giappone|china|"
                   r"poland|polen|pologne|polonia|denmark|denemarken|d[äa]nemark|danemark|danimarca|finland|"
                   r"finnland|finlande|finlandia|burundi|tanzania|tansania|tanzanie|bahrain|turkey|turkije|"
                   r"t[üu]rkei|turquie|turchia|israel|australia|australi[eë]|australien|australie|canada|"
                   r"kanada|south africa|zuid-afrika|s[üu]dafrika|afrique du sud|sudafrica)$", re.I)
NAME_HEAD = re.compile(r"^(name|naam|nom|nome|nombre|athlete|athl[èe]te|atleta|atleet|athlet|l[äa]ufer|"
                       r"runner|cognome|vorname|nachname|naam atleet)$", re.I)
EVENT = re.compile(r"\b(men|women|male|female|herren|damen|m[äa]nner|frauen|uomini|donne|hommes|femmes|"
                   r"heren|dames|mannen|vrouwen|masculin[oa]?|feminin[oa]?|elite|\d+\s?(m|km|k|mile)\b|"
                   r"marathon|maratona|cross|metres|meter)", re.I)
FEM = re.compile(r"\b(women|female|damen|frauen|donne|femmes|dames|vrouwen|femenin|feminin|ladies)\b", re.I)
MAS = re.compile(r"\b(men|male|herren|m[äa]nner|uomini|hommes|heren|mannen|masculin)\b", re.I)


def _nat(txt):
    t = clean(txt or "").strip(" .()[]")
    if not t:
        return ""
    if SPAIN.match(t):
        return "ESP"
    if re.fullmatch(r"[A-Z]{3}", t) and t in COUNTRIES:
        return t
    if OTHER.match(t):
        return "OTR"
    return ""


ESP_FLAG = "\U0001F1EA\U0001F1F8"  # 🇪🇸 (emoji: letras regionales E + S)
EMOJI_FLAG = re.compile("[\U0001F1E6-\U0001F1FF]{2}")
# nombres de archivo / clases / atributos que indican la bandera española
ESP_TOKEN = re.compile(r"(^|[^a-z])(es|esp|spain|espana|españa|spanish|spanje|spanien|espagne|spagna)([^a-z]|$)", re.I)


def _flag(cell):
    """Nacionalidad por la bandera: emoji 🇪🇸, <img alt/title="ESP|Spain">, archivo .../es.png, esp.svg,
    flag_spain.gif..., clases tipo «fi fi-es», «flag-icon-es», «flag flag-esp» y atributos data-country="ES"."""
    txt = cell.get_text("")
    if ESP_FLAG in txt:
        return "ESP"
    if EMOJI_FLAG.search(txt):
        return "OTR"
    for el in [cell] + cell.find_all(True):
        for v in (el.get("alt"), el.get("title"), el.get("aria-label"), el.get("data-country"), el.get("data-nat"),
                  el.get("data-flag"), el.get("data-code")):
            n = _nat(v)
            if n:
                return n
            if v and re.fullmatch(r"es", v.strip(), re.I):
                return "ESP"
        clases = el.get("class") or []
        for c in clases:
            m = re.fullmatch(r"(?:fi|flag|flag-icon|flags?|country|nat|fflag)[-_](\w{2,3})", c, re.I)
            if m:
                code = m.group(1).upper()
                return "ESP" if code in ("ES", "ESP") else ("OTR" if code not in ("SM", "LG", "MD", "XS", "4X3", "1X1") else "")
        if el.name == "img":
            src = (el.get("src") or el.get("data-src") or "").rsplit("/", 1)[-1]
            base = re.sub(r"\.(png|svg|gif|jpe?g|webp).*$", "", src, flags=re.I)
            if ESP_TOKEN.search(base) and len(base) <= 20:
                return "ESP"
            if re.fullmatch(r"[a-z]{2,3}", base, re.I):
                return "ESP" if base.upper() in ("ES", "ESP") else ("OTR" if base.upper() in COUNTRIES or len(base) == 2 else "")
    return ""


def _sex(section):
    return "F" if FEM.search(section or "") else "M" if MAS.search(section or "") else ""


def _es_nombre(t):
    t = clean(t or "")
    words = t.replace(",", " ").split()
    return 2 <= len(words) <= 6 and not re.search(r"\d", t) and sum(c.isalpha() for c in t) >= 5 and not _nat(t)


def from_html(html, url=""):
    soup = BeautifulSoup(html, "lxml")
    rows, section = [], ""
    for el in soup.find_all(["h1", "h2", "h3", "h4", "h5", "caption", "table"]):
        if el.name != "table":
            txt = clean(el.get_text(" "))
            if txt and len(txt) < 80 and EVENT.search(txt):
                section = txt
            continue
        name_col = None
        for tr in el.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            texts = [clean(c.get_text(" ")) for c in cells]
            if len(cells) == 1:  # fila-título dentro de la tabla («Men Long Cross»)
                if texts[0] and len(texts[0]) < 80 and EVENT.search(texts[0]):
                    section = texts[0]
                continue
            heads = [i for i, t in enumerate(texts) if NAME_HEAD.match(t or "")]
            if heads and all(c.name == "th" or len(t) < 25 for c, t in zip(cells, texts)):
                name_col = heads[0]
                continue
            nat = next((n for n in (_nat(t) for t in texts) if n), "") or next((n for n in (_flag(c) for c in cells) if n), "")
            name = texts[name_col] if name_col is not None and name_col < len(texts) else \
                next((t for t in texts if _es_nombre(t)), "")
            if not _es_nombre(name):
                continue
            rows.append({"event": section or "Carrera", "name": name, "sex": _sex(section), "nat": nat,
                         "club": "", "cat": "", "text": " ".join(texts)})
    if not rows:
        rows = _fichas(soup)
    return rows


def _fichas(soup):
    """Listas sin tabla: una ficha por atleta (<li>, <div>, <article>) con su nombre y su bandera o país.
    Se usa la ficha más pequeña que tiene bandera y un solo nombre (no el contenedor de varias)."""
    bloques = ["li", "div", "article", "p"]
    cand = {}
    for el in soup.find_all(bloques):
        if el.find_parent("table") or el.find_parent("nav") or el.find_parent("header"):
            continue
        nat = _flag(el) or next((n for n in (_nat(x) for x in el.stripped_strings) if n), "")
        if nat:
            cand[id(el)] = (el, nat)
    rows, section = [], ""
    for el in soup.find_all(["h1", "h2", "h3", "h4", "h5"] + bloques):
        if el.name.startswith("h") and len(el.name) == 2:
            txt = clean(el.get_text(" "))
            if txt and len(txt) < 80 and EVENT.search(txt):
                section = txt
            continue
        if id(el) not in cand:
            continue
        if any(id(d) in cand for d in el.find_all(bloques)):
            continue  # hay una ficha más pequeña dentro: se usa esa
        partes = [clean(x) for x in el.stripped_strings]
        nombres = [x for x in partes if _es_nombre(x)]
        if len(nombres) != 1 or len(" ".join(partes)) > 160:
            continue
        rows.append({"event": section or "Carrera", "name": nombres[0], "sex": _sex(section), "nat": cand[id(el)][1],
                     "club": "", "cat": "", "text": " ".join(partes)})
    return rows


def from_pdf(content):
    import pdfplumber
    rows, section = [], ""
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages[:40]:
            for line in (page.extract_text() or "").split("\n"):
                line = clean(line)
                toks = line.split()
                idx = next((i for i, w in enumerate(toks) if _nat(w) in ("ESP",) or (re.fullmatch(r"[A-Z]{3}", w) and w in COUNTRIES)), None)
                if idx is None:
                    if line and len(line) < 70 and EVENT.search(line) and not re.search(r"\d{1,2}:\d{2}", line):
                        section = line
                    continue
                # el nombre: las palabras con letras justo antes del código (sin dorsal ni fecha)
                before = [w for w in toks[:idx] if re.fullmatch(r"[^\W\d_][\w'’.-]*", w)]
                name = " ".join(before[-5:])
                if not _es_nombre(name):
                    continue
                rows.append({"event": section or "Carrera", "name": name, "sex": _sex(section),
                             "nat": "ESP" if _nat(toks[idx]) == "ESP" else toks[idx], "club": "", "cat": "", "text": line})
    return rows


def find(http, web, max_pages=6):
    """Busca la lista de inscritos desde la web oficial. Devuelve (filas, url) o ([], None)."""
    if not web or not re.match(r"https?://", web):
        return [], None
    seen, cola, pdfs = set(), [web], []
    dominio = urlparse(web).netloc.replace("www.", "")
    mejor = ([], None)
    for _ in range(max_pages):
        if not cola:
            break
        url = cola.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            r = http.get(url, timeout=30, retries=0)
        except Exception:
            continue
        ctype = r.headers.get("content-type") or ""
        if "pdf" in ctype or r.content[:5] == b"%PDF-":
            pdfs.append((url, r.content))
            continue
        if "html" not in ctype:
            continue
        if True:  # la propia página o la de la lista
            filas = from_html(r.text, url)
            if sum(1 for f in filas if f["nat"]) >= 3 and len(filas) > len(mejor[0]):
                mejor = (filas, url)
        for a in BeautifulSoup(r.text, "lxml").find_all("a", href=True):
            h = urljoin(r.url, a["href"].strip()).split("#")[0]
            txt = clean(a.get_text(" ")) + " " + (a.get("title") or "")
            if not LIST_WORDS.search(txt + " " + h.rsplit("/", 1)[-1]) or SKIP.search(txt):
                continue
            if h.lower().split("?")[0].endswith(".pdf"):
                if h not in seen and len(pdfs) < 4:
                    try:
                        seen.add(h)
                        pdfs.append((h, http.get(h, timeout=60, retries=0).content))
                    except Exception:
                        pass
            elif urlparse(h).netloc.replace("www.", "") == dominio and h not in seen and len(cola) < 10:
                cola.append(h)
    if mejor[0]:
        return mejor
    for url, content in pdfs:
        try:
            filas = from_pdf(content)
        except Exception:
            continue
        if sum(1 for f in filas if f["nat"]) >= 3:
            return filas, url
    return [], None
