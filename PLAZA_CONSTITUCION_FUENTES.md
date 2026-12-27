# PLAZA_CONSTITUCION_FUENTES.md — Documentación de la Plaza Constitución

Preparado **antes** de modelar el hero landmark (encargo HÉROE-8, mismo protocolo que
HÉROE-4/5/6+7). Fotos locales en `refs/plaza_constitucion/photos/` (`plaza001.jpg`,
`plaza002.jpg`, `fuente_plaza.jpg`, `plaza4011.jpg`, `agua_luz.jpg`, Esri z18).

## 1. Qué es

- Solar de la **huerta y dependencias del Convento Grande de San Francisco** (s. XVI).
  Tras la Reforma (1861–63) quedó en ruinas; en **1878** se montó allí el mercado de madera,
  reconstruido en mampostería en 1895–96 como **Mercado Escobedo** (Dr. Pedro Escobedo).
- En 1964 el mercado se trasladó al sur y se demolió para construir la **Plaza de la
  Constitución** (inaugurada el **5-feb-1967**, cincuentenario de la Constitución de 1917
  y centenario del Triunfo de la República): plaza elevada sobre el nivel de las calles
  Juárez, Corregidora, Libertad e Independencia, con escalinatas en 3 costados, rampa sur
  al primer **estacionamiento subterráneo** (150 autos), revestida de **cantera rosa**,
  circundada por balaustrada y **28 pilastras** con los nombres de los diputados del
  Constituyente de 1916–17 en letras doradas (las pilastras remataban en asta de bandera),
  y al sur un pedestal con los nombres de los diputados queretanos y la estatua de
  **Venustiano Carranza** con la Carta Magna. Al norte colinda con el **Portal Bueno**
  (1891–93, arcadas de terraza).
- **Remodelación 1997–2000** (polémica): se derribó la plaza de 1967 y se construyó la
  actual: explanada moderna de cantera, **fuente circular que simboliza el ojo de agua**
  del antiguo atrio (un montículo circular pavimentado del que brota la fuente central y
  el agua resbala por su talud a la pila baja), transformada desde 2008 en **fuente
  danzante** (chorros al ritmo de música), **escultura de Leonardo Nierman**, y las
  características **pilastras doradas con globos luminosos** que cercan la plaza.
  Debajo sigue el estacionamiento (hoy ~300 cajones); las excavaciones INAH 1996–97
  recuperaron entierros de la Capilla de San José de los Naturales (ca. 1698), en exhibición
  en el Museo Regional.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| Diario de Querétaro (E. Moreno P., 2019) «Plaza Constitución, Ciudad con nuevo rostro» | Plaza de 1967 sobre el Mercado Escobedo, fondo de estacionamiento, 28 pilastras con nombres de constituyentes, pedestal y estatua de Carranza al sur, inauguración 5-feb-1967 |
| Diario de Querétaro (2019) «Plaza Constitución» | Salvamento INAH 1996–97 (174 osamentas de San José de los Naturales), Portal Bueno 1891–93 al norte, escultura de Nierman, usos actuales |
| PULSE (2025) «La evolución del espacio de la Plaza Constitución» | Mercado 1878/1895, traslado 1964, plaza elevada con escalinatas y rampa al estacionamiento, cantera rosa, 28 pilastras doradas, estatua de Carranza; remodelación 1997–2000 |
| Travel By México «Plaza de la Constitución» | Fuente circular que simboliza el ojo de agua del antiguo atrio; estacionamiento subterráneo; hoy el área más moderna del centro con esculturas |
| Asomarte / QROFacts | Fuente danzante desde 2008, escultura de Leonardo Nierman colocada ~2000, ~300 cajones |
| Wikimedia Commons | `PlazaConstitutionQRO001.JPG` (fuente de chorros con su pila oscura, pilastras doradas con globo, macetones cúbicos con árbol, escultura blanca de Nierman al fondo junto al Portal Bueno), `…002.JPG` (misma vista con la torre de San Francisco al fondo), `En la Fuente de la Plaza de la Constitucion - panoramio` (montículo circular pavimentado con el agua resbalando por el talud y el chorro central), `Plaza de la Constitución (4011941011)` y `Agua y luz - panoramio` (fuente de noche, pilas anulares, explanada) |
| Esri z18 recorte local (`refs/urbanlab/constitucion_hires_esri_z18.png`) | Rectángulo pavimentado rotado a la rejilla (~67×61 m útiles), disco claro de la fuente al centro (≈ `(-675,152)`), franjas arboladas en los bordes este/oeste |
| `queretaro.json` | Sin landmark propio: los cuadrantes interiores son los parques pk[0..4] (`k:'P'`, bounds unión x[-709,-642] z[119,180]) |

## 3. Layout en juego y paleta (estado actual, post-2000)

- **Loseta elevada de cantera** sobre el interior del rectángulo (envolvente convexa de
  pk[0..4] + 4 m; 3,213 m²), a +0.55 m sobre el terreno con escalinatas en los costados
  largos. Sustituye visualmente el pasto de los cuadrantes centrales (las franjas
  arboladas de los bordes se conservan fuera de la loseta).
- **Fuente del ojo de agua** al centro `(-675, 152)`: pila baja anular r≈9 m (muretos de
  cantera oscura), montículo cónico pavimentado (r base 8.2 → 2.2, h≈1.7 m) por cuyo
  talud resbala el agua, y chorros: uno central alto + anillos de chorros menores
  (fuente danzante).
- **Pilastras doradas** (~14): pilares rectangulares color oro viejo con globo esférico
  luminoso en la cima, distribuidas por el perímetro interior (rasgo más reconocible
  de la plaza actual en todas las fotos).
- **Macetones cúbicos** de concreto con arbusto/árbol pequeño entre pilastras.
- **Escultura de Leonardo Nierman**: pieza abstracta blanca (formas como velas/torsión)
  sobre plinto bajo, en el cuadrante nororiental junto al Portal Bueno (≈ `(-652,128)`
  por foto).
- Paleta: cantera rosa `#c39a7d`, pavimento gris oscuro `#6f6a66` en losas, pilastra
  dorada `#c8a24a`, globo `#f2ead8`, agua `#4d7d74`, chorros blanco `#eef4f4`.

## 4. Huella y limpieza

La envolvente de la loseta se auditó contra OSM y los pilotos Zenea/Poniente:
**0 intersecciones >5 m²** (Portal Bueno y Museo Regional quedan fuera, al norte y
oriente). Los árboles GLB actuales de las franjas laterales se conservan (la loseta
queda +0.55 m; los troncos emergen de las franjas exteriores). Sin locales DENUE en
la huella. Verificación final con `audit_renders.py` (0 solapes con el hero incluido).
Incertidumbres: posición exacta de la escultura de Nierman (±5 m por foto) y el número
exacto de pilastras actuales (se modelan 14 visibles en las fotos; las 28 originales
de 1967 fueron retiradas en 1997).
