# SAN_AGUSTIN_FUENTES.md — Templo y Exconvento de San Agustín

Preparado **antes** de modelar el hero landmark (encargo HÉROE-16, tercer hero de la
serie religiosa). No existe way OSM del templo (sólo un nodo), así que la huella se
**delineó a mano sobre la retícula de coordenadas del Esri z18** y se cruzó contra todo
lo renderizado antes de modelar. Fotos locales en `refs/iglesias/photos/`.

## 1. Qué es

- Convento agustino de **Nuestra Señora de los Dolores** (1731–1745), atribuido al prior
  fray Luis Martínez Lucio (con Juan Manuel Villagómez y los canteros Francisco Ledo,
  Julián Rojas y Antonio Elexalde). Considerado uno de los trabajos en piedra labrada
  más acabados de la Nueva España; tras la Reforma el exconvento pasó a oficinas
  federales (1889).
- **Portada-retablo de tres cuerpos** en cantera gris-rosa con columnas **salomónicas**,
  seis nichos con esculturas (San Agustín, San Francisco, Santa Mónica, Santa Rita,
  la Dolorosa, San José), ventana de coro central y un monumental **Cristo crucificado**
  («Señor de la Portada») en el tercer cuerpo; puerta de madera tachonada con clave de
  arco esculpida (San Agustín con el corazón transverberado).
- **Torre inconclusa**: sólo se levantó el primer cuerpo (cuadrado, tres vanos por
  costado, ricamente ornamentado); nunca tuvo campanario completo.
- **Cúpula de gajos** sobre tambor octogonal, recubierta de **azulejos blancos y azules
  en grecas**, rodeada de **arcángeles músicos** en las ocho esquinas del tambor.
- Muros enteros de **sillares de cantera** cuidadosamente juntados; gárgolas en forma
  de pez y de perro; portada lateral sobria de dos cuerpos en el flanco; nave hacia el
  poniente paralela a Pino Suárez, con atrio en escuadra junto a la esquina de
  Allende × Pino Suárez. El exconvento (claustro de dos plantas) está al norte.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| INAH, Catálogo Nacional — «San Agustín» (estudio monográfico) | Emplazamiento (esquina Pino Suárez × Allende; exconvento al norte sobre Allende); historia 1721–1745; descripción: portada al oriente, nave al poniente paralela a Pino Suárez, atrio en escuadra; **torre inconclusa de un solo cuerpo**; cúpula de gajos con azulejos blancos/azules en grecas y arcángeles en el tambor; portada lateral de dos cuerpos; gárgolas pez/perro |
| INAH, «Santiago de Querétaro / Convento de San Agustín» (lugares.inah.gob.mx) | Primera piedra 2-feb-1731, templo dedicado a Ntra. Sra. de los Dolores; portada-retablo con nichos (San Agustín y San Francisco abajo; Santa Rita y Santa Clara de Montefalco en el segundo; crucifijo monumental flanqueado por San José y la Dolorosa en el tercero); claustro barroco de dos plantas al norte (hoy Museo de Arte) |
| Turismo Querétaro + Ciudades Patrimonio | Fachada con columnas salomónicas y seis nichos; cúpula adornada con azulejos y ángeles labrados con atuendos indígenas; planta de cruz latina |
| Wikimedia Commons — fotos `sanagustin_fachada1/2.jpg`, `sanagustin_portrait.jpg`, `sanagustin_wide.jpg` | **Fachada completa**: cantera gris-rosa, salomónicas en los tres cuerpos, nichos con santos, ventana de coro vidriada, Cristo en el remate, torre maciza de un cuerpo con vanos y ángeles sobre la cornisa; puerta tachonada entre jambas con santos; escalinata de atrio en escuadra; al fondo, cúpula de azulejo con linterna sobre el muro rojo del exconvento |
| OSM nodo `2376121472` «San Agustín» (vía API OSM) | Posición del nodo (20.5906771,-100.3934958 → juego (-880.5, 259.2)); **no hay way ni relación** del templo en OSM — la única huella en juego es la caja `b[5006]` (220 m², extremo oriental del conjunto) |
| Esri z18 con retícula de juego (`refs/iglesias/photos/san_agustin_crop.png`) | Delineación de la masa: nave E–O junto a Pino Suárez (z 230–259), cúpula cenital en **(-908, 248)**, bloque de torre en la esquina NE de la fachada **(-874, 234)**, quiebre de la esquina Allende en (-885..-899, 230–239); el claustro (masa al norte con patio) y la casa cural quedan **fuera** de la huella del templo |
| `public/data/queretaro.json` | `b[5006]` (220 m²) y las cajas vecinas; landmark cercano ninguno |

## 3. Layout en juego (medido)

- Origen del GLB: centroide de vértices de la huella delineada **(-905.8, 246.3)**;
  sin rotación. Huella = polígono delineado de 14 vértices (ver §4), 1,702 m².
- **Fachada al oriente** (arista x=-870, z 240–256) mirando a la esquina Allende ×
  Pino Suárez: portada-retablo de tres cuerpos con puerta tachonada, salomónicas,
  nichos, ventana de coro y Cristo en el remate; escalinata de atrio de 1.8 m de fondo
  (auditada: 0.0 m² contra cintas tras reducir el fondo de 2.5 m, que rozaba 4.5 m²).
- **Torre inconclusa**: bloque de 7×7 m en (-874, 234), un solo cuerpo alto con vanos
  y pináculos de ángel simplificados (roce de **0.21 m²** con la cinta de Allende en la
  esquina — la torre vive sobre la línea de calle, documentado).
- **Cúpula de grecas**: tambor octogonal con ocho pináculos + cúpula de azulejo
  blanco/azul sobre el cruce en (-908, 248) (disco 100 % dentro de la huella).
- Flancos de sillar con ventanales enmarcados y contrafuertes; **portada lateral**
  sobria en el flanco sur; cubierta de tejas sobre la nave.
- Paleta: sillar gris-rosa (textura nueva), cantera clara en portada/torre, grecas
  blanco/azul (textura nueva), teja oscura, madeira tachonada oscura, hierro negro.

## 4. Huella y limpieza (auditoría previa)

- La huella delineada cruza las cintas renderizadas en **0.94 m²** (0.66 Allende en la
  punta nororiente + 0.28 Pino Suárez): el quiebre de esquina de la calle Allende recorta
  el vértice — aceptado y documentado como en el Teatro/Catedral.
- Solapes contra lo renderizado hoy: `cp[768]` (1,260 m² de su huella), `cp[835]`
  (45.8/48 m²), `cp[836]` (6.6 m²) y las cajas OSM `b[4899]`, `b[4900]`, `b[4936]`,
  `b[4937]`, `b[4971]`, `b[5006]`.
- **Limpieza:** supresión en el motor por polígono lleno delineado (`SA_OUTER`).
  En el JSON del piloto Poniente: `cp[768]` recortado (fuera la masa del templo; el
  resto mayor queda en su lugar y la franja sur de 265 m² se **agrega como entrada
  nueva al final** para no renumerar índices), `cp[836]` recortado a su resto
  (222 m²) y `cp[835]` **eliminado** (sólo quedaban 2.3 m² — una mota; los índices
  posteriores bajan en 1). Fuera del DENUE **TIKUA SUR-ESTE** (anfitrión `b[5006]`
  dentro del hero; conteo 500→499).
- Quedan conservados el claustro/exconvento al norte (hoy Museo de Arte) y la casa
  cural: el hero cubre **sólo el templo**, como Santa Clara cubre sólo su iglesia.
- Incertidumbre: sin way OSM, los bordes se fijaron por la retícula Esri (±1–2 m) y se
  validaron contra cintas y contra cada rango renderizado (0 solapes tras limpieza).

## 6. FIX-ALINEACIÓN (corrección posterior, a petición del usuario)

La primera delineación (§3/§4) quedó **chueca ~15°**: se leyó como rectángulo
alineado a los ejes de la retícula, pero el conjunto real sigue la retícula de calles
del centro (ejes ≈161°/71°, no 180°/90°). Medido contra OSM/Esri, la huella correcta se
reconstruyó desde datos, no a ojo:

- **Huella corregida (22 vértices, 1,915 m²):** banda sur del predio catastral
  `cp[768]` original (restaurado desde git, commit `bf577b6`) + el bloque de fachada
  OSM `b[5006]`, excluyendo el claustro al norte (corte z=239 al poniente, z=232 en la
  franja oriental) y el brazo poniente (x≥-958.6), menos el delantal de banqueta de
  Pino Suárez (**0.00 m²** contra todas las cintas, escalinata incluida).
- Cúpula reposicionada al cruce real **(-900, 252)** y torre al extremo norte de la
  fachada **(-881, 236)** (antes (-908,248)/(-874,234) sobre la retícula equivocada).
- Piloto Poniente reconstruido desde la base `bf577b6` (se restaura `cp[835]`) y
  recortado contra la huella corregida: `cp[768]` 4,695 m² + franja agregada de 10 m²,
  `cp[835]` 43 m², `cp[836]` 213 m². Origen del GLB nuevo: centroide de vértices
  **(-911.9, 250.6)**.
- Verificación cruzada de las otras dos iglesias de la serie (misma queja): los
  polígonos de la Catedral (`b[5]`) y Santa Clara (way `380472221`) coinciden con
  OSM/Esri y sus cotas GLB coinciden con la huella (∆ ≤0.3 m; Santa Clara +27.3 m en
  x = la Fuente de Neptuno modelada fuera del templo, intencional) — sin corrección
  geométrica necesaria ahí; el error era exclusivo de la delineación de San Agustín.

## 5. Optimización

Mismo patrón de héroes: merge por material, texturas JPEG 256 px (sillar y grecas
nuevas), sombras selectivas, `noPs1Snap` en vidrio, `matrixAutoUpdate=false`, meta < 1.2 MB.
