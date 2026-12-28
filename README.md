# Moneta · carruseles

Plantilla y flujo de producción diaria de los carruseles de Instagram de Moneta.

## El flujo

Tres agentes corren solos de lunes a viernes, hora de Ciudad de México. Se pasan el trabajo por la base de Notion de piezas.

| Hora | Agente | Toma | Deja |
|---|---|---|---|
| 5:15 | Info (`prompts/1-info.md`) | Noticias de 24 a 72 horas e inventario | Piezas en «Por verificar», con su ficha JSON |
| 6:20 | Verificador (`prompts/2-verificador.md`) | «Por verificar» | «Verificada», «Corregida» o «Rechazada», con su nota |
| 7:25 | Diseño (`prompts/3-diseno.md`) | «Verificada» y «Corregida» | PNG y PDF en Google Drive («Moneta · Carruseles»), pieza en «Diseñada» |

Andrés revisa el PDF y, si la aprueba, cambia la pieza a «Lista». El publicador hace el resto.

## Publicar en Instagram

`.github/workflows/publicar-instagram.yml` corre cada 30 minutos, de 7:00 a 22:30 (CDMX), y con el botón «Run workflow».

1. Busca en Notion la primera pieza en «Lista» a la que ya le toca (respeta la fecha de «Publicar»; con solo fecha, desde las 9:00).
2. Vuelve a dibujar sus láminas desde la ficha final con `moneta.py`, las pasa a JPEG y las sube a la rama `publicados`.
3. Publica el carrusel en @moneta.negocios con la API oficial de Instagram, con el caption de la ficha y sus fuentes.
4. Pasa la pieza a «Publicada» y deja el enlace en «Notas». Si algo falla, la regresa a «Diseñada» con la razón.

Publica una pieza por corrida, como máximo 10 láminas. «Solo simular» dibuja y muestra el caption sin publicar nada.

Usa la API de Instagram con inicio de sesión de Facebook (graph.facebook.com). Secretos de Actions: `IG_TOKEN` (token de usuario del sistema de Meta, empieza con EAA y no caduca) y `NOTION_TOKEN`. Variables opcionales: `IG_USUARIO` (por defecto `moneta.negocios`) e `IG_USER_ID` (si el token no encuentra la cuenta por su página de Facebook).

## Cómo aprende Moneta

Metas, tablero, lecciones y experimentos viven en Notion, en «Moneta · Objetivos y aprendizaje».

1. **Medir.** `publicar/moneta_estadisticas.py` (workflow «Moneta · estadísticas de Instagram», diario 2:10) escribe los números de cada post en su fila a las 48 horas y a los 7 días, pone al día el Tablero y cierra experimentos. Mientras la mediana de la cuenta no llegue a 100 vistas, el Índice se queda vacío, porque sería ruido. El token `IG_TOKEN` necesita además `instagram_manage_insights`; se revisa con «Run workflow» en modo «verificar». Los posts que ya tenían más de 7 días en la primera corrida quedan con sus números de ese día.
2. **Recordar (RAG).** Antes de elegir temas, Info recupera de Notion lo que le toca: lecciones vigentes de su sección, las ganadoras por Índice, lo parecido que ya salió y los experimentos abiertos. Es búsqueda por campos y texto, sin vectores: con decenas de piezas es más exacta y no cuesta. Conviene pasar a vectores cuando haya unas 200 publicadas.
3. **Evaluar (evals).** (a) `moneta.py revisar`, reglas sin IA. (b) El verificador confirma cada cifra. (c) El verificador califica de 1 a 5 (Rúbrica) y apuesta el Índice (Apuesta). (d) Cada semana la apuesta se compara con el resultado real.
4. **Corregir.** El analista (`prompts/4-analista.md`, lunes) escribe hasta dos lecciones con evidencia. No cambia prompts: los propone.

**Selección automática (apagada).** Con la variable `MONETA_AUTO` = `si`, si no hay nada en «Lista», el publicador toma una pieza «Diseñada» al día con Rúbrica de 4 o más (`MONETA_RUBRICA_MIN`). Sin esa variable solo sale lo que Andrés pase a «Lista».

## La plantilla

```
python3 moneta.py revisar fichas/AAAA-MM-DD/*.json   # chequeo automático, sin IA
python3 moneta.py disenar fichas/AAAA-MM-DD/*.json   # 8 PNG de 1080 x 1350 por pieza y PDF de revisión
```

- `FICHA.md`: el formato de cada pieza.
- `VOZ.md`: la voz de Moneta, con ejemplos aprobados, la dosis de humor y el carrusel modelo.
- `PORTADAS.md`: el estilo aprobado de portada, la biblioteca de imágenes y los Ganzulfos. Referencias en `assets/referencias/`.
- `moneta.py`: el chequeo y el diseño. Colores, fondos y trajes por sección están en `SECCIONES`.
- `render.js`: el renderizador (Playwright).
- `publicar/publicar.py`: el publicador de Instagram.
- `assets/`: fuentes, dibujos de Ganzulfo y Vulpes, y logos.
- `fichas/ejemplo/`: una ficha de ejemplo («¿Por qué NVIDIA vale tanto?»).
- `salidas/AAAA-MM-DD/<id>/`: los PNG, el caption con fuentes y el PDF de cada pieza; `moneta_revision_AAAA-MM-DD.pdf` junta las del día.

La marca manda: el manual de Moneta está en el proyecto Moneta de claude.ai (`moneta-manual.md`).

## País Lector en Instagram y Facebook

Un publicador aparte para @unpaislector, con su propio token y la **Hoja maestra de producción** de Notion (🌐 País Lector / Producción de contenido). No usa nada de la cuenta de Moneta.

- **Publicar** (`publicar/paislector.py`, workflow «País Lector · publicar en Instagram y Facebook», cada 30 min de 7:15 a 22:45 CDMX): toma las piezas en «Aprobado» cuya fecha de «Publicación» ya llegó (solo fecha = desde las 9:00) y publica en cada red marcada en «Redes»:
  - **IG feed**: «Láminas» (1 a 10, en orden por número: PROD-7_01, PROD-7_02…) con «Caption».
  - **IG story**: cada archivo de «Story» (1080 × 1920) como una story.
  - **Facebook**: las mismas «Láminas» con «Caption Facebook» (vacío = el mismo «Caption»).
  - TikTok, YouTube Shorts, X y WordPress todavía no: se anota en «Notas».
- Al terminar pone el enlace en «Enlace» (el de Instagram, o el de Facebook si no hubo feed), pasa la pieza a «Publicado» y deja los enlaces de cada red en «Notas».
- Si algo falla, la pasa a «Error» con la razón en «Notas» y no reintenta. Cuando la regresas a «Aprobado», sube solo lo que faltó: lo que ya salió queda anotado en la rama `publicados` y no se duplica.
- **Verificar** («Run workflow» con «Solo verificar»): revisa el token, la cuenta, el permiso para publicar, las estadísticas, la página de Facebook y el acceso a Notion. No publica ni escribe nada.
- **Medir** (`publicar/estadisticas.py`, workflow «País Lector · estadísticas de Instagram», diario 7:40): en «Resultados» de cada pieza con enlace de Instagram escribe una línea a las 48 horas y otra a los 7 días (alcance, me gusta, comentarios, guardados, compartidos, vistas, seguidores ganados y visitas al perfil). Instagram no da clics por post. Los domingos a las 8:40 crea un reporte en «Producción de contenido» que compara «Humana» contra «Automática» (columna «Autoría») y secciones. Cada corrida imprime también los números de la cuenta de los últimos 28 días. Con «Run workflow» y «ultimos» (por ejemplo 12) mide los 12 posts más recientes aunque sean viejos, con su tipo (carrusel, imagen o reel) y la primera línea del caption, y al final imprime los 10 con más alcance y los 10 con más guardados + compartidos; con «reporte» marcado, el reporte se arma con esos posts.
- **Revisar reglas** (`publicar/revisar.py`, workflow «País Lector · revisar reglas», lunes 1:35 CDMX, entre el Agente 1 y el Revisor): valida sin IA cada fila en «Por verificar» con las reglas que ya están en las páginas de los agentes (incluidos el número de láminas que pide el molde de cada sección y las secciones sin molde ganador) y escribe «OK» o «Falla: …» en la columna «Reglas» (y el motivo en «Notas», reemplazando el de la corrida anterior en vez de acumularlo). No cambia estados: el Revisor no pasa a Propuesta nada sin «OK». `--seco` solo imprime; `--archivo pruebas/filas_ejemplo.json` revisa filas de un JSON local, sin Notion.

### Cómo aprende el sistema

Cuatro capas, todas sobre la Hoja maestra. La regla de oro no cambia: nada se publica sin «Aprobado» de Andrés.

1. **Datos que se pueden usar.** En los cortes de 48 h y 7 días, `estadisticas.py` llena columnas numéricas en la fila: Views, Alcance, Guardados, Compartidos, Seguidores ganados, Visitas al perfil, % no seguidores, Tasa (guardados + compartidos por cada 1,000 views), Índice y Medido a. A los 7 días las sobrescribe; «Resultados» se queda como historial de texto.
   - **Índice** = views del post entre la mediana de views de sus 10 posts anteriores **del mismo formato** (un carrusel contra carruseles, nunca contra reels; se leen los 60 posts más recientes). Para esos anteriores se usan sus views a 7 días (columna Views con «Medido a» = 7 días) cuando ya existen, y sus views de hoy si no. Compara cada post contra el momento de la cuenta, no contra umbrales fijos. **Las decisiones se toman con el Índice a 7 días**; el de 48 h es señal temprana (y sale bajo, porque se compara contra anteriores ya maduros). Por qué el formato importa: con los 5 reels de octubre en la mediana, «Corazón de perro» (24 mil views, 6.5% no seguidores) salía 2.87; contra carruseles es 0.30.
   - **% no seguidores**: se pide a la API con `breakdown=follow_type` (primero sobre `views`, luego sobre `reach`), post por post: si un post no lo da (por ejemplo, un reel), la columna de ese post se queda vacía y los demás se siguen intentando. **Nunca se estima.** Confirmado con el token real el 18 dic 2026: la API rechaza el desglose por post (`(#100) Incompatible breakdowns (follow_type) for metric (views)`, igual con `reach`), así que hoy la columna se queda vacía en las piezas nuevas. El dato del Reporte 2026 viene de las estadísticas de la app, no de la API; se puede copiar a mano desde la app a los 7 días (es un dato real, no una estimación). En los carruseles de 2026 sigue casi exactamente a los views (correlación de rangos 0.95): es la mejor señal de si Instagram llevó la pieza fuera de la cuenta, y la página viva lo muestra por Motor junto al Índice.
2. **Memoria con divulgación progresiva (sin vectores).** Con `--reporte` (domingos):
   - **Redes · Biblioteca** (base de Notion): una ficha por ganador, top 3 por Motor según el Índice a 7 días (solo Índice de 1.0 o más; manda el Índice, y en empate la más reciente). Las que salen del top se archivan. La vista de la base es el índice corto: Motor, Índice y por qué funcionó (en números; la razón editorial la escribe el Revisor en Lecciones). Se sembró con 11 ganadores de 2026.
   - **Redes · Lecciones** (página): una sección por Motor más «Todas», una línea por lección con fecha. La escriben el Revisor y Andrés; el script no la toca.
   - Regla de lectura de los agentes: primero la lista de la Biblioteca, luego solo 1 o 2 fichas del Motor que van a trabajar y su sección de Lecciones. Nunca todo. Cada pieza declara **Motor** y **Modelo** (relación a su ficha). Se imita la forma, nunca el texto.
3. **Evals.** (a) `revisar.py`, reglas sin IA, antes del Revisor. (b) El Revisor califica con rúbrica 1 a 5 (columna «Rúbrica») y apuesta el Índice que espera («Apuesta»). (c) **Redes · Set dorado del juez**: 10 ganadores y 5 fracasos reales de 2026; cuando cambian las instrucciones del Revisor o del Agente 1, el Revisor los califica sin ver la clave; los ganadores deben sacar 4 o más y los fracasos 2 o menos, o el cambio se revierte. (d) Calibración: cada domingo, Apuesta contra Índice real (error promedio y sesgo) en la página viva.
4. **Cerrar el ciclo.** Cada domingo el script reescribe **Redes · Ganadores y lecciones**: insistir, mantener o soltar por Motor (mínimo 3 posts en 8 semanas; insistir con mediana del Índice de 1.0 o más, soltar debajo de 0.8), calibración del Revisor, diseño (ilustración contra tipografía y por color, columnas «Diseño» y «Color» que anota el Agente 3), experimentos y economía. **Redes · Experimentos**: cada hipótesis con cómo se prueba y mínimo 3 posts (relación «Piezas» con la Hoja); el script la cierra en «Ganó» (mediana del Índice a 7 días de 1.0 o más) o «Perdió». El Agente 1 hace 70% de piezas en Motores de «insistir» y 30% de experimentos.
5. **Economía por unidad.** Los agentes corren con el plan, así que el costo es tiempo y desperdicio. Cada corrida anota una fila en **Redes · Bitácora** (agente, inicio, fin, piezas, páginas abiertas); `estadisticas.py` anota la suya, pero su tiempo no cuenta como minutos de agente. El domingo se calcula minutos de agente por pieza publicada, tasa de aprobación (columna «Decisión de Andrés», que anota el Revisor) y retrabajo («Pasó por Cambios», que marca el Agente 3). Lo mecánico va en scripts; la IA solo para ideas, rúbrica y lecciones.

IDs (variables opcionales si se mueven las bases): `PL_BIBLIOTECA`, `PL_EXPERIMENTOS`, `PL_BITACORA` (data sources) y `PL_GANADORES` (página).

Pruebas sin red: `python3 -m unittest discover -s pruebas -v` (simulan Instagram y Notion). Corren solas en cada push y PR (workflow «Pruebas») y en el de reglas.

MCP: no hace falta por ahora (los agentes usan los conectores de Notion, Drive y Vercel, y el publicador corre en Actions). Tendría sentido si este motor se vende a un cliente: un servidor MCP propio con «medir post», «buscar ganadores» y «validar pieza» (envolviendo `estadisticas.py`, `aprendizaje.py` y `revisar.py`).

- **Secretos:** `PL_IG_TOKEN` (usuario del sistema «Publicador País Lector», con `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement` y `pages_manage_posts`) y `NOTION_TOKEN`. `IG_TOKEN` es de Moneta y este publicador no lo lee.
- **Variables opcionales:** `PL_IG_USUARIO` si la cuenta deja de ser @unpaislector, `PL_FB_PAGE_ID` para fijar la página de Facebook.
- La API no pone música en carruseles (solo en Reels) ni guarda borradores; el borrador es la Hoja maestra antes de «Aprobado».

## LinkedIn (perfil personal de Andrés)

Un publicador aparte para el perfil personal de Andrés, con su propia tabla **Posts de LinkedIn** en Notion (🧠 Sistema Andrés / LinkedIn · Andrés Rendón). No usa nada de Moneta ni de País Lector.

- **Publicar** (`publicar/linkedin.py`, workflow «LinkedIn · publicar en el perfil»): toma una fila por corrida en «Aprobado», de tipo «Post», cuya fecha de «Publicación» ya llegó (solo fecha = desde las 9:00 CDMX). Publica «Texto» y, si hay, una imagen de «Imagen» (JPG, PNG o GIF de menos de 8 MB) con «Texto alternativo». Al salir pone el enlace en «Enlace» y la pasa a «Publicado». Si falla, la pasa a «Error» con la razón en «Notas». Las filas «Perfil» no se publican.
- **Disparo:** cron-job.org llama al botón «Run workflow» por API (`.../actions/workflows/publicar-linkedin.yml/dispatches`). El horario de GitHub (8:07, 11:07, 14:07 y 17:07 CDMX) es solo respaldo.
- **Verificar** («Run workflow» con «Solo verificar»): revisa el token, los días que le quedan, el perfil y el acceso a Notion. No publica. **Solo simular** con el enlace de una fila arma el post sin publicarlo.
- **Secretos:** `LI_TOKEN` (token de la app de LinkedIn con `openid`, `profile` y `w_member_social`; dura 60 días) y `NOTION_TOKEN`. Opcionales: `LI_CLIENT_ID` y `LI_CLIENT_SECRET`, para avisar cuando al token le quedan 10 días o menos. Sin `LI_TOKEN`, las corridas programadas no hacen nada.
- **Variables opcionales:** `LI_DATA_SOURCE` (otra tabla de Notion) y `LI_API_VERSION` (fijar la versión de la API de LinkedIn, formato AAAAMM).
