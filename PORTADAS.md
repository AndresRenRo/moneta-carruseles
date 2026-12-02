# Portadas de Moneta

Andrés aprobó este estilo de portada el 2 de diciembre de 2026. Todas las portadas nuevas se hacen así. Las referencias están en `assets/referencias/portadas/` y en Google Drive, en «Moneta · Carruseles» › «Referencias · Portadas».

## El estilo

- **Formato de Instagram:** 1080 × 1350 (4:5). Lo importante queda a 80 px de los bordes, para que se vea bien también en la cuadrícula del perfil, que recorta a 3:4.
- **La imagen manda.** Cada portada lleva una foto o una ilustración a sangre. Las gráficas y tablas van en los interiores, nunca en la portada.
- **Tratamiento:** por defecto, duotono rosa (de azul noche a rosa Moneta). Blanco y negro para retratos serios. Colores originales solo en piezas especiales.
- **Degradado azul noche abajo** para que el título se lea, y uno suave arriba para la etiqueta.
- **Arriba a la izquierda:** la sección en DM Mono, en mayúsculas. **Arriba a la derecha:** el crédito («Foto: …» o «Ilustración: Moneta con IA») y, si aplica, años («1930 — 2026»).
- **Título:** Fraunces 900, grande, de una a tres líneas, abajo. Puede llevar una palabra subrayada en rosa con `[[...]]`.
- **Pista:** DM Sans, una o dos líneas, debajo del título.
- **Nota a mano** opcional en Reenie Beanie, corta y con actitud («gracias, maestro.», «ajá, claro», «va por tu nómina»).
- **Ganzulfo:** sello chico abajo a la izquierda, junto a @moneta.negocios, con el traje de la sección. En los interiores aparece en una o dos láminas reaccionando (campo `ganso`), y grande en el cierre.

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

`filtro`: `rosa` | `byn` | `natural`. `modo`: `sangre` | `arriba`. `foto_pos`: el encuadre (CSS object-position). `anos`: opcional.

## Biblioteca de imágenes

Solo se usan imágenes de `assets/fotos/`: ilustraciones de Moneta y fotos que Andrés aporte o apruebe, con su crédito. Ningún agente descarga fotos de internet.

| Archivo | Sirve para |
|---|---|
| `ilu-billetes.jpg` | dinero, márgenes, precios, promesas de gurús, «saca la cuenta» |
| `ilu-bolsa.jpg` | bolsa, mercados, inversión, ecosistema de startups, Big players |
| `ilu-banco.jpg` | bancos, fintech, instituciones, regulación |
| `ilu-cohete.jpg` | startups, lanzamientos, MVP, crecimiento |
| `buffett.jpg` | Warren Buffett (Foto: The Wall Street Journal) |
| `holmes.jpg`, `burry.jpg` | Elizabeth Holmes, Michael Burry (crédito pendiente) |

Si ninguna imagen de la biblioteca le queda al tema, la portada se hace con el formato clásico de Ganzulfo (sin `foto`) y se anota en la pieza que hace falta una ilustración nueva.

## Los Ganzulfos

`assets/referencias/Moneta_Ganzulfos.png` muestra los doce: alerta, aprobando, brava, desconfiada, detective, graznando, lab, leyendo, numeros, obra, pago y vigia. Se usan con el campo `ganso` (por ejemplo `"ganso": "cara_detective"`).
