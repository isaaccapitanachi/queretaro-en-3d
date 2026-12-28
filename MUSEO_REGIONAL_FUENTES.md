# MUSEO_REGIONAL_FUENTES.md — Museo Regional de Querétaro (ex Convento de San Francisco)

Preparado **antes** de modelar el hero landmark (encargo HÉROE-12, segundo de la serie
gubernamental). Alineación medida con tres vías: relación OSM con patios, overlay Esri
z18 con calles/edificios/pilotos y fotografía. Fotos locales en
`refs/museo_regional/photos/`.

## 1. Qué es

- El **ex Convento Grande de San Francisco**: primera construcción conventual de la ciudad
  (iniciada hacia 1540; la fisonomía actual es del s. XVII–XVIII, concluida hacia 1698),
  sede de la Provincia de San Pedro y San Pablo de Michoacán y primera parroquia.
  ~28,000 m² en su apogeo. Tras la Reforma fue cuartel y vecindad; en 1928 pasó al gobierno
  del estado y el **6-nov-1936** se abrió como **Museo Regional de Querétaro** por iniciativa
  de Germán Patiño; desde 1939 es recinto del **INAH** (administración federal). Es el museo
  más antiguo e importante del estado (arqueología otomí-chichimeca, virreinato e historia).
- El conjunto actual: **templo** (ya hero HÉROE-5, al norte) + **exconvento** al sur con
  **tres patios**: el claustro principal junto al templo (fuente de cantera al centro,
  pórticos de arcos de medio punto con columnas estriadas en dos niveles, bóvedas y yeserías),
  el segundo patio al sur (juego de puertas/ventanas con pequeños balcones, arbolado) y el
  patio de novicios. La fachada a Corregidora combina la portada del templo, la torre y la
  **fachada de dos niveles del exconvento** en rojo con molduras ocres.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| INAH, Lugares — Museo Regional de Querétaro | Fundación 1936 por Germán Patiño, incorporación al INAH 1939, sede en el ex Convento de San Francisco |
| INAH, Catálogo de Monumentos (ficha San Francisco) | Emplazamiento (Corregidora al frente; andadores 5 de Mayo y Libertad; callejón Vergara al este), historia (fundación hacia 1540, obra concluida 1698, usos), descripción: claustros con pórticos de arcos y columnas estriadas, **fuente de cantera** en el primer patio, escalera principal con cúpula |
| INAH, Repositorio (Fototeca Nacional) | Fichas con fotos del claustro alto y la fachada |
| Wikipedia ES «Museo Regional de Querétaro» | Museo desde 1936 en el exconvento; fachada alterada en 1879 tras demolición de capillas |
| Wikimedia Commons | `Convento de San Francisco museo regional` (claustro principal: doble arquería de cantera rosa con columnas estriadas, friso con placas, fuente octagonal de cantera al centro, muros ocre), `Ex convento de San Francisco` (fachada a Corregidora: muros **rojos** con molduras ocres, ventanales altos con balconcitos, arcos bajos, la torre del templo al fondo), `Cúpulas del museo` |
| OSM relación `4147401` «Museo Regional de Querétaro» (vía Nominatim, ODbL) | **Polígono exterior** 6 vértices, bounds **x[-672.3,-599.7] z[21.1,105.3]**, 2 anillos interiores = los dos patios de claustro |
| Esri z18 recorte local con overlay (`refs/teresitas/photos/museo_overlay.png`) | La relación roja cae **exacta** sobre las dos masas con patio arbolado al oriente de Corregidora, pegada al sur del templo: el bloque verde `b[38]` al poniente es OTRO edificio (no el museo) y no se toca |
| `queretaro.json` / piloto Zenea | Dentro del polígono hoy renderizan la huella `zenea[73]` (recortada en HÉROE-5 contra el templo) y cajas OSM `b[5339]`, `b[5367]`, `b[5368]`, `b[5401]`, `b[5402]`, `b[5403]` (algunas con centroide dentro de los patios) |

## 3. Layout en juego (medido)

- Origen del GLB: centroide del anillo exterior **(-636.1, 63.2)**; sin rotación;
  Blender `(X=Δx, Y=-Δz, Z=altura)`.
- **Anillo exterior** (6 vértices): [(-672.3,32.9), (-644.9,105.3), (-599.7,88.1),
  (-622.4,28.2), (-636.4,33.6), (-641.2,21.1)] — el lado largo poniente
  (-672.3,32.9)→(-644.9,105.3) mira a Av. Corregidora.
- **Patio 1 (claustro principal, norte):** [(-662.7,32.9), (-643.9,25.9), (-636.8,44.1),
  (-656.3,51.4)] — fuente de cantera octagonal al centro.
- **Patio 2 (sur):** [(-651.8,65.7), (-621.2,53.9), (-610.4,80.7), (-641.9,93.5)] — arbolado.
- Alturas: dos niveles (planta baja con arcos al patio; planta alta con corredores),
  ~9.5 m a la cornisa; techos planos con pretil, terracota en los bordes.
- Paleta: muros **rojo terracota** `#a83c2a`-`#b04a36` con molduras **ocre** `#c9a45c`,
  cantera rosa `#c39a7d` en columnas/marcos de la arquería interior, patio de loseta clara,
  fuente de cantera gris-rosa.

## 4. Huella y limpieza (auditoría previa)

- El polígono (con sus 2 huecos) **no cruza ninguna cinta de calle** renderizada (0.0 m²
  contra todas: Corregidora pasa al poniente de su fachada).
- El piloto `zenea[73]` se **recorta en su JSON** restando el contorno lleno del Museo
  (queda polígono único de 2,122 m² para el bloque poniente, que **se conserva** — no se tira);
  las cajas OSM interiores se suprimen en el motor por polígono lleno (incluye las que caen
  dentro de los patios, para que los claustros queden abiertos).
- DENUE dentro del polígono: **LA CULPABLE CENTRO** (anfitrión `b[5403]`, desaparece →
  se retira). **ARTESANIAS QUERETARO** se conserva: su anfitrión `b[5369]` queda fuera del
  contorno y sigue renderizando.
- Los árboles GLB de los patios se conservan (los filtros de árboles ya excluyen huecos).

## 5. Optimización

Mismo patrón de héroes: merge por material (≤12 mallas), texturas JPEG 256 px
(stucco/se reuse del set de Zenea: `cantera_rosa.jpg`, y placas), `castShadow=false`
en arcos de claustro finos, `matrixAutoUpdate=false`, meta < 1.2 MB.
