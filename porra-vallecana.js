/* ============================================================
   PORRA VALLECANA 2026 · va dentro de la página de la carrera (calledoss.com/<la Vallecana>),
   debajo de los inscritos. La pone pipeline/static_pages.py (PORRA_COMP) en un <div id="porraVallecana">.
   - 3 primeros españoles y 3 primeras españolas, de los confirmados por la organización (+ «Otro/Otra»).
   - Las porras se guardan en el worker (POST/GET https://calledoss-panel.kermantxo.workers.dev/porra/vallecana).
   - Se cierra sola el 31/12/2026 a las 19:50. Puntos: 3 por puesto exacto, 1 si está en el podio en otro puesto.
   - Cuando se ponen los resultados oficiales (a mano, en el worker), sale la clasificación.
   ============================================================ */
(function(){
  const box = document.getElementById('porraVallecana');
  if(!box) return;
  const API = 'https://calledoss-panel.kermantxo.workers.dev/porra/vallecana';
  const CIERRE = new Date('2026-12-31T19:50:00+01:00');
  const M = ['Jesús Ramos', 'Aarón Las Heras', 'Yago Rojo', 'Fernando Carro', 'Jorge González', 'Jorge Blanco',
    'Daniel Mateo', 'Sergio Paniagua', 'Alejandro Quijada', 'Ramón Rodríguez', 'Otro español'];
  const F = ['Marta García', 'Laura Luengo', 'Clara Viñaras', 'Laura Priego', 'Lucía Rodríguez', 'Azucena Díaz', 'Otra española'];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const abierta = () => new Date() < CIERRE;

  const picks = (cat, lista) => [1, 2, 3].map(i =>
    `<div class="porra-pick"><label class="porra-pos porra-pos-${i}" for="pv-${cat}-${i}">${i}º</label>` +
    `<div class="porra-pick-col"><select id="pv-${cat}-${i}" data-cat="${cat}" required><option value="">Elige atleta</option>` +
    lista.map(n => `<option>${esc(n)}</option>`).join('') + '</select>' +
    `<input type="text" class="porra-otro" id="pv-${cat}-${i}-otro" maxlength="40" placeholder="${cat === 'm' ? '¿Quién? Escribe su nombre' : '¿Quién? Escribe su nombre'}" hidden></div></div>`).join('');
  const esOtro = v => /^Otr[oa] español/.test(v);
  // «Otro español: X» se guarda como «Otro: X»; para enseñar y puntuar vale solo el nombre
  const limpio = v => String(v || '').replace(/^Otro: /, '');
  const norm = v => limpio(v).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();

  box.innerHTML = `
  <h2>Porra Vallecana</h2>
  <p class="porra-reglas">Elige a los <b>tres primeros españoles</b> y a las <b>tres primeras españolas</b> de la Internacional.
  3 puntos por cada acierto en su puesto exacto y 1 punto si aciertas un atleta del podio español en otro puesto.
  Se cierra el <b>31 de diciembre a las 19:50</b>, justo antes de la salida.</p>
  <div class="porra-aviso" id="pvAviso" role="status" hidden></div>
  <form class="porra-form" id="pvForm" novalidate>
    <div class="porra-field">
      <label for="pvNombre">Tu nombre (sale en la clasificación)</label>
      <input type="text" id="pvNombre" autocomplete="nickname" required maxlength="40" placeholder="Nombre o apodo">
    </div>
    <div class="porra-field">
      <label for="pvCorreo">Tu correo electrónico (no se publica)</label>
      <input type="email" id="pvCorreo" autocomplete="email" inputmode="email" required maxlength="120" placeholder="nombre@correo.com">
    </div>
    <fieldset class="porra-cat"><legend>Masculino · primeros españoles</legend><div class="porra-picks">${picks('m', M)}</div></fieldset>
    <fieldset class="porra-cat"><legend>Femenino · primeras españolas</legend><div class="porra-picks">${picks('f', F)}</div></fieldset>
    <div class="porra-trampa" aria-hidden="true"><label for="pvWeb">No rellenes este campo</label><input type="text" id="pvWeb" tabindex="-1" autocomplete="off"></div>
    <label class="porra-check"><input type="checkbox" id="pvConsent" required>
      <span>Acepto que Calledoss use mi correo solo para esta porra (que participe una vez y avisarme si gano). Más información en la <a href="/privacidad">política de privacidad</a>.</span></label>
    <button type="submit" class="porra-btn" id="pvEnviar">Enviar mi porra</button>
    <p class="porra-error" id="pvError" role="alert" hidden></p>
  </form>
  <section class="porra-res" id="pvRes" hidden><h2 id="pvResTit"></h2><div id="pvResBody"></div></section>`;

  const $ = id => document.getElementById(id);
  const form = $('pvForm');
  const sels = cat => Array.from(form.querySelectorAll(`select[data-cat="${cat}"]`));
  ['m', 'f'].forEach(cat => sels(cat).forEach(s => s.addEventListener('change', () => {
    const v = sels(cat).map(x => x.value);
    sels(cat).forEach(x => Array.from(x.options).forEach(o => { o.disabled = !!o.value && !esOtro(o.value) && o.value !== x.value && v.includes(o.value); }));
    const inp = $(s.id + '-otro');
    inp.hidden = !esOtro(s.value);
    if(!inp.hidden) inp.focus();
  })));
  const valor = s => esOtro(s.value) ? ($(s.id + '-otro').value.trim() ? 'Otro: ' + $(s.id + '-otro').value.trim().replace(/\s+/g, ' ') : '?') : s.value;

  function aviso(t, tipo){ const a = $('pvAviso'); a.textContent = t; a.className = 'porra-aviso' + (tipo ? ' is-' + tipo : ''); a.hidden = !t; }
  function err(t){ $('pvError').textContent = t || ''; $('pvError').hidden = !t; }
  function cerrar(){ form.hidden = true; aviso('La porra está cerrada. Abajo, todas las porras enviadas.', 'cerrada'); }

  form.addEventListener('submit', async ev => {
    ev.preventDefault(); err('');
    if(!abierta()){ cerrar(); return; }
    const nombre = $('pvNombre').value.trim(), correo = $('pvCorreo').value.trim();
    const m = sels('m').map(valor), f = sels('f').map(valor);
    if(nombre.length < 2) return err('Escribe tu nombre o un apodo.');
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(correo)) return err('Escribe un correo válido, por ejemplo nombre@correo.com.');
    if(m.some(x => !x) || f.some(x => !x)) return err('Elige un atleta para el 1º, el 2º y el 3º en masculino y en femenino.');
    if(m.includes('?') || f.includes('?')) return err('Escribe el nombre del atleta que eliges como «Otro español» u «Otra española».');
    if(new Set(m.map(norm)).size < 3 || new Set(f.map(norm)).size < 3) return err('No puedes repetir atleta.');
    if(!$('pvConsent').checked) return err('Tienes que aceptar el uso del correo para participar.');
    const btn = $('pvEnviar'); btn.disabled = true; btn.textContent = 'Enviando…';
    try{
      const r = await fetch(API, {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({nombre, correo, masculino:m, femenino:f, consentimiento:true, web:$('pvWeb').value})});
      const res = await r.json();
      if(res.ok){ form.hidden = true; aviso('¡Porra enviada! Ya estás dentro. Suerte el 31.', ''); cargar(); }
      else err(res.error || 'No se ha podido enviar. Inténtalo otra vez.');
    }catch(e){ err('No se ha podido enviar. Revisa la conexión e inténtalo otra vez.'); }
    btn.disabled = false; btn.textContent = 'Enviar mi porra';
  });

  function puntos(elegidos, podio){
    if(!podio) return 0;
    const P = podio.map(norm);
    return elegidos.reduce((n, a, i) => n + (P[i] === norm(a) ? 3 : P.includes(norm(a)) ? 1 : 0), 0);
  }
  async function cargar(){
    let d;
    try{ d = await (await fetch(API, {cache:'no-store'})).json(); }catch(e){ return; }
    if(!d || !d.ok) return;
    const ps = d.participantes || [], res = d.resultados;
    if(!ps.length && !res) return;
    const filas = ps.map(p => Object.assign({}, p, {pts: res ? puntos(p.masculino, res.masculino) + puntos(p.femenino, res.femenino) : null}));
    if(res) filas.sort((a, b) => b.pts - a.pts || a.hora.localeCompare(b.hora));  // empate: gana quien envió antes
    $('pvResTit').textContent = res ? 'Clasificación' : `Porras enviadas (${ps.length})`;
    let html = '';
    if(res) html += `<div class="porra-res-grid">` +
      [['Españoles', res.masculino], ['Españolas', res.femenino]].map(([t, l]) =>
        `<div class="porra-res-col"><h3>${t}</h3><ol>${(l || []).map(n => `<li>${esc(n)}</li>`).join('')}</ol></div>`).join('') +
      `</div>${res.fuente ? `<p class="porra-nota">Fuente: ${esc(res.fuente)}</p>` : ''}`;
    html += '<ol class="porra-lista-part">' + filas.map(p =>
      `<li><b>${esc(p.nombre)}</b>${p.pts != null ? ` · <b>${p.pts} pts</b>` : ''}<span>♂ ${p.masculino.map(x => esc(limpio(x))).join(', ')} · ♀ ${p.femenino.map(x => esc(limpio(x))).join(', ')}</span></li>`).join('') + '</ol>';
    $('pvResBody').innerHTML = html;
    $('pvRes').hidden = false;
  }
  if(!abierta()) cerrar();
  cargar();
})();
