"""Punto de entrada de las tareas programadas.

    python -m pipeline.run daily     # calendario + destacados + resultados + plan de directo (1 vez al día)
    python -m pipeline.run results   # solo chequeo de resultados (varias veces al día)
    python -m pipeline.run plan      # recalcula el plan de hoy (tras añadir algo en el panel)
    python -m pipeline.run live      # una comprobación de directo (cada 2-5 min; sale en 1 s si no toca)
    python -m pipeline.run backfill  # carga histórica de podios de 2026 (reanudable)
    python -m pipeline.run revisar   # revisa nombres y sexo de todos los podios guardados
    python -m pipeline.run ranking   # ranking español del año (RFEA), aire libre y pista cubierta
    python -m pipeline.run podcast   # último programa del pódcast (también va en daily y results)
"""
import os
import sys
import time

from . import backfill, calendar_build, highlights, live, podcast, porra, previas, ranking, results, static_pages, wa_mundo
from .common import Health, Http, load_json, save_json, iso_now


def _items():
    return (load_json("calendar.json", {}) or {}).get("items", [])


def daily():
    h, health = Http(), Health()
    items = calendar_build.build(h, health)
    health.run("destacados", "Atletas destacados (listas de salida)", highlights.compute, h, items, health, expect_min=0)
    calendar_build.save(items)
    health.run("results", "Resultados (todas las fuentes)", results.sweep, h, items, health, deep=True, expect_min=0)
    health.run("previas", "Previas (listas de inscritos)", previas.run, h, health, items, expect_min=0)
    health.run("ranking", "Ranking RFEA (aire libre y pista cubierta)", ranking.run, h, health, expect_min=20)
    health.run("podcast", "Pódcast (último programa en Spotify)", podcast.run, h, health)
    health.run("porra", "Porra Valencia (entry list y podio español)", porra.run, h, health, expect_min=0)
    _wa_mundo(h, health, budget=400)
    live.plan(items)
    health.save()


def _wa_mundo(h, health, budget):
    """World Athletics fuera de España: calendario completo, resultados con españoles y españoles de hoy."""
    health.run("wa_mundo_cal", "World Athletics · calendario completo", wa_mundo.calendario, h, health, expect_min=500)
    health.run("wa_resultados", "World Athletics · resultados con españoles", wa_mundo.resultados, h, health,
               budget=budget, expect_min=0)
    health.run("espanoles_hoy", "World Athletics · españoles que compiten hoy", wa_mundo.espanoles_hoy, h, health,
               expect_min=0)


def ranking_only():
    h, health = Http(), Health()
    health.run("ranking", "Ranking RFEA (aire libre y pista cubierta)", ranking.run, h, health, expect_min=20)
    health.save()


def results_only():
    h, health = Http(), Health()
    items = _items()
    health.run("results", "Resultados (todas las fuentes)", results.sweep, h, items, health, expect_min=0)
    _wa_mundo(h, health, budget=120)
    health.run("podcast", "Pódcast (último programa en Spotify)", podcast.run, h, health)
    health.run("porra", "Porra Valencia (entry list y podio español)", porra.run, h, health, expect_min=0)
    health.save()


def previas_only():
    h, health = Http(), Health()
    health.run("rfealive", "RFEA Live · horarios", calendar_build.refresh_times, h, health, expect_min=0)
    live.plan(_items())  # con el horario nuevo, el directo sabe cuándo empezar
    items = _items()
    calendar_build.add_extra_links(items)  # enlaces añadidos a mano (pipeline/extra_links.json), p. ej. un PDF de inscritos
    health.run("previas", "Previas (listas de inscritos)", previas.run, h, health, items, expect_min=0)
    health.run("porra", "Porra Valencia (entry list y podio español)", porra.run, h, health, expect_min=0)
    health.save()


def plan_only():
    """Mezcla lo añadido a mano con el calendario ya descargado y rehace el plan (sin scrapear)."""
    health = Health()
    # fuera solo lo que venía únicamente del panel (se vuelve a leer de manual.json); lo fusionado con otra fuente se queda
    items = [x for x in _items() if x.get("sources") != ["Manual"]]
    items = calendar_build.merge([items, calendar_build.manual_items()])  # mismo orden que el diario
    calendar_build.add_extra_links(items)  # horarios y enlaces puestos a mano (pipeline/extra_links.json)
    calendar_build.save(items)
    live.plan(items)
    health.save()


def backfill_run():
    h, health = Http(), Health()
    stats = health.run("backfill", "Carga histórica de resultados 2026", backfill.run, h, health, _items(), expect_min=0)
    health.save()
    print("carga histórica:", stats)
    with open(os.path.join(os.environ.get("DATA_DIR", "data"), "..", "backfill_remaining.txt"), "w") as f:
        f.write(str((stats or {}).get("remaining", 0)))


def revisar():
    """Pasa la revisión automática (nombres + sexo de cada podio) por TODOS los resultados guardados."""
    import glob, os
    from .common import DATA_DIR
    from . import results as R
    cal = {x["id"]: x for x in _items()}
    idx = {x["id"]: x for x in R._index()["items"]}
    n = dropped = 0
    for f in sorted(glob.glob(os.path.join(DATA_DIR, "results", "*.json"))):
        base = os.path.basename(f)[:-5]
        if base in ("index", "sin_resultados", "revision"):
            continue
        res = load_json("results/%s.json" % base, {}) or {}
        meta = idx.get(base, {})
        item = cal.get(meta.get("cal_id") or base) or {"id": base, "name": res.get("name", ""), "date": res.get("date", ""),
                                                          "place": res.get("place", ""), "intl": False}
        if item["id"] != base:
            item = dict(item, id=base)
        before = sum(len(e.get("rounds") or [e]) for e in res.get("events", []))
        rid = R.store(item, res, res.get("source") or meta.get("source", ""), res.get("url") or meta.get("url"))
        if rid is None:
            R.unstore(base)
        after = sum(len(e.get("rounds") or [e]) for e in (load_json("results/%s.json" % base, {}) or {}).get("events", []))
        dropped += max(0, before - after)
        n += 1
    print("revisadas %d competiciones; %d podios retirados por no cuadrar" % (n, dropped))


def podcast_only():
    h, health = Http(), Health()
    health.run("podcast", "Pódcast (último programa en Spotify)", podcast.run, h, health)
    health.save()


def porra_only():
    h, health = Http(), Health()
    health.run("porra", "Porra Valencia (entry list y podio español)", porra.run, h, health, expect_min=0)
    health.save()


def paginas():
    """Páginas de resultados para Google (una por competición) y sitemap.xml."""
    print("páginas de resultados:", static_pages.run())


def live_tick():
    h, health = Http(min_delay=0.3), Health()
    n = live.tick(h, health)
    if wa_mundo.hoy_toca():  # En directo: españoles de hoy en competiciones de World Athletics
        health.run("espanoles_hoy", "World Athletics · españoles que compiten hoy", wa_mundo.espanoles_hoy, h, health,
                   expect_min=0)
        n = n or 1
    if n:
        health.save()
    print("directo: %d citas consultadas" % n)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "daily"
    t = time.time()
    {"daily": daily, "results": results_only, "plan": plan_only, "live": live_tick, "backfill": backfill_run,
     "revisar": revisar, "previas": previas_only, "ranking": ranking_only, "paginas": paginas, "podcast": podcast_only, "porra": porra_only}[mode]()
    print("%s terminado en %.0f s" % (mode, time.time() - t))
