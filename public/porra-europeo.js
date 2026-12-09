/* ============================================================
   PORRA EUROPEO DE CROSS (calledoss.com/porra-europeo) · Belgrado, 13/12/2026
   - Atletas: convocatoria oficial de la RFEA (24/11/2026). Si cambia, cambiarla aquí Y en
     porra-google/Europeo-cross.gs (la hoja comprueba que los nombres coinciden).
   - Cada porra va a la hoja de Google de Kerman (PORRA_URL). La clasificación de abajo la da la misma
     hoja: solo nombre, porra y puntos (los correos no salen de la hoja).
   - Se cierra sola el domingo 13 a las 10:00.
   ============================================================ */
(function(){
  // Dirección de la aplicación web de Google (acaba en /exec). Vacía = la porra aún no acepta envíos.
  const PORRA_URL = 'https://script.google.com/macros/s/AKfycbye-TVcmIaF9qBuLgufgJSlb_x5phH7roSgQOc3SDsp4efkPXymKCgmPPZqTqhvBiY1ZQ/exec';
  const CIERRE = new Date('2026-12-13T10:00:00+01:00');
  const CARRERAS = [
    { id: 'abs_m', nombre: 'Absoluto hombres', esp: 'españoles', atletas: ['Adrià Ceballos', 'Miguel Ángel Chazarra', 'Ilias Fifa', 'Rodrigue Kwizera', 'Thierry Ndikumwenayo', 'Abdessamad Oukhelfen'] },
    { id: 'abs_f', nombre: 'Absoluto mujeres', esp: 'españolas', atletas: ['María Forero', 'Carla Gallardo', 'Idaira Prieto', 'Carolina Robles', 'Marta Serrano', 'Ángela Viciosa'] },
    { id: 'u23_m', nombre: 'Sub-23 hombres', esp: 'españoles', atletas: ['Manex Cívico', 'Mesfin Escamilla', 'Óscar Gaitán', 'Rubén Leonardo', 'Pedro Viciosa', 'Aleix Vives'] },
    { id: 'u23_f', nombre: 'Sub-23 mujeres', esp: 'españolas', atletas: ['Candela Blázquez', 'Andrea Buenavida', 'Emma Méndez', 'Silvia Rey', 'Àmbar Tomàs', 'María Viciosa'] },
    { id: 'u20_m', nombre: 'Sub-20 hombres', esp: 'españoles', atletas: ['Adrià Boyano', 'Teo de Frutos', 'Álvaro González', 'Alejandro Ibáñez', 'Alejandro Muñoz', 'Álex Sierpes'] },
    { id: 'u20_f', nombre: 'Sub-20 mujeres', esp: 'españolas', atletas: ['Rocío García', 'Sandra González', 'Claudia Gutiérrez', 'Debritu Paniagua', 'Demeku Paniagua', 'Mara Rolli'] }
  ];
  const $ = id => document.getElementById(id);
  const form = $('porraForm'), aviso = $('porraAviso');
  if(!form) return;
  let enviada = null;

  function mostrarAviso(texto, tipo){
    aviso.textContent = texto;
    aviso.className = 'porra-aviso' + (tipo ? ' is-' + tipo : '');
    aviso.hidden = false;
  }
  function error(id, texto){ const el = $(id); el.textContent = texto || ''; el.hidden = !texto; }
  function el(tag, cls, txt){ const e = document.createElement(tag); if(cls) e.className = cls; if(txt != null) e.textContent = txt; return e; }

  /* ---------- formulario: una tarjeta por carrera ---------- */
  function sino(name, pregunta){
    const box = el('div', 'porra-sino');
    box.setAttribute('role', 'radiogroup');
    box.setAttribute('aria-label', pregunta);
    box.appendChild(el('span', 'porra-sino-q', pregunta));
    ['si', 'no'].forEach(v => {
      const lab = el('label');
      const inp = document.createElement('input');
      inp.type = 'radio'; inp.name = name; inp.value = v;
      lab.appendChild(inp);
      lab.appendChild(el('span', '', v === 'si' ? 'Sí' : 'No'));
      box.appendChild(lab);
    });
    return box;
  }
  function montar(){
    const cont = $('porraCarreras');
    CARRERAS.forEach(c => {
      const fs = el('fieldset', 'porra-cat');
      fs.id = 'cat-' + c.id;
      fs.appendChild(el('legend', '', c.nombre));
      fs.appendChild(el('p', 'porra-sub', 'Los tres mejores ' + c.esp + ', en orden'));
      const picks = el('div', 'porra-picks');
      for(let i = 1; i <= 3; i++){
        const id = 'pick-' + c.id + '-' + i;
        const row = el('div', 'porra-pick');
        const lab = el('label', 'porra-pos porra-pos-' + i, i + 'º');
        lab.htmlFor = id;
        const sel = document.createElement('select');
        sel.id = id; sel.dataset.cat = c.id; sel.required = true;
        const ph = el('option', '', 'Elige atleta'); ph.value = '';
        sel.appendChild(ph);
        c.atletas.forEach(a => { const o = el('option', '', a); o.value = a; sel.appendChild(o); });
        sel.addEventListener('change', () => bloquear(c.id));
        row.appendChild(lab); row.appendChild(sel);
        picks.appendChild(row);
      }
      fs.appendChild(picks);
      fs.appendChild(sino('med-' + c.id, '¿Medalla individual española?'));
      fs.appendChild(sino('eq-' + c.id, '¿Medalla de España por equipos?'));
      const err = el('p', 'porra-error'); err.id = 'err-' + c.id; err.hidden = true;
      fs.appendChild(err);
      cont.appendChild(fs);
    });
  }
  const selects = id => Array.from(form.querySelectorAll('select[data-cat="' + id + '"]'));
  function bloquear(id){
    const sels = selects(id), elegidos = sels.map(s => s.value);
    sels.forEach(s => Array.from(s.options).forEach(o => { o.disabled = !!o.value && o.value !== s.value && elegidos.includes(o.value); }));
  }
  function radio(name){
    const r = form.querySelector('input[name="' + name + '"]:checked');
    return r ? r.value === 'si' : null;
  }

  function validar(){
    let ok = true;
    const nombre = $('porraNombre').value.replace(/\s+/g, ' ').trim();
    if(nombre.length < 2 || /[<>@]/.test(nombre)){ error('errNombre', 'Escribe un nombre (de 2 a 30 letras, sin @). Es lo que saldrá en la clasificación.'); ok = false; }
    else error('errNombre');
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test($('porraCorreo').value.trim())){ error('errCorreo', 'Escribe un correo válido, por ejemplo nombre@correo.com.'); ok = false; }
    else error('errCorreo');
    CARRERAS.forEach(c => {
      const v = selects(c.id).map(s => s.value);
      if(v.some(x => !x)){ error('err-' + c.id, 'Elige un atleta para el 1º, el 2º y el 3º.'); ok = false; }
      else if(new Set(v).size !== 3){ error('err-' + c.id, 'No puedes repetir atleta.'); ok = false; }
      else if(radio('med-' + c.id) === null || radio('eq-' + c.id) === null){ error('err-' + c.id, 'Responde Sí o No en las dos preguntas de medalla.'); ok = false; }
      else error('err-' + c.id);
    });
    if(radio('relevo') === null){ error('errRelevo', 'Responde Sí o No.'); ok = false; }
    else error('errRelevo');
    if(!$('porraConsent').checked){ error('errConsent', 'Tienes que aceptarlo para participar.'); ok = false; }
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
    const carreras = {};
    CARRERAS.forEach(c => { carreras[c.id] = { top: selects(c.id).map(s => s.value), medalla: radio('med-' + c.id), equipos: radio('eq-' + c.id) }; });
    const datos = {
      nombre: $('porraNombre').value.replace(/\s+/g, ' ').trim(),
      correo: $('porraCorreo').value.trim(),
      carreras, relevo: radio('relevo'),
      consentimiento: $('porraConsent').checked,
      web: $('porraWeb').value
    };
    const btn = $('porraEnviar');
    btn.disabled = true; btn.textContent = 'Enviando…';
    try{
      // texto plano: así el navegador no pide permiso previo a Google y la respuesta se puede leer
      const r = await fetch(PORRA_URL, {method:'POST', body: JSON.stringify(datos)});
      const res = await r.json();
      if(res.ok){
        enviada = datos;
        form.hidden = true; aviso.hidden = true;
        $('porraOk').hidden = false;
        $('porraWhatsapp').href = 'https://wa.me/?text=' + encodeURIComponent(textoCompartir());
        $('porraOk').scrollIntoView({behavior:'smooth', block:'start'});
        cargarClasificacion();
        return;
      }
      if(res.cerrada){ cerrar(); return; }
      error('errEnvio', res.error || 'No se ha podido guardar tu porra. Inténtalo de nuevo.');
    }catch(e){
      error('errEnvio', 'No se ha podido enviar la porra (fallo de conexión). Inténtalo de nuevo en unos segundos.');
    }
    btn.disabled = false; btn.textContent = 'Enviar mi porra';
  }
  function textoCompartir(){
    const sn = b => b ? 'sí' : 'no';
    return 'Mi porra para el Europeo de Cross de Belgrado 🏃\n' +
      CARRERAS.map(c => { const x = enviada.carreras[c.id]; return c.nombre + ': ' + x.top.join(', ') + ' · medalla ' + sn(x.medalla) + ' · equipos ' + sn(x.equipos); }).join('\n') +
      '\nRelevo mixto en el podio: ' + sn(enviada.relevo) + '\nHaz la tuya en https://calledoss.com/porra-europeo';
  }
  function cerrar(){
    form.hidden = true;
    mostrarAviso('La porra está cerrada: se cerró el domingo 13 de diciembre a las 10:00, antes de la primera carrera.', 'cerrada');
  }

  /* ---------- clasificación (nombre, porra y puntos) ---------- */
  function resumen(p){
    const box = el('div', 'clas-porra');
    CARRERAS.forEach(c => {
      const x = p.porra[c.id]; if(!x) return;
      const fila = el('p');
      fila.appendChild(el('b', '', c.nombre + ': '));
      fila.appendChild(document.createTextNode(x.top.map((n, i) => (i + 1) + '. ' + n).join(' · ')));
      fila.appendChild(el('span', 'clas-med', 'Medalla: ' + (x.medalla ? 'sí' : 'no') + ' · Equipos: ' + (x.equipos ? 'sí' : 'no')));
      box.appendChild(fila);
    });
    const r = el('p'); r.appendChild(el('b', '', 'Relevo mixto: ')); r.appendChild(document.createTextNode(p.relevo ? 'entre los tres primeros' : 'fuera del podio'));
    box.appendChild(r);
    return box;
  }
  async function cargarClasificacion(){
    const nota = $('clasNota'), lista = $('clasLista');
    if(!PORRA_URL){ nota.textContent = 'Todavía no hay porras.'; return; }
    try{
      const r = await fetch(PORRA_URL + '?accion=clasificacion&t=' + Date.now());
      const d = await r.json();
      if(!d.ok) throw new Error();
      lista.innerHTML = '';
      if(!d.porras.length){ nota.textContent = 'Todavía no hay porras. ¡Sé la primera persona!'; return; }
      nota.textContent = d.total + (d.total === 1 ? ' porra' : ' porras') + (d.hay_resultados ? ' · ordenadas por puntos' : ' · los puntos salen cuando haya resultados oficiales; de momento, por orden de envío');
      d.porras.forEach((p, i) => {
        const li = el('li', 'clas-item');
        const det = el('details');
        const sum = el('summary');
        sum.appendChild(el('span', 'clas-pos', String(i + 1)));
        sum.appendChild(el('span', 'clas-nombre', p.nombre));
        if(p.puntos != null) sum.appendChild(el('span', 'clas-pts', p.puntos + ' pts'));
        det.appendChild(sum);
        det.appendChild(resumen(p));
        li.appendChild(det);
        lista.appendChild(li);
      });
    }catch(e){
      nota.textContent = 'No se ha podido cargar la clasificación. Vuelve a intentarlo en un rato.';
    }
  }


  /* ---------- resultados oficiales (porra_europeo_cross.json, rama datos; se rellena carrera a carrera) ---------- */
  async function cargarResultados(){
    const bases = ['https://calledoss-panel.kermantxo.workers.dev/data/', 'https://raw.githubusercontent.com/kermantxo/calledoss/datos/'];
    let d = null;
    for(const b of bases){
      try{ const r = await fetch(b + 'porra_europeo_cross.json?t=' + Math.floor(Date.now() / 60000), {cache:'no-store'}); if(r.ok){ d = await r.json(); break; } }catch(e){}
    }
    const res = d && d.resultados;
    if(!res) return;
    const grid = $('porraResGrid');
    grid.innerHTML = '';
    const sn = v => v === true ? 'sí' : v === false ? 'no' : 'pendiente';
    CARRERAS.forEach(c => {
      const o = (res.carreras || {})[c.id];
      const col = el('div', 'porra-res-col');
      col.appendChild(el('h3', '', c.nombre));
      if(!o || !o.top){ col.appendChild(el('p', 'porra-nota', 'Pendiente')); grid.appendChild(col); return; }
      const ol = el('ol');
      o.top.forEach(n => ol.appendChild(el('li', '', n)));
      col.appendChild(ol);
      col.appendChild(el('p', 'porra-nota', 'Medalla individual: ' + sn(o.medalla) + ' · Medalla por equipos: ' + sn(o.equipos)));
      grid.appendChild(col);
    });
    const rel = el('div', 'porra-res-col');
    rel.appendChild(el('h3', '', 'Relevo mixto'));
    rel.appendChild(el('p', '', res.relevo === true ? 'España, entre los tres primeros' : res.relevo === false ? 'España, fuera de los tres primeros' : 'Pendiente'));
    grid.appendChild(rel);
    $('porraResFuente').textContent = 'Clasificación oficial de European Athletics' + (d.actualizado ? ' · actualizado el ' + new Date(d.actualizado).toLocaleString('es-ES', {day:'numeric', month:'long', hour:'2-digit', minute:'2-digit', timeZone:'Europe/Madrid'}) : '') + '. Los puntos se recalculan solos unos minutos después.';
    $('porraRes').hidden = false;
  }

  /* ---------- arranque ---------- */
  cargarResultados();
  cargarClasificacion();
  if(new Date() >= CIERRE){ cerrar(); return; }
  montar();
  if(!PORRA_URL) mostrarAviso('La porra abre en breve: ya puedes ver las carreras y los atletas, pero todavía no acepta envíos.', 'info');
  form.hidden = false;
  form.addEventListener('submit', enviar);
  const falta = CIERRE - new Date();
  if(falta < 2147483647) setTimeout(cerrar, falta);
})();
