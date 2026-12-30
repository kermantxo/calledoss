#!/bin/sh
# Clics de los banners de patrocinadores (almacén CLICS del worker).
# Uso: sh clics.sh            -> total por marca y día (marca «rfea» = clics en enlaces a la RFEA)
#      sh clics.sh aviso N    -> guarda que ya se avisó hasta N clics
#      sh clics.sh visto N    -> guarda que ya se le dijo a Kerman que iban N clics
# Si Cloudflare falla, escribe «ERROR» y no da un total (nunca un número falso).
cd "$(dirname "$0")"
exec python3 - "$@" <<'EOF'
import json, re, subprocess, sys

def wr(*args, tries=3):
    for _ in range(tries):
        try:
            p = subprocess.run(["npx", "wrangler", "kv", *args, "--binding", "CLICS", "--remote"],
                               capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            continue
        if p.returncode == 0:
            return p.stdout
    return None

a = sys.argv[1:]
if a and a[0] in ("aviso", "visto"):
    ok = wr("key", "put", "%s|therunningboy" % a[0], a[1])
    print("%s guardado: %s" % (a[0], a[1]) if ok is not None else "ERROR al guardar")
    sys.exit(0)

out = wr("key", "list")
m = re.search(r"\[.*\]", out or "", re.S)
if not m:
    print("ERROR: Cloudflare no responde"); sys.exit(1)
keys = [k["name"] for k in json.loads(m.group(0)) if not k["name"].startswith("porra:")]  # las porras van aparte
tot, marca = {}, {}
for k in keys:
    v = wr("key", "get", k)
    v = (v or "").strip().splitlines()[-1:] or [""]
    if not re.fullmatch(r"\d+", v[0]):
        print("ERROR: no se pudo leer %s" % k); sys.exit(1)
    n = int(v[0]); p = k.split("|")
    if p[0] in ("aviso", "visto"):
        marca.setdefault(p[1], {})[p[0]] = n
    else:
        tot[p[0]] = tot.get(p[0], 0) + n
        print("  %s  %s  %s: %d" % (p[0], p[1], p[2], n))
for m_, n in tot.items():
    d = marca.get(m_, {})
    print("TOTAL %s %d (avisado hasta %d, visto %d)" % (m_, n, d.get("aviso", 0), d.get("visto", 0)))
EOF
