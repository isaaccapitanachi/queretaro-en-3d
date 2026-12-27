# JARDIN_ZENEA_FUENTES.md — Documentación del Jardín Zenea y Templo de San Francisco

Preparado **antes** de modelar el hero landmark (regla del encargo HÉROE-5): fuentes
abiertas verificadas, layout en coordenadas del juego, paleta de color por elemento y
especificación geométrica medible. Las fotos de referencia viven en `refs/jardin_zenea/photos/`
(gitignored, solo locales): `kiosko.jpg`, `fuente_hebe.jpg`, `templo_desde_kiosko.jpg`,
`churchqro.jpg`, `vista_aerea.jpg`, `jardin_picado.jpg`, `jardin_panoramica.jpg`,
`plaza_esri_crop.png` (recorte Esri z18 del conjunto).

## 1. Qué es el conjunto

- El **Jardín Zenea** (antes Plaza de San Francisco / Plaza del Recreo / Jardín Obregón
  1928–1990) fue el **atrio y cementerio del convento franciscano** (Templo y Convento
  Grande de San Francisco, terminado hacia 1560; conjunto 1550–1698). Tras las Leyes de
  Reforma (1861–1863) el recinto conventual fue demolido; el gobernador Benito Santos
  Zenea ordenó trazar el jardín público (iniciado 1874, inaugurado en la década siguiente).
- **Fuente de la diosa Hebe** (1881): fuente de hierro fundido donada por Cayetano Rubio
  (fábrica El Hércules), rematada por la estatua de Hebe con jarra y **cuatro cisnes**
  con alas desplegadas sobre copas en forma de concha. Sustituyó a la Fuente de Neptuno
  (1738/1768), trasladada en 1909 al Jardín de Santa Clara (en el juego es el punto
  `fuente_neptuno`, **no** forma parte de este hero).
- **Kiosko** (1887; el actual, de **cantera rosa** estilo afrancesado/Art Nouveau
  porfiriano, es de 1906 — el anterior se trasladó a la Alameda Hidalgo): plataforma
  octagonal elevada con barandal de hierro, columnas esbeltas con ménsulas de voluta,
  techo de hierro oscuro con cenefa festonada y cúpula central ligera con crestería.
- **Jardineras**: camas de jardín elevadas de los cuatro cuadrantes con bordes de
  cantera, setos recortados (hay topiarios redondos/cúbicos de ficus muy característicos),
  bancas de hierro (fundidas en Querétaro desde 1868, en parte con campanas de ex
  conventos — descripción de Celestino Díaz, *Guía del Viajero*) y cuatro grandes
  **macetones de hierro** sobre bases de cantera instalados en 1889 (hoy sobreviven dos).
- **Templo de San Francisco**: al **oriente** del jardín, frente a su lado este
  (separado por la calle). Muros **rojos** y torre de **cantera rosa** de varios cuerpos
  con cúpula; nave larga en eje E–O con fachada al poniente (hacia el jardín), cúpula
  del crucero/presbiterio y capilla anexa al sur. El convento al sur es hoy el Museo
  Regional (edificio distinto, **fuera** de este hero; se conserva tal cual está renderizado).

## 2. Fuentes consultadas (verificadas 2026-12-27)

| Fuente | Qué aporta |
| --- | --- |
| Wikipedia ES «Jardín Zenea» | Cronología: fuente Hebe 1881 (Rubio), kiosko 1887, macetones 1889, kiosko actual 1906 de cantera rosa, candelabros 1915, remodelación 2016 |
| INAH «Lugares» — Jardín Zenea (Monumento Histórico) | Atrio franciscano, Fuente Neptuno removida, iglesia derrumbada 1863, jardín de Benito Zenea, fuente Hebe 1874 (donada por Cayetano Rubio), remodelación 1990 |
| Querétaro Travel (ficha oficial de turismo) | Origen en huerto/cementerio del templo; restauración 1874; fuente Hebe; kiosko porfiriano |
| El Universal Querétaro (17-jul-2025) | Conjunto 1550–1698; cementerio principal virreinal; fuente y kiosko |
| El Oficio de Historiar (J. F. Zavala, 2021) + Guía del Viajero de Celestino Díaz | Cita de época: perímetro en paralelogramo con círculo central, bancas de hierro de 1868, fuente de hierro dulce con Hebe, planos del ing. Adolfo Kasperovitz |
| Al Diálogo (2020) | Kiosko afrancesado 1887 de cantera rosa sustituido en 1906; rumor de fundición en Filadelfia (no verificable, no se modela) |
| Travel By México / Free Tours Free | «Ubicado frente al templo de San Francisco»; «la iglesia roja de San Francisco, con su torre» al este del jardín |
| Wikimedia Commons (fotos descargadas a `refs/jardin_zenea/photos/`) | `KioskJardinZenea.JPG` (kiosko + fuente), `Fuente de la diosa Hebe…` (detalle cisnes/Hebe), `Templo de San Francisco, Vista desde Kiosko.JPG` (torre desde el kiosko), `Churchqro.jpg` (torre + escalinatas del kiosko + topiario), `Vista aérea del Jardín Zenea` y `Vista en picado…` (layout, techos, temple roofs), `Jardín Zenea del Centro histórico…` (fuente con agua, banca/cantera detrás) |
| OSM relación `4147402` «San Francisco» (vía Nominatim, ODbL) | Polígono exterior del templo en juego: 18 vértices, bounds **x[-680.1,-615.8] z[-18.0,21.9]**, centroide de vértices **(-648.0, 2.1)**, eje principal PCA **θ = -0.3623 rad** (rejilla urbana, igual que el marco Alameda) |
| Esri World Imagery z18 (recorte local `refs/urbanlab/zenea_esri_z18.png`, caja x[-980,-520] z[-240,220]) | Techo de la nave color crema, cúpula redonda del presbiterio, edificio-convento/Museo al sur con patio, layout de cuadrantes del jardín |
| `public/data/monumentos_centro.json` (MONUMENTOS-1) | Templo de San Francisco = relación OSM 4147402, `buildingIndex 5365`, `heroCandidate: true`, ejemplo INAH |
| `public/data/queretaro.json` | `landmarks.jardin_zenea = (-756.9, -1.4)`; parque grande pk[65] «Jardín Zenea» bounds x[-782.6,-698.2] z[-53.1,50.9]; cuadrantes pk[7..10], pk[18..20] |

## 3. Layout en coordenadas del juego (medido)

- **Jardín**: rectángulo pk[65] de 84.4 × 104 m (x[-782.6,-698.2], z[-53.1,50.9]),
  ejes alineados a la rejilla (sin rotación en el dato OSM del parque).
- **Kiosko**: centro del jardín en `lm.jardin_zenea = (-756.9, -1.4)` (donde hoy está el
  kiosko procedural; se conserva ese origen y su colisionador circular r6.2).
- **Fuente de Hebe**: ~15 m **al poniente** del kiosko (≈ `(-772, -6)`), según la geometría
  de las fotos (en `KioskJardinZenea.JPG` la fuente está a la izquierda del kiosko, muy
  próxima, y en la vista aérea el círculo claro de la fuente se ve al oeste del círculo
  del kiosko). Sin nodo OSM propio localizado: posición aproximada por foto, documentada
  como incertidumbre (ver §6).
- **Templo**: al oriente, tras la calle. Centroide (-648.0, 2.1), eje largo ESE–WNW con
  θ=-0.3623 rad. Fachada al poniente; torre en la esquina noroeste del frente;
  nave de ~46 m de largo × 14 m de ancho hacia el oriente; cúpula de presbiterio
  hacia el tercio oriental; ábside al oriente; capilla anexa baja al sur del frente
  (la Tercera Orden histórica); atrio/terraza al poniente de la fachada sobre la
  franja que hoy ocupa parcialmente `b[5313]`.
- **Jardineras**: las camas de los cuadrantes siguen los polígonos pk[7..10] y pk[18..20]
  ya presentes en `queretaro.json` (se modelan como bordes de cantera + flor + seto
  sobre esos contornos exactos, sin invadir andadores).

## 4. Paleta verificada en foto (base para texturas)

| Elemento | Color | Evidencia |
| --- | --- | --- |
| Muros del templo (nave, capilla) | Rojo terracota vivo `#b04a36` (oscurece a `#96402f` en sombra) | `churchqro.jpg`, `templo_desde_kiosko.jpg`, vista aérea («iglesia roja») |
| Torre y portada (cantera) | Rosa `#c39a7d` con juntas `#a37f63` | `churchqro.jpg` (tres cuerpos con arcos pareados, cúpula gallonada) |
| Techo de la nave | Crema arena `#d9c9a8` | Recorte Esri z18 y vista aérea (losa/teja clara) |
| Cúpula del presbiterio | Terracota tostada `#b98a63`, gallonada | Vista aérea + Esri (círculo sobre la nave) |
| Cúpula de la torre | Rosa-gris `#b59a8d`, gallonada, con linterna y cruz | `churchqro.jpg` |
| Kiosko: basamento y escalinatas | Cantera rosa oscura `#a87e66` | `KioskJardinZenea.JPG`, `churchqro.jpg` (escalinata de acceso) |
| Kiosko: herrería (columnas, barandal, ménsulas) | Negro verdoso `#23282a` | `KioskJardinZenea.JPG` (volutas y cenefa festonada del alero) |
| Kiosko: barandal superior | Madera oscura `#6e4a2f` | `templo_desde_kiosko.jpg` (pasamanos visto desde dentro) |
| Kiosko: techo | Gris verdoso oscuro `#39443f`; cúpula central clara `#b9b4a8` con crestería de hierro | `KioskJardinZenea.JPG`, vista aérea/picado (techo claro visto desde arriba) |
| Fuente de Hebe (pila, pedestal, cisnes, estatua) | Blanco marfil meteorizado `#e8e4da` | `fuente_hebe.jpg` (cisnes con alas desplegadas, Hebe con jarra en alto), `jardin_panoramica` (agua en chorros) |
| Agua de la fuente | Verde-azul `#3f7d74` | `jardin_panoramica.jpg` |
| Jardineras: borde | Cantera rosa `#bd9582`; seto `#33502c`; flor (bugambilia/rojo/dorado) sobre verde | `KioskJardinZenea.JPG` (topiarios redondos recortados), `jardin_picado.jpg` (camas con borde y macetones) |

## 5. Especificación geométrica del modelo (a construir en Blender, `scripts/blender/build_jardin_zenea.py`)

Origen del GLB = `lm.jardin_zenea (-756.9, -1.4)` en el juego, sin rotación;
Blender `(X=Δx, Y=-Δz, Z=altura)`, `export_yup=True`. Quema de altura (skirt) a -0.8 m.

- **Templo** (marco local PCA del polígono OSM, θ=-0.3623): nave u[-26,20] × v[-7,7]
  (muros z0–10.5 + techo crema a dos aguas), torre u[-27,-19] × v[-14,-6] en 3 cuerpos
  (z0–13 / 13–20 / 20–25 octagonal) + cúpula gallonada + linterna + cruz (tope ≈ 31 m),
  portada de cantera al poniente (pilastras, entablamento, puerta en arco oscura, ventana
  de coro, óculo), espadaña baja sobre la fachada, cúpula octagonal gallonada en
  u≈+13 (tambor z12–14.5, cúpula a ≈18 m, linterna), ábside semicircular al oriente,
  capilla sur u[-25,-9] × v[7,15] (h8), contrafuertes laterales, ventanas altas en arco,
  atrio al poniente u[-34,-26] (loseta de cantera, murete bajo con puerta, escalinatas).
  Huella de supresión = unión de nave+torre+capilla+atrio (**843 m²**, bounds
  x[-686,-624] z[-18,25] aprox. según marco).
- **Kiosko**: basamento octagonal r6.2 (z0–1.15) con escalinatas en 4 lados, barandal de
  herrería (montantes + pasamanos de madera, huecos en escalinatas), 8 columnas de hierro
  r5.2 a z5.6 con ménsulas de voluta (diagonales), techo octagonal sombrero (r6.8,
  z5.6–7.6) con cenefa festonada del alero, cúpula central clara + crestería de hierro
  calado (aro + remate). 12 m de diámetro total, ~10.5 m de alto.
- **Fuente de Hebe**: pila circular r3.6 (brocal blanco, listel, agua), pedestal central
  con molduras, taza media r1.7, **4 cisnes** en diagonales (cuerpo, cuello curvo, alas),
  columna superior con volutas, platillo de la estatua r0.95, Hebe (~1.8 m: vestido
  cónico, torso, cabeza, brazo alzado con jarra).
- **Jardineras**: por cada polígono pk[7..10]/pk[18..20]: muro-borde de cantera h0.5,
  lámina de flor inset 0.93 a z0.52 (textura), seto inset 0.78 a z0.78 (textura de follaje);
  2 macetones de hierro sobre bases de cantera en esquinas del círculo central.

## 6. Auditoría de huella (FIX-RENDERS) — antes de integrar

- Estado base auditado 2026-12-27: `audit_renders.py` = **0 solapes**. La iglesia
  procedural actual cae *dentro* del jardín (NE) y el kiosko procedural es un cono de
  cobre genérico: ambos se retiran y quedan solo como fallback de carga.
- Bajo la huella del templo hay: OSM `b[5365]` (142.0/143 m², el anfitrión principal),
  `b[5338]` (150.9/181, capilla sur), `b[5337]` (68.4/169), `b[5313]` (53.4/179, atrio),
  y el piloto Zenea `zenea[73]` (528.0/5850 m² — bloque catastral nave+Museo).
  `b[5366]` (0.0) y `b[5399]` (1.8) quedan **fuera**: el Museo y el anexo oriente se conservan.
- Plan de limpieza: (a) motor suprime por intersección de polígono exacto toda entrada
  OSM/piloto que toque la huella del templo (patrón Casa de la Corregidora), además de
  `srcIdx 5365`; (b) `zenea[73]` se **recorta en su JSON** restando la huella +0.35 m
  (queda polígono único de 5,288 m² con 2 patios: el Museo intacto), sin tirarlo;
  (c) se retira del DENUE la tienda **ARTESANIAS LA CHATA** (-640.5,-7.9) cuyo anfitrión
  `b[5365]` desaparece (509 → 508), mismo criterio que las torres de Alameda;
  (d) kiosko/fuente/jardineras caen dentro del parque pk[65] (sin edificios): se auditan
  como renders nuevos contra el resto y deben dar 0.
- Incertidumbres declaradas: posición exacta de la Fuente de Hebe (sin nodo OSM; ≈15 m al
  poniente del kiosko por geometría de foto), lado exacto de la torre sobre el frente
  (noroeste, por `churchqro.jpg` vista desde el kiosko), y detalle de la espadaña de
  fachada (inferida de la tipología franciscana; la torre domina en las fotos).

## 7. Optimización (obligatoria, patrón Santa Rosa HÉROE-4)

HD-first PBR (`loadPbrGlb`, dual HD↔PS1) con: merge por material (≤16 mallas),
texturas JPEG 256 px embebidas (cantera rosa con juntas, stucco rojo, follaje, flor,
teja crema) generadas por `scripts/blender/build_jardin_zenea_textures.py`,
`castShadow=false` en piezas finas (cristal/vidrio, agua, crestería, estatua),
`noPs1Snap` en agua/vidrio, `matrixAutoUpdate=false` en toda la jerarquía tras cargar,
meta < 1.2 MB y < 20k tris. Tras integrar: `audit_renders.py` debe seguir en **0** y
capturas en `zenea` (HD y PS1) + puntos fijos sin errores de consola.
