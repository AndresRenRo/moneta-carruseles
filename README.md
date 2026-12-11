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

El mismo publicador sirve para País Lector, con las piezas de la **Hoja maestra** de Notion.

- **Publicar** (`publicar/paislector.py`, workflow «País Lector · publicar en Instagram y Facebook», cada 30 min de 7:15 a 22:45): toma las ideas de País Lector en «Programada» que tengan archivos en «Láminas» y texto en «Caption», y las publica cuando llega su fecha de «Publicación» (solo fecha = desde las 9:00). «Redes» dice dónde (vacío = Instagram y Facebook) y «Caption Facebook» cambia el texto de Facebook (vacío = el mismo). Después pone «Publicada», los enlaces en «Instagram» y «Facebook» y agrega cada red a «Dónde salió». Si algo falla antes de publicar, la regresa a «En acción» con la razón en «Notas». Si Instagram salió y Facebook no, queda «Publicada» con la razón; regresarla a «Programada» reintenta solo Facebook.
- **Medir** (`publicar/estadisticas.py`, workflow «País Lector · estadísticas de Instagram», diario 7:40): escribe alcance (en «Vistas»), guardados, compartidos, comentarios y el detalle en «Resultados» de cada fila con enlace de Instagram. Los domingos a las 8:40 crea un reporte en Notion dentro de «🌐 País Lector», que compara piezas «Humana» contra «Automática» (columna «Autoría») y secciones.
- Usa los mismos secretos (`IG_TOKEN`, `NOTION_TOKEN`). El token necesita también `instagram_manage_insights` y `pages_manage_posts`. Variables opcionales: `PL_IG_USUARIO` si la cuenta deja de ser @unpaislector, `PL_FB_PAGE_ID` para otra página de Facebook.
- La API no pone música en carruseles (solo en Reels) ni guarda borradores; el borrador es la Hoja maestra antes de «Programada».
