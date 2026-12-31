/* Clasificación completa dentro de la página de la carrera (cuando la página solo enseña el podio).
   La escribe el proceso automático en la rama «datos»: completa/<id>.json. Se carga al abrir el desplegable,
   con un buscador por nombre o club. Hombres primero. */
(function(){
  var box = document.querySelector('details.clasif-completa');
  if(!box) return;
  var en = document.documentElement.lang === 'en';
  var body = box.querySelector('.clasif-body'), cargado = false;
  function esc(s){ return String(s == null ? '' : s).replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function norm(s){ return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
  function pintar(d){
    var evs = (d.events || []).slice().sort(function(a, b){ return (a.sex === 'M' ? 0 : 1) - (b.sex === 'M' ? 0 : 1); });
    var html = '<input type="search" class="clasif-buscar" placeholder="' + (en ? 'Search by name or club' : 'Busca por nombre o club') + '">';
    evs.forEach(function(e){
      html += '<h3>' + (e.sex === 'M' ? (en ? 'Men' : 'Hombres') : (en ? 'Women' : 'Mujeres')) + ' <small>· ' + e.rows.length + '</small></h3>' +
        '<div class="clasif-tabla"><table><thead><tr><th>#</th><th>' + (en ? 'Name' : 'Nombre') + '</th><th>' + (en ? 'Club / town' : 'Club / localidad') + '</th><th>' + (en ? 'Time' : 'Tiempo') + '</th></tr></thead><tbody>' +
        e.rows.map(function(r){ return '<tr data-q="' + esc(norm(r.name + ' ' + (r.club || ''))) + '"><td>' + esc(r.pos) + '</td><td>' + esc(r.name) + '</td><td>' + esc(r.club || '') + '</td><td>' + esc(r.mark) + '</td></tr>'; }).join('') +
        '</tbody></table></div>';
    });
    html += '<p class="data-note">' + (d.final ? (en ? 'Official timing.' : 'Cronometraje oficial.') : (en ? 'Provisional: updating as runners finish.' : 'Provisional: se actualiza según llegan los corredores.')) + '</p>';
    body.innerHTML = html;
    var q = body.querySelector('.clasif-buscar');
    q.addEventListener('input', function(){
      var v = norm(q.value.trim());
      body.querySelectorAll('tbody tr').forEach(function(tr){ tr.hidden = !!v && tr.getAttribute('data-q').indexOf(v) < 0; });
    });
  }
  box.addEventListener('toggle', function(){
    if(!box.open || cargado) return;
    cargado = true;
    fetch('https://calledoss-panel.kermantxo.workers.dev/data/completa/' + box.getAttribute('data-id') + '.json?t=' + Math.floor(Date.now() / 60000))
      .then(function(r){ if(!r.ok) throw 0; return r.json(); })
      .then(pintar)
      .catch(function(){ cargado = false; body.textContent = en ? 'The full results are not available yet.' : 'La clasificación completa todavía no está disponible.'; });
  });
})();
