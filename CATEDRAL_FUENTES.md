# CATEDRAL_FUENTES.md — Catedral de Querétaro (San Felipe Neri)

Preparado **antes** de modelar el hero landmark (encargo HÉROE-14, primero de la serie
religiosa Catedral → Santa Clara → San Agustín). Alineación medida con la huella OSM
exacta cruzada con Esri z18 (overlay con calles/edificios) y fotografía de fachada.
Fotos locales en `refs/iglesias/photos/`.

## 1. Qué es

- Templo del Oratorio de San Felipe Neri, construido 1786–1804/05 (primera piedra
  8-dic-1786; bendecido por Miguel Hidalgo el 19-sep-1805). Declarado catedral en 1921
  y consagrado en 1931. Última gran obra virreinal de la ciudad: transición barroco →
  neoclásico.
- **Fachada principal al sur**, la más acabada de Querétaro: fondo de **tezontle rojo en
  petatillo** con **cantera gris** labrada — puerta de arco poligonal flanqueada por
  **seis columnas exentas** (tres por lado), gran relieve de San Felipe Neri sobre la
  puerta, segundo cuerpo con ventana del coro de arco mixtilíneo, columnas pareadas,
  medallones en relieve y remate con copete de la Trinidad; escalinata de atrio ancha
  al frente.
- **Una sola torre campanario** (inacabada), al poniente de la fachada: cubo de la altura
  de la nave + campanario de un cuerpo con dos vanos por costado, cornisa volada y asta
  de bandera. Nave única en cruz latina con **cúpula octagonal** sobre el crucero
  (teja roja, linterna con cruz), **portada lateral al oriente** sobre Melchor Ocampo,
  muros laterales de estuco crema con contrafuertes, y **sacristía al norte** del
  presbiterio con su cúpula circular.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| INAH, Catálogo Nacional — «San Felipe Neri (Catedral)» (estudio monográfico) | Historia (1786, donadores, traslado 1800, catedral 1920/21); descripción arquitectónica: nave N–S, fachada al sur de dos cuerpos, 6 columnas corintias, relieve de San Felipe, ventana de coro mixtilínea, medallones, cúpula octagonal, torre de un cuerpo, acceso lateral este de tres cuerpos, sacristía con cúpula circular al norte, exconvento a la izquierda/norte |
| Wikipedia ES «Catedral de Querétaro» + foto (Wikimedia Commons, `catedral_fachada.jpg`) | Fachada de dos cuerpos sobre tezontle con cantera, cúpula de 59 m citada, torre única; **foto de fachada**: tezontle rojo oscuro, columnas grises salomónicas/estriadas, escalinata frontal, torre tras el extremo poniente de la fachada, cúpula roja tras la nave, portada lateral oriental |
| Turismo Querétaro (queretaro.travel) | Construcción 1786–1805, bendición de Hidalgo, catedral 1922/consagración 1931; barroco→neoclásico, tezontle rojo + cantera rosa |
| El oficio de historiar (José Félix Zavala) | Detalle de fachada (arco en hexágono, medallón del fundador, columnas pareadas con base bulbosa, arco elíptico rebajado, Trinidad), torre en dos épocas, sacristía con cúpula elíptica de siete vanos |
| Esri z18 recorte local con overlay (`refs/iglesias/photos/catedral_overlay2.png`) | La huella OSM `b[5]` coincide exacta con la masa cruciforme de teja roja (nave N–S, transepto E–O, cúpula en el cruce); al poniente el patio del exconvento (rango conservado) |
| `public/data/queretaro.json` | `b[5]` way 315793296: 12 vértices, 818 m², bounds x[-1226,-1193] z[165.6,214.8]; hoy suprimido por `srcIdx` y cubierto por la iglesia procedural de `city.ts` |

## 3. Layout en juego (medido)

- Origen del GLB: centroide de vértices de `b[5]` **(-1208.4, 185.3)**; sin rotación.
  Muros desde el anillo exacto de 12 vértices (ver §4).
- **Fachada sur**: arista (-1207.8,214.8)→(-1195.5,212.0) — puerta central con relieve,
  3 columnas por lado, ventana de coro, medallones y copete; escalinata de atrio de
  ~3.5 m de fondo sobre esa arista (0.0 m² contra cintas y pilotos, medido).
- **Torre**: bloque de 6×6 m centrado en (-1205, 206), tras el tercio poniente de la
  fachada (100 % dentro de `b[5]`, 0.0 m² contra `cp[766]/cp[767]`); dos cuerpos con
  vanos de campana y asta.
- **Cúpula mayor**: tambor octagonal + cúpula de teja roja sobre el cruce en
  (-1207, 185), radio ~6.5 m; **sacristía**: cúpula circular pequeña al norte en
  (-1211, 172).
- **Portada lateral oriental** en el brazo del transepto (vértice (-1193,185.5)) mirando
  a Melchor Ocampo.
- Paleta: tezontle `#7a4030` (petatillo), cantera gris `#8d8578`, estuco crema
  `#e8d9bd` en flancos, cúpulas de teja roja `#a03a2c`, madeira oscura, hierro negro.

## 4. Huella y limpieza (auditoría previa)

- Huella `b[5]` contra cintas renderizadas (anchos del motor): **1.43 m²** de roce con
  `Calle Melchor Ocampo` (punta del brazo oriental del transepto sobre la línea de
  calle, igual que el Teatro: la fachada vive sobre la banqueta) — aceptado y
  documentado; 0.0 contra el resto.
- Solapes contra lo renderizado: **ninguno** fuera del propio `b[5]` (suprimido por
  `srcIdx` en el motor desde FIX-RENDERS); los rangos del exconvento al poniente
  (`cp[766]`, patio) y la franja `cp[767]` al oriente quedan conservados.
- DENUE: **ningún local** dentro de `b[5]` (buffer 1.5 m) — no se retira nada.
- La iglesia procedural actual (`addChurch` en `buildLandmarks`) queda solo como
  respaldo ante falla de carga (`.catch`), patrón Santa Rosa.
- Supresión ya vigente por `srcIdx === 5`; colisionador poligonal exacto de `b[5]`.

## 5. Optimización

Mismo patrón de héroes: merge por material, texturas JPEG 256 px, sombras selectivas,
`noPs1Snap` en vidrio, `matrixAutoUpdate=false`, meta < 1.2 MB.
