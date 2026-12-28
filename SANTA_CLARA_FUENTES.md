# SANTA_CLARA_FUENTES.md — Templo de Santa Clara (Parroquia del Sagrado Corazón)

Preparado **antes** de modelar el hero landmark (encargo HÉROE-15, serie religiosa).
Alineación medida con el way OSM completo convertido a coordenadas de juego, cruzada
con Esri z18 (overlay) y fotografías desde el Jardín Guerrero. Fotos locales en
`refs/iglesias/photos/`.

## 1. Qué es

- Convento de clarisas fundado por **don Diego de Tapia** (hijo de Fernando de Tapia,
  «Conín») hacia 1606–1621 para su hija María Luisa; en su apogeo fue uno de los
  conventos femeninos más grandes de la Nueva España (≈3 manzanas / 25,000 m² entre
  Madero, Allende, Guerrero e Hidalgo). El templo actual se terminó el **11/12-ago-1668**.
- Tras las Leyes de Reforma el convento fue demolido en gran parte (quedan el templo,
  la portería y vestigios del claustro mayor, hoy ocupados en parte por los Tribunales
  de la Federación al norte). El templo conserva siete retablos barrocos (1740–1770) y
  es desde 1921 la **Parroquia del Sagrado Corazón de Jesús**.
- Arquitectura: nave única con **portadas gemelas** de cantera rosa, contrafuertes y
  gárgolas, ventanas rectangulares enmarcadas en cantera, **torre de tres cuerpos** con
  remate, y una gran **cúpula recubierta de azulejo de talavera** (blanco/azul) sobre
  tambor octogonal con contrafuertes rojos y linterna — el elemento dominante en las
  fotos desde el Jardín Guerrero, junto a los muros de estuco crema del flanco sur y
  la torre esbelta con cupulino de talavera.
- En la esquina del templo (Allende × Madero) se ubica la **Fuente de Neptuno**, obra
  del escultor Francisco Eduardo Tresguerras (hoy en su sitio original).

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| INAH, Repositorio/Fototeca — «Templo de Santa Clara, Querétaro» y «Detalle de la fachada» | Fundación de Diego de Tapia; convento de los más importantes de la Nueva España; tras la Reforma sólo quedan templo y un pequeño anexo; capilla interior, portería y claustro mayor (hoy Tribunales de la Federación); fuente de Neptuno de Tresguerras en la esquina del templo |
| Diócesis de Querétaro — Centenario de la Parroquia del Sagrado Corazón (2021) | Inicio de obras 1621, traslado de monjas 1633, templo dedicado 1668, retablos 1740–1770, exclaustración 1863, portería → capilla de las Tres Caídas (1894), parroquia 1921; el terreno al poniente (hoy Jardín Guerrero) fue huerta/atrio del convento |
| El Universal Querétaro (2018) — «Templo de Santa Clara: 350 años» | Extensión original de tres manzanas (~25,000 m²), templo terminado el 11-ago-1668, hoy sólo iglesia y anexo; restauración 2018 de retablos y cúpula |
| Programa Destinos México — «Templo de Santa Clara» | **Portadas gemelas, contrafuertes, gárgolas, ventanas rectangulares enmarcadas en cantera y torre del lado derecho**, torre de tres cuerpos y remate, arco de medio punto |
| Wikimedia Commons — fotos `santa_clara_fachada1/2.jpg` (desde el Jardín Guerrero) | **Cúpula de talavera blanco/azul** de gran tamaño sobre tambor con pináculos rojos y linterna con cruz; flanco sur de estuco crema con ventanitas; **torre esbelta lejana al oriente** con cupulino de azulejo; setos recortados del jardín al poniente |
| OSM way `380472221` (Survey 2015, vía API OSM) + Nominatim | Polígono completo del templo (12 nodos); bbox lon/lat que en juego da x[-1013.2,-949.5] z[93.9,129.3]. **Ojo:** la huella de juego `b[4788]` (170 m²) es sólo un subconjunto del way (la importación poligonizó una parte); el hero usa el **way completo** |
| Esri z18 recorte local con overlay (`refs/iglesias/photos/santa_clara_overlay2.png`) | El way completo coincide con la masa oscura de la nave (franja WNW–ESE); en el extremo poniente se ve el tambor octogonal de la cúpula; al oriente, árboles del atrio entre la fachada y la calle Allende; el landmark `fuente_neptuno` (-925.5, 111.8) cae en la esquina de Allende × Madero |
| LANDMARK `fuente_neptuno` en `queretaro.json` | Posición de la fuente de Neptuno, auditada contra cintas y edificios: disco r3.5 m con 0.0 m² de roce — se incluye en el hero |

## 3. Layout en juego (medido)

- Origen del GLB: centroide de vértices del way **(-993.4, 116.1)**; sin rotación.
  Muros desde el anillo de 12 vértices del way (ver §4).
- Eje del tempo WNW–ESE: **presbiterio al poniente** (bloque ancho x[-1013,-990] con el
  transepto), **fachada al oriente** sobre la arista (-949.5,106.2)→(-954.2,93.9) que
  mira a la calle Allende, con su atrio de 3 m y la Fuente de Neptuno en la esquina.
  *Inferencia documentada:* la cúpula de talavera se ve cenitalmente en el extremo
  poniente (cruce junto al presbiterio), la torre aparece lejana al oriente en las
  fotos desde el jardín, y Neptuno marca la «esquina del templo» al oriente.
- **Cúpula de talavera**: tambor octogonal r6.2 + cúpula r6.6 sobre el cruce en
  (-1003, 116) (el disco sobresale <1.5 m de los muros en las esquinas, sobre la
  cubierta — sin conflicto con lo renderizado, auditado).
- **Torre**: bloque de 4.5×4.5 m en (-956, 101), esquina nororiente de la fachada
  (100 % dentro del way, 0.0 m² contra cintas; tres cuerpos + cupulino de talavera).
- **Portadas gemelas**: principal en la fachada oriental + lateral en el flanco sur
  (arista larga hacia el Andador Madero), ambas de cantera rosa con puerta de madera.
- Paleta: estuco crema `#e6d7b8` (flancos), cantera rosa `#c39a7d` (portadas, torre,
  marcos), talavera blanco/azul (cúpulas), teja oscura `#4d3323`, madeira oscura.

## 4. Huella y limpieza (auditoría previa)

- El way convertido es un polígono válido de **891 m²**; contra cintas renderizadas
  (anchos del motor): **0.00 m²** en total. Atrio oriental (3 m) y disco de la Fuente
  de Neptuno (r3.5): también **0.0 m²**.
- Bajo la huella hoy renderizan únicamente `b[4788]` (170 m², subconjunto del propio
  templo) y el piloto `cp[715]` (532.5 m² de su huella de 5,215 m² con 1 hueco).
- **Limpieza:** supresión en el motor por polígono lleno del way (`SC_OUTER`) +
  `cp[715]` **recortado en su JSON** restando el way (y la franja del atrio): queda un
  polígono único de ~4,650 m² para el bloque vecino, conservado. Fuera del DENUE
  **DIGITAL SHOP MADERO** (anfitrión `b[4788]`, ancla sobre el muro sur del templo;
  conteo 501→500).
- La Fuente de Neptuno se modela en su posición de landmark auditada (sin solapes).
- Incertidumbre: no se obtuvo foto frontal de la fachada oriental (INAH 429 al
  consultar); su vestido (portada de cantera con pilastras, ventana de coro y espadaña)
  se infiere de las descripciones de «portadas gemelas» y del programa general del
  templo; la orientación (fachada al oriente) se apoya en cúpula/torre/Neptuno (§3).

## 5. Optimización

Mismo patrón de héroes: merge por material, texturas JPEG 256 px (talavera nueva),
sombras selectivas, `noPs1Snap` en vidrio/agua, `matrixAutoUpdate=false`, meta < 1.2 MB.
