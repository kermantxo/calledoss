// Calledoss · Worker de Cloudflare (capa gratuita)
//
// 1. API del panel privado (con clave):
//    POST   /api/login           comprueba la clave
//    GET    /api/state           competiciones añadidas a mano + estado de las fuentes + plan de hoy
//    POST   /api/manual          añade una competición al calendario
//    DELETE /api/manual?id=...   la quita
//    Los cambios se guardan en data/manual.json de la rama "datos" del repositorio y se lanza
//    la tarea "plan" para que aparezcan en el calendario (y en el directo si es hoy).
// 2. Datos para la web casi al momento: GET /data/<archivo>.json lee la rama "datos" por la API de GitHub
//    (sin el retraso de hasta 5 minutos de raw.githubusercontent.com) y guarda copia solo 20 segundos.
// 3. Disparador de directo (cron cada 3 min): si live_plan.json dice que hay una ventana de
//    directo activa, lanza el workflow "Directo" de GitHub. Si no, no hace nada.
//
// 4. Contador de clics de los banners de patrocinadores: GET /ir/<marca>?c=<competición> suma un clic
//    (KV «CLICS», clave marca|día|competición) y lleva a la web de la marca con ?utm_source=calledoss.
//    (Las claves «porra:…» del mismo almacén son de la Porra Vallecana: ver más abajo.)
//    Las marcas y sus webs salen de https://calledoss.com/patrocinios.json. GET /api/clics (con clave) da los totales.
//
// Secretos (wrangler secret put ...): PANEL_PASSWORD, GITHUB_TOKEN
// Variables (wrangler.toml): REPO, DATA_BRANCH, ALLOWED_ORIGINS

const GH = "https://api.github.com";

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, env);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });

    const url = new URL(request.url);
    try {
      if (url.pathname.startsWith("/data/") && request.method === "GET") {
        return await dataFile(url, env, ctx);
      }
      if (url.pathname.startsWith("/ir/") && request.method === "GET") {
        return await irPatrocinador(url, env, ctx, request);
      }
      if (url.pathname === "/salida/rfea" && request.method === "POST") {
        return contarSalida("rfea", url, env, ctx, request);
      }
      if (url.pathname === "/porra/vallecana") {
        if (request.method === "POST") return await porraEnviar(request, env, cors);
        if (request.method === "GET") return await porraLista(env, cors);
      }
      if (!url.pathname.startsWith("/api/")) {
        return json({ ok: true, service: "calledoss-panel" }, 200, cors);
      }
      if (!(await authorized(request, env))) {
        await sleep(800); // frena intentos de adivinar la clave
        return json({ ok: false, error: "Clave incorrecta" }, 401, cors);
      }
      if (url.pathname === "/api/clics" && request.method === "GET") {
        return json({ ok: true, clics: await clicsTodos(env) }, 200, cors);
      }
      if (url.pathname === "/api/login" && request.method === "POST") {
        return json({ ok: true }, 200, cors);
      }
      if (url.pathname === "/api/state" && request.method === "GET") {
        const [manual, status, plan, missing] = await Promise.all([
          readFile(env, "manual.json"),
          readFile(env, "status.json"),
          readFile(env, "live_plan.json"),
          readFile(env, "results/sin_resultados.json").catch(() => ({ data: null })),
        ]);
        const revision = await readFile(env, "results/revision.json").catch(() => ({ data: null }));
        return json({ ok: true, manual: manual.data || { items: [] }, status: status.data || {}, plan: plan.data || {},
                      missing: missing.data || { items: [] }, revision: revision.data || { items: {} } }, 200, cors);
      }
      if (url.pathname === "/api/manual" && request.method === "POST") {
        const body = await request.json().catch(() => ({}));
        const item = validate(body);
        if (item.error) return json({ ok: false, error: item.error }, 400, cors);
        const file = await readFile(env, "manual.json");
        const data = file.data || { items: [] };
        data.items = (data.items || []).filter((x) => x.id !== item.id);
        data.items.push(item);
        data.items.sort((a, b) => (a.date + a.name).localeCompare(b.date + b.name));
        await writeFile(env, "manual.json", data, file.sha, `panel: añadir ${item.name}`);
        await dispatch(env, "datos.yml", { mode: "plan" });
        return json({ ok: true, item }, 200, cors);
      }
      if (url.pathname === "/api/manual" && request.method === "DELETE") {
        const id = url.searchParams.get("id");
        const file = await readFile(env, "manual.json");
        const data = file.data || { items: [] };
        const before = (data.items || []).length;
        data.items = (data.items || []).filter((x) => x.id !== id);
        if (data.items.length === before) return json({ ok: false, error: "No existe" }, 404, cors);
        await writeFile(env, "manual.json", data, file.sha, `panel: quitar ${id}`);
        await dispatch(env, "datos.yml", { mode: "plan" });
        return json({ ok: true }, 200, cors);
      }
      return json({ ok: false, error: "Ruta no encontrada" }, 404, cors);
    } catch (e) {
      return json({ ok: false, error: String(e.message || e) }, 500, cors);
    }
  },

  // Cron: disparador del modo En Directo
  async scheduled(event, env, ctx) {
    const plan = (await readFile(env, "live_plan.json")).data;
    if (!plan || !plan.windows) return;
    const now = Date.now();
    const active = plan.windows.some(
      (w) => w.poll && Date.parse(w.start) <= now && now <= Date.parse(w.end) + 20 * 60 * 1000
    );
    if (active) await dispatch(env, "directo.yml");
  },
};

// ------------------------------------------------------------------ datos para la web

const DATA_TTL = 20; // segundos que se guarda cada archivo en la caché de Cloudflare

async function dataFile(url, env, ctx) {
  const name = url.pathname.slice("/data/".length);
  const headers = { "Access-Control-Allow-Origin": "*", "Content-Type": "application/json; charset=utf-8",
                    "Cache-Control": `public, max-age=${DATA_TTL}` };
  if (!/^[a-z0-9_/-]+\.json$/i.test(name) || name.includes("..")) {
    return new Response(JSON.stringify({ error: "archivo no válido" }), { status: 400, headers });
  }
  const cache = caches.default;
  const key = new Request(`https://calledoss-data.cache/${name}`);
  const hit = await cache.match(key);
  if (hit) return new Response(hit.body, { status: 200, headers });
  const r = await fetch(`${GH}/repos/${env.REPO}/contents/${name}?ref=${env.DATA_BRANCH}`, {
    headers: { ...ghHeaders(env), Accept: "application/vnd.github.raw" },
  });
  if (!r.ok) return new Response(JSON.stringify({ error: `GitHub ${r.status}` }), { status: r.status === 404 ? 404 : 502, headers });
  const body = await r.text();
  ctx.waitUntil(cache.put(key, new Response(body, { headers })));
  return new Response(body, { status: 200, headers });
}

// ------------------------------------------------------------------ validación

function madridToday() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(new Date());
}

function validate(b) {
  const clean = (s, n = 160) => String(s || "").replace(/\s+/g, " ").trim().slice(0, n);
  const name = clean(b.name);
  const date = clean(b.date, 10);
  const place = clean(b.place, 100);
  const time = clean(b.time, 5);
  const timeEnd = clean(b.time_end, 5);
  const url = clean(b.url, 500);
  const type = clean(b.type, 40);
  if (!name) return { error: "Falta el nombre" };
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return { error: "Fecha no válida" };
  if (date < madridToday()) return { error: "La fecha ya ha pasado: solo se pueden añadir competiciones de hoy en adelante" };
  if (!place) return { error: "Falta el lugar" };
  if (time && !/^\d{2}:\d{2}$/.test(time)) return { error: "Hora de inicio no válida (usa HH:MM)" };
  if (timeEnd && !/^\d{2}:\d{2}$/.test(timeEnd)) return { error: "Hora de fin no válida (usa HH:MM)" };
  if (url && !/^https?:\/\//i.test(url)) return { error: "El enlace debe empezar por http:// o https://" };
  const slug = name.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);
  return {
    id: `manual-${date}-${slug}`,
    name, date, place, time: time || null, time_end: timeEnd || null, url: url || null,
    type: type || "Otras", added: new Date().toISOString(),
  };
}

// ------------------------------------------------------------------ GitHub

function ghHeaders(env) {
  return {
    Authorization: `Bearer ${env.GITHUB_TOKEN}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "calledoss-panel",
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

async function readFile(env, path) {
  const r = await fetch(`${GH}/repos/${env.REPO}/contents/${path}?ref=${env.DATA_BRANCH}`, { headers: ghHeaders(env) });
  if (r.status === 404) return { data: null, sha: null };
  if (!r.ok) throw new Error(`GitHub ${r.status} leyendo ${path}`);
  const j = await r.json();
  let text;
  if (j.content) {
    text = new TextDecoder().decode(Uint8Array.from(atob(j.content.replace(/\n/g, "")), (c) => c.charCodeAt(0)));
  } else {
    // ficheros de más de 1 MB: descarga directa
    const raw = await fetch(j.download_url, { headers: ghHeaders(env) });
    text = await raw.text();
  }
  return { data: JSON.parse(text), sha: j.sha };
}

async function writeFile(env, path, data, sha, message) {
  const text = JSON.stringify(data, null, 1);
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  bytes.forEach((b) => (bin += String.fromCharCode(b)));
  const r = await fetch(`${GH}/repos/${env.REPO}/contents/${path}`, {
    method: "PUT",
    headers: { ...ghHeaders(env), "Content-Type": "application/json" },
    body: JSON.stringify({ message, content: btoa(bin), branch: env.DATA_BRANCH, ...(sha ? { sha } : {}) }),
  });
  if (!r.ok) throw new Error(`GitHub ${r.status} guardando ${path}: ${await r.text()}`);
}

async function dispatch(env, workflow, inputs) {
  const r = await fetch(`${GH}/repos/${env.REPO}/actions/workflows/${workflow}/dispatches`, {
    method: "POST",
    headers: { ...ghHeaders(env), "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main", ...(inputs ? { inputs } : {}) }),
  });
  if (!r.ok && r.status !== 204) throw new Error(`GitHub ${r.status} lanzando ${workflow}`);
}

// ------------------------------------------------------------------ utilidades

async function authorized(request, env) {
  const h = request.headers.get("Authorization") || "";
  const given = h.startsWith("Bearer ") ? h.slice(7) : "";
  if (!given || !env.PANEL_PASSWORD) return false;
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(given)),
    crypto.subtle.digest("SHA-256", enc.encode(env.PANEL_PASSWORD)),
  ]);
  const x = new Uint8Array(a), y = new Uint8Array(b);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

function corsHeaders(origin, env) {
  const allowed = (env.ALLOWED_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean);
  const ok = allowed.includes("*") || allowed.includes(origin) || /^http:\/\/localhost(:\d+)?$/.test(origin);
  return {
    "Access-Control-Allow-Origin": ok ? origin : allowed[0] || "",
    "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
    "Access-Control-Allow-Headers": "Authorization,Content-Type",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

function json(data, status, headers) {
  return new Response(JSON.stringify(data), { status, headers: { ...headers, "Content-Type": "application/json; charset=utf-8" } });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));


// ---------------------------------------------------------------- banners de patrocinadores
async function patrocinios(ctx) {
  const cache = caches.default;
  const key = new Request("https://calledoss.com/patrocinios.json");
  let r = await cache.match(key);
  if (!r) {
    r = await fetch(key.url, { cf: { cacheTtl: 300 } });
    if (r.ok) ctx.waitUntil(cache.put(key, new Response(r.clone().body, { headers: { "Cache-Control": "max-age=300" } })));
  }
  return r.ok ? r.json() : {};
}

async function irPatrocinador(url, env, ctx, request) {
  const marca = url.pathname.slice("/ir/".length).replace(/\/+$/, "").toLowerCase();
  const comp = (url.searchParams.get("c") || "web").slice(0, 80).replace(/[^a-z0-9-]/gi, "");
  const lista = await patrocinios(ctx);
  const p = Object.values(lista).find((x) => x && x.marca_corta === marca && x.url);
  if (!p) return Response.redirect("https://calledoss.com/", 302);
  const dest = new URL(p.url);
  dest.searchParams.set("utm_source", "calledoss");
  dest.searchParams.set("utm_medium", "banner");
  dest.searchParams.set("utm_campaign", comp);
  const bot = /bot|crawl|spider|preview|facebookexternalhit|slurp/i.test(request.headers.get("User-Agent") || "");
  if (env.CLICS && !bot) {
    const dia = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Madrid" });
    const k = `${marca}|${dia}|${comp}`;
    ctx.waitUntil((async () => {
      const n = parseInt((await env.CLICS.get(k)) || "0", 10);
      await env.CLICS.put(k, String(n + 1));
    })());
  }
  return new Response(null, { status: 302, headers: { Location: dest.toString(), "Cache-Control": "no-store" } });
}

async function clicsTodos(env) {
  if (!env.CLICS) return [];
  const out = [];
  let cursor;
  do {
    const l = await env.CLICS.list({ cursor });
    for (const k of l.keys) {
      if (k.name.startsWith("porra:")) continue;  // las porras van en el mismo almacén
      const [marca, dia, comp] = k.name.split("|");
      out.push({ marca, dia, comp, n: parseInt((await env.CLICS.get(k.name)) || "0", 10) });
    }
    cursor = l.list_complete ? null : l.cursor;
  } while (cursor);
  return out.sort((a, b) => (a.marca + a.dia).localeCompare(b.marca + b.dia));
}


// ---------------------------------------------------------------- clics en enlaces a la RFEA
// salidas.js avisa con un sendBeacon al pulsar un enlace a atletismorfea.es; aquí se suma 1 en CLICS (rfea|día|competición).
function contarSalida(marca, url, env, ctx, request) {
  const comp = (url.searchParams.get("c") || "web").slice(0, 80).replace(/[^a-z0-9-]/gi, "") || "web";
  const bot = /bot|crawl|spider|preview|facebookexternalhit|slurp/i.test(request.headers.get("User-Agent") || "");
  if (env.CLICS && !bot) {
    const dia = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Madrid" });
    const k = `${marca}|${dia}|${comp}`;
    ctx.waitUntil((async () => {
      const n = parseInt((await env.CLICS.get(k)) || "0", 10);
      await env.CLICS.put(k, String(n + 1));
    })());
  }
  return new Response(null, { status: 204, headers: { "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store" } });
}


// ---------------------------------------------------------------- Porra Vallecana 2026 (página de la carrera)
// POST /porra/vallecana {nombre, correo, masculino:[3], femenino:[3], consentimiento, web}: una porra por correo,
// en KV CLICS clave porra:vallecana:<sha256 del correo>. Se cierra el 31/12/2026 a las 19:50 (Madrid).
// GET /porra/vallecana: participantes (nombre, elección y hora; nunca el correo) y resultados oficiales
// (clave porra:vallecana:resultados = {"masculino":[3],"femenino":[3],"fuente":"..."}, se pone a mano).
const PORRA_CIERRE = Date.parse("2026-12-31T19:50:00+01:00");
const PORRA_M = ["Jesús Ramos", "Aarón Las Heras", "Yago Rojo", "Fernando Carro", "Jorge González", "Jorge Blanco",
  "Daniel Mateo", "Sergio Paniagua", "Alejandro Quijada", "Ramón Rodríguez", "Otro español"];
const PORRA_F = ["Marta García", "Laura Luengo", "Clara Viñaras", "Laura Priego", "Lucía Rodríguez", "Azucena Díaz", "Otra española"];

async function sha(t) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

async function porraEnviar(request, env, cors) {
  const b = await request.json().catch(() => ({}));
  if (Date.now() >= PORRA_CIERRE) return json({ ok: false, error: "La porra ya está cerrada." }, 400, cors);
  if (b.web) return json({ ok: true }, 200, cors);  // trampa para robots
  const nombre = String(b.nombre || "").trim().replace(/\s+/g, " ").slice(0, 40);
  const correo = String(b.correo || "").trim().toLowerCase().slice(0, 120);
  // cada atleta: uno de la lista, o «Otro: <nombre>» si eligió «Otro español / Otra española» y escribió quién
  const vale = (x, lista) => typeof x === "string" && ((lista.includes(x) && !/^Otr[oa] /.test(x)) || /^Otro: \S.{1,39}$/.test(x));
  const ok3 = (v, lista) => Array.isArray(v) && v.length === 3 && v.every((x) => vale(x, lista)) &&
    new Set(v.map((x) => x.replace(/^Otro: /, "").toLowerCase())).size === 3;
  if (nombre.length < 2) return json({ ok: false, error: "Escribe tu nombre." }, 400, cors);
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(correo)) return json({ ok: false, error: "Escribe un correo válido." }, 400, cors);
  if (!ok3(b.masculino, PORRA_M) || !ok3(b.femenino, PORRA_F)) return json({ ok: false, error: "Elige 3 atletas distintos en cada categoría." }, 400, cors);
  if (b.consentimiento !== true) return json({ ok: false, error: "Tienes que aceptar el uso del correo." }, 400, cors);
  const k = "porra:vallecana:" + (await sha(correo));
  if (await env.CLICS.get(k)) return json({ ok: false, error: "Ya hay una porra con ese correo. Solo se puede participar una vez." }, 409, cors);
  const reg = { nombre, correo, masculino: b.masculino, femenino: b.femenino, hora: new Date().toISOString() };
  await env.CLICS.put(k, JSON.stringify(reg));
  return json({ ok: true, hora: reg.hora }, 200, cors);
}

async function porraLista(env, cors) {
  const out = [];
  let cursor;
  do {
    const l = await env.CLICS.list({ prefix: "porra:vallecana:", cursor });
    for (const k of l.keys) {
      if (k.name.endsWith(":resultados")) continue;
      const r = JSON.parse((await env.CLICS.get(k.name)) || "null");
      if (r) out.push({ nombre: r.nombre, masculino: r.masculino, femenino: r.femenino, hora: r.hora });
    }
    cursor = l.list_complete ? null : l.cursor;
  } while (cursor);
  out.sort((a, b) => a.hora.localeCompare(b.hora));
  const res = JSON.parse((await env.CLICS.get("porra:vallecana:resultados")) || "null");
  return json({ ok: true, cierre: new Date(PORRA_CIERRE).toISOString(), participantes: out, resultados: res },
    200, { ...cors, "Cache-Control": "no-store" });
}
