/**
 * PORRA EUROPEO DE CROSS · Calledoss — programa de la hoja de Google (Apps Script). Gratis, sin anuncios.
 * Campeonato de Europa de Cross, Belgrado, domingo 13 de diciembre de 2026.
 *
 * Qué hace:
 *  1. Recibe cada porra que se envía desde calledoss.com/porra-europeo y la apunta en la pestaña «Porras»
 *     (fecha y hora, nombre, correo y todas las elecciones). Un mismo correo solo puede participar una vez
 *     y no se repiten nombres. Después del cierre (domingo 13 a las 10:00) ya no se aceptan porras.
 *  2. Da a la web la clasificación pública: SOLO el nombre, la porra y los puntos. Los correos no salen nunca
 *     de esta hoja.
 *  3. Cuando Calledoss publica los resultados (porra_europeo_cross.json), calcula los puntos.
 *     Puntos por carrera individual: 3 por cada español en su puesto exacto entre los tres primeros españoles,
 *     1 si está entre los tres primeros españoles pero en otro puesto, 2 por acertar si hay medalla
 *     individual española (sí/no) y 2 por acertar si España gana medalla por equipos (sí/no).
 *     Relevo mixto: 2 por acertar si España queda entre los tres primeros equipos (sí/no). Máximo 80.
 *     Empate: gana quien envió antes la porra.
 *
 * Cómo se instala (una sola vez): ver porra-google/INSTRUCCIONES.md (apartado «Porra Europeo de Cross»).
 */

const CONFIG = {
  DATOS: [
    'https://calledoss-panel.kermantxo.workers.dev/data/porra_europeo_cross.json',
    'https://raw.githubusercontent.com/kermantxo/calledoss/datos/porra_europeo_cross.json'
  ],
  CIERRE: new Date('2026-12-13T10:00:00+01:00'),
  HOJA_PORRAS: 'Porras',
  // Correo al que llega un aviso con cada porra nueva (vacío = no se avisa). Google deja enviar unos 100 al día.
  AVISAR_A: ''
};

// Convocatoria oficial de la RFEA (24/11/2026). Mismo orden y nombres que la web.
const CARRERAS = [
  { id: 'abs_m', nombre: 'Absoluto hombres', atletas: ['Adrià Ceballos', 'Miguel Ángel Chazarra', 'Ilias Fifa', 'Rodrigue Kwizera', 'Thierry Ndikumwenayo', 'Abdessamad Oukhelfen'] },
  { id: 'abs_f', nombre: 'Absoluto mujeres', atletas: ['María Forero', 'Carla Gallardo', 'Idaira Prieto', 'Carolina Robles', 'Marta Serrano', 'Ángela Viciosa'] },
  { id: 'u23_m', nombre: 'Sub-23 hombres', atletas: ['Manex Cívico', 'Mesfin Escamilla', 'Óscar Gaitán', 'Rubén Leonardo', 'Pedro Viciosa', 'Aleix Vives'] },
  { id: 'u23_f', nombre: 'Sub-23 mujeres', atletas: ['Candela Blázquez', 'Andrea Buenavida', 'Emma Méndez', 'Silvia Rey', 'Àmbar Tomàs', 'María Viciosa'] },
  { id: 'u20_m', nombre: 'Sub-20 hombres', atletas: ['Adrià Boyano', 'Teo de Frutos', 'Álvaro González', 'Alejandro Ibáñez', 'Alejandro Muñoz', 'Álex Sierpes'] },
  { id: 'u20_f', nombre: 'Sub-20 mujeres', atletas: ['Rocío García', 'Sandra González', 'Claudia Gutiérrez', 'Debritu Paniagua', 'Demeku Paniagua', 'Mara Rolli'] }
];

function cabecera_() {
  const c = ['Fecha y hora', 'Nombre', 'Correo'];
  CARRERAS.forEach(r => c.push(r.nombre + ' 1º', r.nombre + ' 2º', r.nombre + ' 3º', r.nombre + ' · medalla individual', r.nombre + ' · medalla por equipos'));
  c.push('Relevo mixto · entre los 3 primeros', 'Puntos');
  return c;
}
const N_COL = 3 + CARRERAS.length * 5 + 2;

/* ---------- 1. Instalar: crea la pestaña ---------- */
function instalar() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sh = hoja_(CONFIG.HOJA_PORRAS);
  if (sh.getLastRow() === 0) {
    const cab = cabecera_();
    sh.appendRow(cab);
    sh.getRange(1, 1, 1, cab.length).setFontWeight('bold');
    sh.setFrozenRows(1);
    sh.getRange('A:A').setNumberFormat('dd/mm/yyyy hh:mm:ss');
  }
  ss.setSpreadsheetTimeZone('Europe/Madrid');
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('apuntarPuntos').timeBased().everyMinutes(10).create();
}

function hoja_(nombre) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  return ss.getSheetByName(nombre) || ss.insertSheet(nombre);
}
function respuesta_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
function norm_(s) {
  return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
}

/* ---------- 2. Recibir una porra ---------- */
function doPost(e) {
  let p;
  try { p = JSON.parse(e.postData.contents); } catch (err) { return respuesta_({ ok: false, error: 'Datos no válidos.' }); }
  if (p.web) return respuesta_({ ok: true });  // casilla trampa para robots
  if (new Date() >= CONFIG.CIERRE) return respuesta_({ ok: false, cerrada: true, error: 'La porra se cerró el domingo 13 de diciembre a las 10:00.' });

  const nombre = String(p.nombre || '').replace(/\s+/g, ' ').trim();
  if (nombre.length < 2 || nombre.length > 30 || /[<>@]/.test(nombre)) return respuesta_({ ok: false, error: 'Escribe un nombre de 2 a 30 letras (sin @). Es lo que saldrá en la clasificación.' });
  const correo = String(p.correo || '').trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(correo) || correo.length > 120) return respuesta_({ ok: false, error: 'El correo no es válido.' });
  if (p.consentimiento !== true) return respuesta_({ ok: false, error: 'Falta aceptar el uso del correo y del nombre para la porra.' });

  const fila = [new Date(), nombre, correo];
  for (const r of CARRERAS) {
    const c = (p.carreras || {})[r.id] || {};
    const top = Array.isArray(c.top) ? c.top.map(String) : [];
    if (top.length !== 3 || top.some(x => r.atletas.indexOf(x) < 0)) return respuesta_({ ok: false, error: 'Elige tres atletas de la lista en ' + r.nombre + '.' });
    if (new Set(top).size !== 3) return respuesta_({ ok: false, error: 'No se puede repetir atleta en ' + r.nombre + '.' });
    if (typeof c.medalla !== 'boolean' || typeof c.equipos !== 'boolean') return respuesta_({ ok: false, error: 'Responde las preguntas de medalla en ' + r.nombre + '.' });
    fila.push(top[0], top[1], top[2], c.medalla ? 'Sí' : 'No', c.equipos ? 'Sí' : 'No');
  }
  if (typeof p.relevo !== 'boolean') return respuesta_({ ok: false, error: 'Responde la pregunta del relevo mixto.' });
  fila.push(p.relevo ? 'Sí' : 'No', '');

  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = hoja_(CONFIG.HOJA_PORRAS);
    const n = sh.getLastRow();
    const prev = n > 1 ? sh.getRange(2, 2, n - 1, 2).getValues() : [];
    if (prev.some(x => String(x[1]).toLowerCase() === correo)) return respuesta_({ ok: false, repetido: true, error: 'Este correo ya ha participado en la Porra del Europeo de Cross.' });
    if (prev.some(x => norm_(x[0]) === norm_(nombre))) return respuesta_({ ok: false, error: 'Ya hay alguien con el nombre «' + nombre + '». Elige otro (por ejemplo, añade tu apellido o tu pueblo).' });
    sh.appendRow(fila);
    SpreadsheetApp.flush();
  } finally {
    lock.releaseLock();
  }
  CacheService.getScriptCache().remove('clasificacion');
  if (CONFIG.AVISAR_A) {
    try {
      const total = hoja_(CONFIG.HOJA_PORRAS).getLastRow() - 1;
      MailApp.sendEmail(CONFIG.AVISAR_A, 'Porra Europeo de Cross: nueva porra (' + total + ')',
        'Nueva porra de ' + nombre + ' (' + correo + ')\nPorras recibidas hasta ahora: ' + total + '\n' + SpreadsheetApp.getActiveSpreadsheet().getUrl());
    } catch (err) { /* sin aviso, pero la porra queda guardada */ }
  }
  return respuesta_({ ok: true });
}

/* ---------- 3. Clasificación pública (sin correos) ---------- */
function resultados_() {
  const cache = CacheService.getScriptCache();
  const g = cache.get('resultados');
  if (g) return JSON.parse(g);
  for (const url of CONFIG.DATOS) {
    try {
      const r = UrlFetchApp.fetch(url + '?t=' + Date.now(), { muteHttpExceptions: true });
      if (r.getResponseCode() !== 200) continue;
      const d = JSON.parse(r.getContentText());
      const res = (d && d.resultados) || null;
      cache.put('resultados', JSON.stringify(res), 300);
      return res;
    } catch (e) { /* siguiente dirección */ }
  }
  return null;
}

// res.carreras[id] = { top: [3 nombres] | null, medalla: true/false/null, equipos: true/false/null }; res.relevo = true/false/null
function puntosFila_(r, res) {
  if (!res) return null;
  let pts = 0;
  CARRERAS.forEach((c, k) => {
    const o = (res.carreras || {})[c.id];
    if (!o) return;
    const base = 3 + k * 5;
    const top = [r[base], r[base + 1], r[base + 2]].map(norm_);
    if (Array.isArray(o.top) && o.top.length) {
      const ok = o.top.map(norm_);
      top.forEach((n, i) => { if (ok[i] === n) pts += 3; else if (ok.indexOf(n) >= 0) pts += 1; });
    }
    if (typeof o.medalla === 'boolean' && (r[base + 3] === 'Sí') === o.medalla) pts += 2;
    if (typeof o.equipos === 'boolean' && (r[base + 4] === 'Sí') === o.equipos) pts += 2;
  });
  if (typeof res.relevo === 'boolean' && (r[3 + CARRERAS.length * 5] === 'Sí') === res.relevo) pts += 2;
  return pts;
}

function clasificacion_() {
  const sh = hoja_(CONFIG.HOJA_PORRAS);
  const n = sh.getLastRow();
  const v = n > 1 ? sh.getRange(2, 1, n - 1, N_COL).getValues() : [];
  const res = resultados_();
  const lista = v.map(r => {
    const porra = {};
    CARRERAS.forEach((c, k) => {
      const b = 3 + k * 5;
      porra[c.id] = { top: [r[b], r[b + 1], r[b + 2]], medalla: r[b + 3] === 'Sí', equipos: r[b + 4] === 'Sí' };
    });
    return { nombre: r[1], enviada: new Date(r[0]).getTime(), porra: porra, relevo: r[3 + CARRERAS.length * 5] === 'Sí', puntos: puntosFila_(r, res) };
  });
  lista.sort((a, b) => ((b.puntos || 0) - (a.puntos || 0)) || (a.enviada - b.enviada));
  return { ok: true, abierta: new Date() < CONFIG.CIERRE, hay_resultados: !!res, total: lista.length, porras: lista.map(x => ({ nombre: x.nombre, porra: x.porra, relevo: x.relevo, puntos: x.puntos })) };
}

function doGet(e) {
  if (e && e.parameter && e.parameter.accion === 'clasificacion') {
    const cache = CacheService.getScriptCache();
    const g = cache.get('clasificacion');
    if (g) return ContentService.createTextOutput(g).setMimeType(ContentService.MimeType.JSON);
    const out = JSON.stringify(clasificacion_());
    try { cache.put('clasificacion', out, 60); } catch (err) { /* demasiado grande para la caché: se calcula cada vez */ }
    return ContentService.createTextOutput(out).setMimeType(ContentService.MimeType.JSON);
  }
  return respuesta_({ ok: true, porra: 'Porra Europeo de Cross · Calledoss', abierta: new Date() < CONFIG.CIERRE });
}

/* ---------- 4. Puntos en la hoja (cada 10 minutos) ---------- */
function apuntarPuntos() {
  const res = resultados_();
  if (!res) return;
  const sh = hoja_(CONFIG.HOJA_PORRAS);
  const n = sh.getLastRow();
  if (n < 2) return;
  const v = sh.getRange(2, 1, n - 1, N_COL).getValues();
  sh.getRange(2, N_COL, v.length, 1).setValues(v.map(r => [puntosFila_(r, res)]));
}
