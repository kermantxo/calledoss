#!/bin/sh
# Clics de los banners de patrocinadores (almacén CLICS del worker).
# Uso: sh clics.sh            -> total por marca y día
#      sh clics.sh aviso N    -> guarda que ya se avisó hasta N clics
cd "$(dirname "$0")"
if [ "$1" = "aviso" ]; then
  npx wrangler kv key put "aviso|therunningboy" "$2" --binding CLICS --remote >/dev/null 2>&1 && echo "aviso guardado: $2"
  exit 0
fi
for k in $(npx wrangler kv key list --binding CLICS --remote 2>/dev/null | grep -o '"name": "[^"]*"' | cut -d'"' -f4); do
  echo "$k	$(npx wrangler kv key get "$k" --binding CLICS --remote 2>/dev/null | tail -1)"
done | awk -F'\t' '
  /^aviso\|/ { split($1,a,"|"); aviso[a[2]]=$2; next }
  { split($1,a,"|"); tot[a[1]]+=$2; print "  " a[1] "  " a[2] "  " a[3] ": " $2 }
  END { for (m in tot) print "TOTAL " m " " tot[m] " (avisado hasta " (aviso[m]+0) ")" }'
