# Portadas de Moneta

Andrés aprobó este estilo de portada el 2 de diciembre de 2026. Todas las portadas nuevas se hacen así. Las referencias están en `assets/referencias/portadas/` y `assets/referencias/Moneta_portadas_verdes.jpg` y en Google Drive, en «Moneta · Carruseles» › «Referencias · Portadas».

## El estilo

- **Formato de Instagram:** 1080 × 1350 (4:5). Lo importante queda a 80 px de los bordes, para que se vea bien también en la cuadrícula del perfil, que recorta a 3:4.
- **La imagen manda.** Cada portada lleva una foto o una ilustración a sangre. Las gráficas y tablas van en los interiores, nunca en la portada.
- **Tratamiento: verde y rosa, alternados.** Moneta tiene dos portadas: la **verde** (`filtro: verde`, la ilustración en sus colores originales sobre un degradado verde, con la sección en rosa) y la **rosa** (`filtro: rosa`, duotono de azul noche a rosa). Alterna: en la tanda del día va al menos una de cada una cuando haya dos o más piezas, y nunca tres seguidas del mismo color. Blanco y negro (`byn`) solo para retratos serios con foto de prensa.
- **Degradado abajo** (verde en la portada verde, azul noche en la rosa) para que el título se lea, y uno suave arriba para la etiqueta. Con `titulo_pos: arriba`, el título va arriba sobre un bloque sólido y la ilustración respira abajo; úsalo cuando la escena importante esté en la mitad de abajo (por ejemplo, las de bolsa con gente).
- **Arriba a la izquierda:** la sección en DM Mono, en mayúsculas. **Arriba a la derecha:** el crédito («Foto: …» o «Ilustración: Moneta con IA») y, si aplica, años («1930 — 2026»).
- **Título:** Fraunces 900, grande, de una a tres líneas, abajo. Puede llevar una palabra subrayada en rosa con `[[...]]`.
- **Pista:** DM Sans, una o dos líneas, debajo del título.
- **Nota a mano** opcional en Reenie Beanie, corta y con actitud («gracias, maestro.», «ajá, claro», «va por tu nómina»).
- **Ganzulfo:** no va en la portada (Andrés quitó el sello el 2 de diciembre de 2026). Aparece en una o dos láminas interiores reaccionando (campo `ganso`) y grande en el cierre.

## Dos maquetas

| Modo | Cuándo | Cómo se ve |
|---|---|---|
| `sangre` (por defecto) | Ilustraciones verticales y fotos verticales | Imagen a sangre, título abajo sobre el degradado |
| `arriba` | Fotos horizontales (retratos de prensa) | Foto arriba (640 px) y bloque papel abajo con el título en tinta |

## En la ficha

```json
{"tipo": "portada", "titulo": "...", "pista": "...", "nota": "...",
 "foto": "assets/fotos/ilu-cohete.jpg", "filtro": "rosa", "foto_pos": "50% 35%",
 "credito": "Ilustración: Moneta con IA"}
```

`filtro`: `verde` | `rosa` | `byn`. `titulo_pos`: `abajo` (por defecto) | `arriba`. `modo`: `sangre` | `arriba`. `foto_pos`: el encuadre (CSS object-position). `anos`: opcional.

## Biblioteca de imágenes

Solo se usan imágenes de `assets/fotos/`: ilustraciones de Moneta (Midjourney, mismo sref, «Ilustración: Moneta con IA») y fotos que Andrés aporte o apruebe, con su crédito. Ningún agente descarga fotos de internet. El nombre de cada archivo dice su tema; elige por tema y no repitas una imagen que se haya usado en las últimas dos semanas (revisa las portadas recientes en Notion). La hoja de contacto está en `assets/referencias/Moneta_Biblioteca.jpg`.

| Tema | Archivos | Sirve para |
|---|---|---|
| Bolsa y mercados | `bolsa-*` (edificios, barras con gente, templo, mano sobre la gráfica, podio) | Big players, valuaciones, bolsa, bancos, regulación |
| Dinero | `dinero-*`, `ilu-billetes` | márgenes, precios, rondas, promesas de gurús, «saca la cuenta» |
| IA | `ia-*` (chips, hardware, servidor en llamas, cerebros, programador, cabezas surrealistas, gorila, dinosaurios) | modelos nuevos, NVIDIA, centros de datos, IA en el negocio; el gorila y los dinosaurios para «gigante contra chico» o «viejo contra nuevo» |
| Startups | `startup-*`, `ilu-cohete` (cohetes, foco, barras con escritorio) | lanzamientos, crecimiento, ideas, MVP |
| Producto | `producto-*` (prototipo, taller, laboratorio, diseño 3D, camiseta) | construir, validar, MVP, manufactura |
| Marketing y publicidad | `marketing-*`, `publicidad-*` (megáfono, lata, celular, espectacular) | anuncios, creator economy, ventas, marcas |
| Negocios y personas | `negocios-*`, `emprendedor-*`, `retrato-*` | emprendedores, ejecutivos, perfiles (las personas son inventadas) |
| Tecnología | `tecnologia-monitor-*` | software, apps, SaaS |
| Varios | `ilu-banco`, `ilu-bolsa` | bancos y fintech; bolsa |
| Fotos con crédito | `buffett.jpg` (The Wall Street Journal), `holmes.jpg`, `burry.jpg` (crédito pendiente) | solo para esas personas |

**Horizontales** (usa `modo: arriba` o ajusta `foto_pos`): bolsa-templo-1, bolsa-templo-2, bolsa-templo-cilindro, bolsa-templo-podio, dinero-fajos-2 y dinero-fajos-rosa.

Si ninguna imagen le queda al tema, la portada se hace con el formato clásico de Ganzulfo (sin `foto`) y se anota en la pieza qué ilustración hace falta.

## Los Ganzulfos

`assets/referencias/Moneta_Ganzulfos.png` muestra los doce: alerta, aprobando, brava, desconfiada, detective, graznando, lab, leyendo, numeros, obra, pago y vigia. Se usan con el campo `ganso` (por ejemplo `"ganso": "cara_detective"`).
