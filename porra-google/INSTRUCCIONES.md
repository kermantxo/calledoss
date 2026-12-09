# Porra Valencia: cómo crear la hoja de Google (una sola vez, unos 5 minutos)

1. Entra en https://sheets.new con tu cuenta de Google. Se abre una hoja nueva. Ponle de nombre «Porra Valencia 2026».
2. Menú **Extensiones → Apps Script**. Se abre otra pestaña con un archivo llamado `Código.gs`.
3. Borra lo que haya y pega todo el contenido de `porra-google/Codigo.gs`. Pulsa el icono del disquete (Guardar).
4. Arriba, en el desplegable de funciones, elige **instalar** y pulsa **Ejecutar**.
   Google pedirá permiso («Revisar permisos» → tu cuenta → «Configuración avanzada» → «Ir a … (no seguro)» → «Permitir»).
   Sale ese aviso porque el programa es tuyo y no está revisado por Google; es normal.
5. Botón azul **Implementar → Nueva implementación**. En el engranaje elige **Aplicación web**.
   - Ejecutar como: **Yo**
   - Quién tiene acceso: **Cualquier usuario**
   Pulsa **Implementar** y copia la «URL de la aplicación web» (acaba en `/exec`).
6. Pásale esa dirección a Claude: la pone en la web y la porra queda abierta.

La hoja tendrá tres pestañas: **Porras** (cada participación), **Resultados oficiales** (el podio español
cuando se publique) y **Clasificación** (ordenada por puntos). Para tenerla en Excel: Archivo → Descargar → Microsoft Excel.

Si un día cambias el programa, hay que hacer **Implementar → Gestionar implementaciones → Editar → Nueva versión**
para que la web use la versión nueva (la dirección no cambia).

---

# Porra Europeo de Cross: cómo crear su hoja de Google (una sola vez, unos 5 minutos)

Es igual que la de Valencia, pero con una hoja nueva y otro programa:

1. Entra en https://sheets.new. Ponle de nombre «Porra Europeo de Cross 2026».
2. Menú **Extensiones → Apps Script**. Borra lo que haya en `Código.gs` y pega todo el contenido de
   `porra-google/Europeo-cross.gs`.
3. Si quieres un correo con cada porra nueva, escribe tu correo entre las comillas de `AVISAR_A: ''`.
   Pulsa el disquete (Guardar).
4. En el desplegable de funciones elige **instalar** y pulsa **Ejecutar** (acepta los permisos como en Valencia).
5. **Implementar → Nueva implementación → Aplicación web**. Ejecutar como: **Yo**. Quién tiene acceso: **Cualquier usuario**.
   Pulsa **Implementar** y copia la dirección que acaba en `/exec`.
6. Pásale esa dirección a Claude: la pone en porra-europeo.js (PORRA_URL) y la porra queda abierta.

En la pestaña **Porras** verás cada participación con su correo (solo tú). La web solo enseña el nombre,
la porra y los puntos. Los puntos los calcula la hoja cuando Calledoss publica los resultados
(porra_europeo_cross.json en la rama datos).
