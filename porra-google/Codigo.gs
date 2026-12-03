/**
 * PORRA VALENCIA · Calledoss — programa de la hoja de Google (Apps Script). Gratis, sin anuncios.
 *
 * Qué hace:
 *  1. Recibe cada porra que se envía desde calledoss.com/porra y la apunta en la pestaña «Porras»
 *     (fecha y hora, correo y las seis elecciones). Un mismo correo solo puede participar una vez y,
 *     después del domingo 6 de diciembre a las 8:00, ya no se aceptan porras.
 *  2. Cada 10 minutos mira el archivo de datos de Calledoss (porra_valencia.json). Cuando ya tiene los
 *     resultados oficiales, escribe el podio español en «Resultados oficiales», calcula los puntos de
 *     cada porra y ordena la pestaña «Clasificación».
 *     Puntos: 3 por acertar un atleta en su puesto exacto; 1 por acertar un atleta del podio español
 *     en otro puesto. Máximo 18. Empate: gana quien envió antes la porra.
 *
 * Cómo se instala (una sola vez): ver porra-google/INSTRUCCIONES.md
 */

const CONFIG = {
  DATOS: [
    'https://calledoss-panel.kermantxo.workers.dev/data/porra_valencia.json',
    'https://raw.githubusercontent.com/kermantxo/calledoss/datos/porra_valencia.json'
  ],
  CIERRE: new Date('2026-12-06T08:00:00+01:00'),
  HOJA_PORRAS: 'Porras',
  HOJA_RESULTADOS: 'Resultados oficiales',
  HOJA_CLASIFICACION: 'Clasificación',
  // Correo al que llega un aviso con cada porra nueva (vacío = no se avisa). Google deja enviar unos 100 al día.
  AVISAR_A: ''
};

const CABECERA = ['Fecha y hora', 'Correo',
  'Masculino 1º', 'Masculino 2º', 'Masculino 3º',
  'Femenino 1º', 'Femenino 2º', 'Femenino 3º',
  'Puntos masculino', 'Puntos femenino', 'Puntos total'];

/* ---------- 1. Instalar: crea las pestañas y la comprobación de resultados cada 10 minutos ---------- */
function instalar() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const porras = hoja_(CONFIG.HOJA_PORRAS);
  if (porras.getLastRow() === 0) {
    porras.appendRow(CABECERA);
    porras.getRange(1, 1, 1, CABECERA.length).setFontWeight('bold');
    porras.setFrozenRows(1);
    porras.getRange('A:A').setNumberFormat('dd/mm/yyyy hh:mm:ss');
    porras.getRange('B:H').setNumberFormat('@');
  }
  hoja_(CONFIG.HOJA_RESULTADOS);
  hoja_(CONFIG.HOJA_CLASIFICACION);
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('actualizarResultados').timeBased().everyMinutes(10).create();
  ss.setSpreadsheetTimeZone('Europe/Madrid');
  actualizarResultados();
}

function hoja_(nombre) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  return ss.getSheetByName(nombre) || ss.insertSheet(nombre);
}

function respuesta_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

/* ---------- datos de Calledoss (lista de atletas y resultados oficiales) ---------- */
function datos_() {
  const cache = CacheService.getScriptCache();
  const guardado = cache.get('datos');
  if (guardado) return JSON.parse(guardado);
  for (const url of CONFIG.DATOS) {
    try {
      const r = UrlFetchApp.fetch(url + '?t=' + Date.now(), { muteHttpExceptions: true });
      if (r.getResponseCode() !== 200) continue;
      const d = JSON.parse(r.getContentText());
      if (d && d.entry_list) {
        cache.put('datos', JSON.stringify(d), 300);
        return d;
      }
    } catch (e) { /* probamos la siguiente dirección */ }
  }
  return null;
}

/* ---------- 2. Recibir una porra desde calledoss.com/porra ---------- */
function doPost(e) {
  let p;
  try { p = JSON.parse(e.postData.contents); } catch (err) { return respuesta_({ ok: false, error: 'Datos no válidos.' }); }
  if (p.web) return respuesta_({ ok: true });  // casilla trampa para robots: se ignora sin decir nada
  if (new Date() >= CONFIG.CIERRE) return respuesta_({ ok: false, cerrada: true, error: 'La porra se cerró el domingo 6 de diciembre a las 8:00.' });

  const correo = String(p.correo || '').trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(correo) || correo.length > 120) return respuesta_({ ok: false, error: 'El correo no es válido.' });
  if (p.consentimiento !== true) return respuesta_({ ok: false, error: 'Falta aceptar el uso del correo para la porra.' });

  const d = datos_();
  if (!d) return respuesta_({ ok: false, error: 'Ahora mismo no se puede comprobar la lista oficial de atletas. Inténtalo dentro de unos minutos.' });
  const lista = { masculino: (d.entry_list.masculino || []).map(a => a.nombre), femenino: (d.entry_list.femenino || []).map(a => a.nombre) };
  const m = Array.isArray(p.masculino) ? p.masculino.map(String) : [];
  const f = Array.isArray(p.femenino) ? p.femenino.map(String) : [];
  for (const [sel, ok, cat] of [[m, lista.masculino, 'masculina'], [f, lista.femenino, 'femenina']]) {
    if (sel.length !== 3 || sel.some(x => ok.indexOf(x) < 0)) return respuesta_({ ok: false, error: 'Elige tres atletas de la lista en la categoría ' + cat + '.' });
    if (new Set(sel).size !== 3) return respuesta_({ ok: false, error: 'No se puede repetir atleta en la categoría ' + cat + '.' });
  }

  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = hoja_(CONFIG.HOJA_PORRAS);
    const n = sh.getLastRow();
    const correos = n > 1 ? sh.getRange(2, 2, n - 1, 1).getValues().map(r => String(r[0]).toLowerCase()) : [];
    if (correos.indexOf(correo) >= 0) return respuesta_({ ok: false, repetido: true, error: 'Este correo ya ha participado en la Porra Valencia.' });
    sh.appendRow([new Date(), correo].concat(m, f, ['', '', '']));
    SpreadsheetApp.flush();
  } finally {
    lock.releaseLock();
  }
  if (CONFIG.AVISAR_A) {
    try {  // si falla el aviso (p. ej. se acaba el cupo diario de Google), la porra ya está guardada
      const total = hoja_(CONFIG.HOJA_PORRAS).getLastRow() - 1;
      MailApp.sendEmail(CONFIG.AVISAR_A, 'Porra Valencia: nueva porra (' + total + ')',
        'Nueva porra de ' + correo + '\n\n' +
        'Masculino: 1º ' + m[0] + ', 2º ' + m[1] + ', 3º ' + m[2] + '\n' +
        'Femenino: 1º ' + f[0] + ', 2º ' + f[1] + ', 3º ' + f[2] + '\n\n' +
        'Porras recibidas hasta ahora: ' + total + '\n' + SpreadsheetApp.getActiveSpreadsheet().getUrl());
    } catch (err) { /* sin aviso, pero la porra queda guardada */ }
  }
  return respuesta_({ ok: true });
}

/* Para comprobar que el programa está publicado: abre la dirección de la aplicación web en el navegador. */
function doGet() {
  return respuesta_({ ok: true, porra: 'Porra Valencia · Calledoss', abierta: new Date() < CONFIG.CIERRE });
}

/* ---------- 3. Resultados oficiales y puntos (cada 10 minutos) ---------- */
function norm_(s) {
  return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ').trim();
}

function puntos_(eleccion, podio) {
  // podio: los 3 nombres oficiales en orden (el de la entry list cuando se ha podido casar)
  const p = podio.map(norm_);
  let pts = 0;
  eleccion.forEach((nombre, i) => {
    const k = norm_(nombre);
    if (!k) return;
    if (p[i] === k) pts += 3;
    else if (p.indexOf(k) >= 0) pts += 1;
  });
  return pts;
}

function actualizarResultados() {
  const d = datos_();
  const res = d && d.resultados;
  const hr = hoja_(CONFIG.HOJA_RESULTADOS);
  hr.clear();
  if (!res || res.estado !== 'oficial' || !res.masculino || !res.femenino) {
    hr.getRange(1, 1, 2, 1).setValues([
      [d ? 'Resultados oficiales pendientes: todavía no hay clasificación oficial con los tres primeros españoles de cada categoría.'
         : 'No se ha podido leer el archivo de datos de Calledoss. Se volverá a intentar en 10 minutos.'],
      ['Última comprobación: ' + Utilities.formatDate(new Date(), 'Europe/Madrid', 'dd/MM/yyyy HH:mm')]]);
    return;
  }
  const filas = [['Categoría', 'Puesto español', 'Atleta (clasificación oficial)', 'Nombre en la entry list', 'Puesto en la general', 'Marca']];
  [['Masculino', res.masculino], ['Femenino', res.femenino]].forEach(([cat, podio]) => {
    podio.forEach(a => filas.push([cat, a.puesto, a.nombre, a.nombre_lista || '(no está en la entry list)', a.pos_general, a.marca]));
  });
  filas.push(['Fuente', res.fuente || '', res.url || '', '', '', '']);
  hr.getRange(1, 1, filas.length, 6).setValues(filas);
  hr.getRange(1, 1, 1, 6).setFontWeight('bold');

  const podioM = res.masculino.map(a => a.nombre_lista || a.nombre);
  const podioF = res.femenino.map(a => a.nombre_lista || a.nombre);
  const sh = hoja_(CONFIG.HOJA_PORRAS);
  const n = sh.getLastRow();
  if (n < 2) return;
  const v = sh.getRange(2, 1, n - 1, 8).getValues();
  const pts = v.map(r => {
    const pm = puntos_(r.slice(2, 5), podioM), pf = puntos_(r.slice(5, 8), podioF);
    return [pm, pf, pm + pf];
  });
  sh.getRange(2, 9, pts.length, 3).setValues(pts);

  // Clasificación: más puntos primero; si empatan, gana quien envió antes la porra
  const clas = v.map((r, i) => [r[0], r[1], pts[i][0], pts[i][1], pts[i][2]])
    .sort((a, b) => (b[4] - a[4]) || (new Date(a[0]) - new Date(b[0])));
  const hc = hoja_(CONFIG.HOJA_CLASIFICACION);
  hc.clear();
  const out = [['Puesto', 'Correo', 'Puntos masculino', 'Puntos femenino', 'Puntos total', 'Enviada']]
    .concat(clas.map((c, i) => [i + 1, c[1], c[2], c[3], c[4], c[0]]));
  hc.getRange(1, 1, out.length, 6).setValues(out);
  hc.getRange(1, 1, 1, 6).setFontWeight('bold');
  hc.getRange(2, 6, Math.max(1, out.length - 1), 1).setNumberFormat('dd/mm/yyyy hh:mm:ss');
}
