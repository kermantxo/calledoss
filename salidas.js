// Cuenta los clics en los enlaces a la RFEA (atletismorfea.es): en qué competición y qué día.
// No cambia el enlace ni guarda nada de la persona; solo suma 1 en el contador del worker (clave rfea|día|competición).
(function () {
  function contar(e) {
    var a = e.target && e.target.closest && e.target.closest('a[href*="atletismorfea.es"]');
    if (!a || !navigator.sendBeacon) return;
    var item = a.closest('.comp-accordion-item');
    var pill = item && item.querySelector('.comp-pill[data-id]');
    var comp = (pill && pill.getAttribute('data-id')) ||
      location.pathname.replace(/^\/+|\/+$|\.html$/g, '').replace(/^en\//, '') || 'portada';
    try { navigator.sendBeacon('https://calledoss-panel.kermantxo.workers.dev/salida/rfea?c=' + encodeURIComponent(comp)); } catch (_) {}
  }
  document.addEventListener('click', contar, true);
  document.addEventListener('auxclick', contar, true);
})();
