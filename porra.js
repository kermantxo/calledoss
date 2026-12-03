/* ============================================================
   PORRA VALENCIA (calledoss.com/porra) · Maratón Valencia 2026
   - Los desplegables salen de la entry list oficial (porra_valencia.json, que escribe el
     proceso automático de la web en la rama «datos»). Si no se puede leer, se avisa y no hay formulario.
   - Cada porra se envía a la hoja de Google de la porra (Apps Script, ver porra-google/).
   - Se cierra sola el domingo 6 de diciembre a las 8:00 (y la hoja tampoco acepta porras después).
   - Cuando hay resultados oficiales, se enseña el podio español.
   ============================================================ */
/* Página «Porras» (calledoss.com/porras): cada tarjeta dice si la porra está abierta o cerrada */
(function(){
  const cards = document.querySelectorAll('.porras-card[data-cierre]');
  cards.forEach(card => {
    const cierre = new Date(card.dataset.cierre);
    const abierta = new Date() < cierre;
    card.classList.toggle('is-cerrada', !abierta);
    card.querySelector('.porras-estado').textContent = abierta ? 'Abierta' : 'Cerrada';
    card.querySelector('.porras-cierre').textContent = abierta
      ? 'Se cierra el ' + cierre.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long', timeZone:'Europe/Madrid'}) + ' a las ' + cierre.toLocaleTimeString('es-ES', {hour:'2-digit', minute:'2-digit', timeZone:'Europe/Madrid'})
      : 'Porra cerrada';
    card.querySelector('.porras-cta').textContent = abierta ? 'Haz tu porra →' : 'Ver resultados →';
  });
})();

(function(){
  if(!document.getElementById('porraForm')) return;
  // Dirección de la aplicación web de Google (acaba en /exec). Vacía = la porra aún no acepta envíos.
  const PORRA_URL = 'https://script.google.com/macros/s/AKfycbwYLgBbozGhTtBOkmLUAnL3wudDvnQRKFY_vElQl3xkShfn2QLhGSJ501PWMbTvstC5/exec';
  const CIERRE = new Date('2026-12-06T08:00:00+01:00');
  const DATA_URLS = [
    'https://calledoss-panel.kermantxo.workers.dev/data/',
    'https://raw.githubusercontent.com/kermantxo/calledoss/datos/',
    '/data/'
  ];
  const $ = id => document.getElementById(id);
  const aviso = $('porraAviso'), form = $('porraForm');
  let elecciones = null;

  function mostrarAviso(texto, tipo){
    aviso.textContent = texto;
    aviso.className = 'porra-aviso' + (tipo ? ' is-' + tipo : '');
    aviso.hidden = false;
  }
  function fechaHora(iso){
    const d = new Date(iso);
    if(isNaN(d)) return '';
    return d.toLocaleDateString('es-ES', {day:'numeric', month:'long', timeZone:'Europe/Madrid'}) + ' a las ' +
      d.toLocaleTimeString('es-ES', {hour:'2-digit', minute:'2-digit', timeZone:'Europe/Madrid'});
  }

  async function cargar(){
    for(const base of DATA_URLS){
      try{
        const bust = base.startsWith('http') ? '?t=' + Math.floor(Date.now() / 60000) : '';
        const r = await fetch(base + 'porra_valencia.json' + bust, {cache:'no-store'});
        if(r.ok) return await r.json();
      }catch(e){ /* probamos la siguiente */ }
    }
    return null;
  }

  /* ---------- desplegables: 3 por categoría, sin repetir atleta ---------- */
  function montarDesplegables(cat, atletas){
    const box = form.querySelector('.porra-picks[data-cat="' + cat + '"]');
    box.innerHTML = '';
    for(let i = 1; i <= 3; i++){
      const id = 'pick-' + cat + '-' + i;
      const row = document.createElement('div');
      row.className = 'porra-pick';
      const lab = document.createElement('label');
      lab.htmlFor = id;
      lab.className = 'porra-pos porra-pos-' + i;
      lab.textContent = i + 'º';
      const sel = document.createElement('select');
      sel.id = id;
      sel.required = true;
      sel.dataset.cat = cat;
      const ph = document.createElement('option');
      ph.value = '';
      ph.textContent = cat === 'masculino' ? 'Elige atleta' : 'Elige atleta';
      sel.appendChild(ph);
      atletas.forEach(a => {
        const o = document.createElement('option');
        o.value = a.nombre;
        o.textContent = a.nombre;
        sel.appendChild(o);
      });
      sel.addEventListener('change', () => bloquearRepetidos(cat));
      row.appendChild(lab);
      row.appendChild(sel);
      box.appendChild(row);
    }
  }
  function selects(cat){ return Array.from(form.querySelectorAll('select[data-cat="' + cat + '"]')); }
  function bloquearRepetidos(cat){
    const sels = selects(cat);
    const elegidos = sels.map(s => s.value);
    sels.forEach(s => {
      Array.from(s.options).forEach(o => {
        o.disabled = !!o.value && o.value !== s.value && elegidos.includes(o.value);
      });
    });
  }

  /* ---------- validación y envío ---------- */
  function error(id, texto){
    const el = $(id);
    el.textContent = texto || '';
    el.hidden = !texto;
  }
  function validar(){
    let ok = true;
    const correo = $('porraCorreo').value.trim();
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(correo)){ error('errCorreo', 'Escribe un correo válido, por ejemplo nombre@correo.com.'); ok = false; }
    else error('errCorreo');
    [['masculino', 'errM'], ['femenino', 'errF']].forEach(([cat, id]) => {
      const v = selects(cat).map(s => s.value);
      if(v.some(x => !x)){ error(id, 'Elige un atleta para el 1º, el 2º y el 3º.'); ok = false; }
      else if(new Set(v).size !== 3){ error(id, 'No puedes repetir atleta.'); ok = false; }
      else error(id);
    });
    if(!$('porraConsent').checked){ error('errConsent', 'Tienes que aceptar el uso del correo para participar.'); ok = false; }
    else error('errConsent');
    return ok;
  }

  async function enviar(ev){
    ev.preventDefault();
    error('errEnvio');
    if(!validar()){
      const primero = form.querySelector('.porra-error:not([hidden])');
      if(primero) primero.scrollIntoView({behavior:'smooth', block:'center'});
      return;
    }
    if(new Date() >= CIERRE){ cerrar(); return; }
    if(!PORRA_URL){ error('errEnvio', 'La porra todavía no acepta envíos. Vuelve a intentarlo en un rato.'); return; }
    const datos = {
      correo: $('porraCorreo').value.trim(),
      masculino: selects('masculino').map(s => s.value),
      femenino: selects('femenino').map(s => s.value),
      consentimiento: $('porraConsent').checked,
      web: $('porraWeb').value
    };
    const btn = $('porraEnviar');
    btn.disabled = true;
    btn.textContent = 'Enviando…';
    try{
      // texto plano: así el navegador no pide permiso previo a Google y la respuesta se puede leer
      const r = await fetch(PORRA_URL, {method:'POST', body: JSON.stringify(datos)});
      const res = await r.json();
      if(res.ok){
        elecciones = datos;
        form.hidden = true;
        aviso.hidden = true;
        mostrarOk();
        return;
      }
      if(res.cerrada){ cerrar(); return; }
      error('errEnvio', res.error || 'No se ha podido guardar tu porra. Inténtalo de nuevo.');
    }catch(e){
      error('errEnvio', 'No se ha podido enviar la porra (fallo de conexión). Inténtalo de nuevo en unos segundos.');
    }
    btn.disabled = false;
    btn.textContent = 'Enviar mi porra';
  }

  function cerrar(){
    form.hidden = true;
    mostrarAviso('La porra está cerrada: se cerró el domingo 6 de diciembre a las 8:00, antes de la salida.', 'cerrada');
  }

  /* ---------- imagen para compartir ---------- */
  function ajustar(ctx, texto, max, size, peso, familia){
    let s = size;
    do { ctx.font = peso + ' ' + s + 'px ' + familia; s -= 2; } while(ctx.measureText(texto).width > max && s > 24);
  }
  async function dibujar(){
    const c = $('porraCanvas'), ctx = c.getContext('2d');
    const W = c.width, H = c.height;
    try{ await Promise.all([document.fonts.load('120px "Bebas Neue"'), document.fonts.load('600 48px "Barlow Condensed"'), document.fonts.load('700 48px "Barlow Condensed"')]); }catch(e){}
    ctx.fillStyle = '#1B1A19'; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#D9603F'; ctx.fillRect(0, 0, W, 18); ctx.fillRect(0, H - 18, W, 18);
    // logo
    const logo = new Image();
    logo.src = '/images/logo.png';
    try{ await logo.decode(); ctx.drawImage(logo, 80, 70, 133, 120); }catch(e){}
    ctx.fillStyle = '#A8A198'; ctx.font = '600 34px "Barlow Condensed", sans-serif'; ctx.textBaseline = 'middle';
    ctx.fillText('CALLEDOSS', 240, 130);
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = '#FFFFFF'; ctx.font = '150px "Bebas Neue", sans-serif';
    ctx.fillText('PORRA VALENCIA', 80, 340);
    ctx.fillStyle = '#D9603F'; ctx.font = '600 40px "Barlow Condensed", sans-serif';
    ctx.fillText('Maratón Valencia 2026 · domingo 6 de diciembre', 80, 400);
    const bloque = (titulo, nombres, y) => {
      ctx.fillStyle = '#CFC8BF'; ctx.font = '56px "Bebas Neue", sans-serif';
      ctx.fillText(titulo, 80, y);
      const medallas = ['#E0A526', '#B9BEC4', '#C27A45'];
      nombres.forEach((n, i) => {
        const yy = y + 80 + i * 92;
        ctx.fillStyle = medallas[i];
        ctx.beginPath(); ctx.arc(115, yy - 16, 34, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#1B1A19'; ctx.font = '44px "Bebas Neue", sans-serif'; ctx.textAlign = 'center';
        ctx.fillText(String(i + 1), 115, yy);
        ctx.textAlign = 'left'; ctx.fillStyle = '#FFFFFF';
        ajustar(ctx, n, W - 260, 58, '700', '"Barlow Condensed", sans-serif');
        ctx.fillText(n, 175, yy);
      });
    };
    bloque('Masculino · primeros españoles', elecciones.masculino, 520);
    bloque('Femenino · primeras españolas', elecciones.femenino, 900);
    ctx.fillStyle = '#FFFFFF'; ctx.font = '600 40px "Barlow Condensed", sans-serif';
    ctx.fillText('Haz la tuya en calledoss.com/porra', 80, H - 70);
  }
  function textoCompartir(){
    return 'Mi Porra Valencia para el Maratón de Valencia 2026 🏃\n' +
      'Masculino: ' + elecciones.masculino.map((n, i) => (i + 1) + 'º ' + n).join(', ') + '\n' +
      'Femenino: ' + elecciones.femenino.map((n, i) => (i + 1) + 'º ' + n).join(', ') + '\n' +
      'Haz la tuya en https://calledoss.com/porra';
  }
  function imagenBlob(){
    return new Promise(res => $('porraCanvas').toBlob(res, 'image/png'));
  }
  async function mostrarOk(){
    $('porraOk').hidden = false;
    $('porraOk').scrollIntoView({behavior:'smooth', block:'start'});
    await dibujar();
    $('porraWhatsapp').href = 'https://wa.me/?text=' + encodeURIComponent(textoCompartir());
    $('porraCompartir').addEventListener('click', async () => {
      const blob = await imagenBlob();
      const file = new File([blob], 'porra-valencia-calledoss.png', {type:'image/png'});
      if(navigator.canShare && navigator.canShare({files:[file]})){
        try{ await navigator.share({files:[file], text: textoCompartir()}); }catch(e){ /* cancelado */ }
      } else {
        descargar(blob);
      }
    });
    $('porraDescargar').addEventListener('click', async () => descargar(await imagenBlob()));
  }
  function descargar(blob){
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'porra-valencia-calledoss.png';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  /* ---------- resultados oficiales ---------- */
  function mostrarResultados(d){
    const res = d.resultados;
    if(!res || res.estado !== 'oficial'){
      if(new Date() >= CIERRE) mostrarAviso('La porra está cerrada. Resultados oficiales pendientes: en cuanto se publique la clasificación oficial con los tres primeros españoles de cada categoría, aparecerán aquí y se calcularán los puntos.', 'cerrada');
      return;
    }
    const grid = $('porraResGrid');
    grid.innerHTML = '';
    [['Masculino', res.masculino], ['Femenino', res.femenino]].forEach(([titulo, podio]) => {
      const col = document.createElement('div');
      col.className = 'porra-res-col';
      const h = document.createElement('h3');
      h.textContent = titulo;
      col.appendChild(h);
      const ol = document.createElement('ol');
      podio.forEach(a => {
        const li = document.createElement('li');
        const b = document.createElement('b');
        b.textContent = a.nombre;
        li.appendChild(b);
        const s = document.createElement('span');
        s.textContent = (a.marca ? a.marca + ' · ' : '') + a.pos_general + 'º en la general';
        li.appendChild(s);
        ol.appendChild(li);
      });
      col.appendChild(ol);
      grid.appendChild(col);
    });
    $('porraResFuente').textContent = 'Clasificación oficial' + (res.fuente ? ' (' + res.fuente + ')' : '') + '. Los puntos de cada porra se calculan solos en la hoja de la porra.';
    $('porraRes').hidden = false;
  }

  /* ---------- arranque ---------- */
  (async function(){
    const d = await cargar();
    const lista = d && d.entry_list;
    if(!lista || !(lista.masculino || []).length || !(lista.femenino || []).length){
      mostrarAviso('No se ha podido cargar la lista oficial de atletas del Maratón de Valencia. Vuelve a intentarlo en unos minutos.', 'error');
      return;
    }
    mostrarResultados(d);
    if(new Date() >= CIERRE){ if(!d.resultados) return; cerrar(); return; }
    montarDesplegables('masculino', lista.masculino);
    montarDesplegables('femenino', lista.femenino);
    $('porraFuente').innerHTML = '';
    const a = document.createElement('a');
    a.href = lista.url; a.target = '_blank'; a.rel = 'noopener';
    a.textContent = 'entry list oficial';
    $('porraFuente').append('Atletas españoles de la ', a, ' del Maratón Valencia' + (lista.leida ? ', leída el ' + fechaHora(lista.leida) : '') + '. La porra se cierra el domingo 6 de diciembre a las 8:00.');
    if(lista.ok === false) mostrarAviso('Ahora mismo no se puede leer la entry list oficial; se muestra la última lista leída (' + fechaHora(lista.leida) + ').', 'info');
    if(!PORRA_URL) mostrarAviso('La porra abre en breve: ya puedes ver los atletas, pero todavía no acepta envíos.', 'info');
    form.hidden = false;
    form.addEventListener('submit', enviar);
    // se cierra sola a las 8:00 aunque la página siga abierta
    const falta = CIERRE - new Date();
    if(falta < 2147483647) setTimeout(cerrar, falta);
  })();
})();
