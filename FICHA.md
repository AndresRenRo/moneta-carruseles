# La ficha de una pieza

Cada carrusel de Moneta se describe en un archivo JSON. El agente de info la escribe, el verificador la corrige y el de diseño la convierte en PNG (uno por slide) con `python3 moneta.py disenar`.

```json
{
  "id": "por-que-nvidia-vale-tanto",
  "fecha": "2026-11-24",
  "seccion": "Big players",
  "personaje": "ganzulfo",
  "slides": [ ...de 8 a 15 slides... ],
  "caption": "Texto del post. Puede tener saltos de línea con \\n.",
  "fuentes": ["Fuente primaria con fecha y URL", "Cálculo propio: ..."]
}
```

- **id:** minúsculas, números y guiones. Es el nombre de la carpeta y de los archivos.
- **fecha:** AAAA-MM-DD, el día en que se produjo.
- **seccion:** una de `Noticias`, `¿De qué vive?`, `Big players`, `Para tu negocio`, `¿Cómo le hiciste?`. Define el fondo y el traje de Ganzulfo.
- **personaje:** `ganzulfo` (por defecto) o `vulpes`. Con `vulpes`, la portada lleva al zorro en lugar de Ganzulfo; se usa en Para tu negocio cuando se desarma a un gurú de IA.
- **caption:** el texto del post. Si la sección es Big players o habla de una empresa que cotiza, cierra con «Nada de lo que publica Moneta es recomendación de inversión.»

## Los slides

La pieza diaria lleva 8 slides; las especiales pueden llegar a 15. El primero es siempre `portada` y el último siempre `cierre`. En medio se combinan `cifra`, `cuenta`, `texto` y `leccion`; debe haber al menos una `cuenta` («Saca la cuenta»), salvo en Noticias, y el penúltimo suele ser la `leccion`.

| tipo | campos | cómo se ve |
|---|---|---|
| portada | `titulo` (máx. 70 caracteres), `pista`, `nota`; opcionales `foto`, `filtro`, `credito`, `anos` | Etiqueta de sección, la pregunta en grande, la pista, Ganzulfo con su traje y la nota a mano. Con `foto` (ruta en `assets/fotos/`), la foto va a sangre y sustituye a Ganzulfo; `filtro` es `verde` (colores originales de la ilustración sobre degradado verde), `rosa` (duotono de marca, por defecto) o `byn`; `titulo_pos: arriba` sube el título; `credito` es obligatorio con foto y se imprime como «Foto: …»; `anos` va arriba a la derecha (ej. «1930 — 2026») |
| cifra | `etiqueta`, `cifra`, `titulo`, `cuerpo` | La cifra enorme en DM Mono; debajo, el título que la explica y el cuerpo |
| cuenta | `etiqueta`, `titulo`, `filas` ([["concepto", "valor"], ...]), `nota`, `fuente` | Tabla de la cuenta, nota a mano y la fuente en chico |
| texto | `etiqueta`, `titulo`, `cuerpo` | Título grande y cuerpo, sin cifra |
| leccion | `etiqueta`, `titulo`, `cuerpo` | Lo que te llevas; lo que vaya entre `[[` y `]]` se subraya con color |
| cierre | `titulo`, `cuerpo` | Fondo tinta, botón «Suscríbete gratis», «Link en el perfil» y Ganzulfo |

## Reglas de escritura (las revisa `python3 moneta.py revisar`)

- Números en formato mexicano: 215,900 (coma de miles) y 2.9 (punto decimal). El porcentaje va con espacio: «65 %».
- Fecha en todo dato; nunca «actualmente».
- Sin emojis, sin groserías y sin el contraste «No es X, es Y».
- Textos cortos: la plantilla reduce la letra si algo no cabe y avisa; si aun así no cabe, hay que cortar texto (nunca cifras).

## Fotos

Solo se usan fotos que Andrés aporte o apruebe, con su crédito en la lámina y en el caption. Ningún agente descarga fotos de internet por su cuenta.

| grafica | `etiqueta`, `titulo`, `grafica` (`linea`, `barras` o `puntos`: un cuadrito por unidad, para «X de Y»), `serie` ([["etiqueta", número, "texto opcional"], ...]), `unidad`, `cuerpo`, `nota`, `fuente`, `resalta` (índice de la barra destacada; por defecto la última) | Gráfica sencilla con la marca: línea con área o barras con su valor encima |

Cualquier slide interior acepta `ganso` (por ejemplo `cara_detective`, `cara_lab`, `cara_numeros`): Ganzulfo aparece abajo a la derecha, reaccionando. Úsalo en una o dos láminas con poco texto. Las portadas con foto no llevan a Ganzulfo.

No repitas el mismo tipo de gráfica en un carrusel: alterna línea, barras, puntos, cifra grande y cuenta.
