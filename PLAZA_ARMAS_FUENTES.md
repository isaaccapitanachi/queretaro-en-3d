# PLAZA_ARMAS_FUENTES.md — Documentación de la Plaza de Armas y la Fuente del Marqués

Preparado **antes** de modelar el hero landmark (encargo HÉROE-7, mismo protocolo que
HÉROE-4/5/6). Fotos locales en `refs/plazas/photos/` (`fuente_marques.jpg`,
`perrito.jpg`, `plaza_armas_panoramio.jpg`, `armas_hires_big.png` Esri z18).
La Casa de la Corregidora (lado poniente) ya es hero propio (HÉROE-3, `casa_corregidora.glb`)
y **no** se remodela; este hero cubre la fuente central, las jardineras y el marco de seto.

## 1. Qué es

- Plaza Mayor de Querétaro (trazada en 1537; «Plaza de Arriba», frente a las Casas Reales
  y de Cabildos, hoy Casa de la Corregidora al poniente). Polígono irregular disimulado
  por los andadores. En 1880 el mercado salió y la plaza se convirtió en jardín con bancas
  de hierro (1882).
- **Fuente del Marqués** («Fuente de los Perritos»): monumento a **Juan Antonio de Urrutia
  y Arana, Marqués de la Villa del Villar del Águila**, benefactor que costeó y dirigió la
  introducción del agua (atarjea y Acueducto de los Arcos, 1726–1738). Primera piedra
  28-mar-1843 (acta prefectura del Distrito): pedestal de cantera con inscripciones en las
  4 caras («Al Sr Marqués de la Villa del Villar del Aguila» / «Porque costeó y dirigió la
  introducción del agua á esta ciudad» / «Se consagra este monumento el año de 1843» /
  «El M. Y. Ayuntamiento en testimonio de pública gratitud»), columna de ~8–10 m con
  estatua de cobre, y **cuatro perros de plomo** en las esquinas arrojando agua por el hocico.
  Un cañonazo republicano en el Sitio de 1867 derribó la estatua.
- **Reconstrucción de 1892**: se retiró la columna y se erigió el pedestal actual, más
  bajo, de **cantera rosa**, con la estatua del Marqués labrada por **Diego Almaraz y
  Guillén** (de pie, con casaca y sombrero tricornio del siglo XVIII), placas conmemorativas
  («EL PUEBLO QUERETANO AL MARQUÉS DE LA VILLA DEL VILLAR DEL ÁGUILA… 1892») y los cuatro
  perros de cantera en las esquinas del basamento, agachados con la cabeza hacia fuera,
  echando chorros de agua a la pila circular que los rodea. Así luce hoy.
- El marco vegetal: **muros de laurel recortado** bordean la plaza (se ven tras los
  portales de la Casa), y cuatro **jardineras** elevadas rectangulares con friso de azulejo
  y flor roja ocupan los cuadrantes junto a la fuente.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| Wikipedia ES «Plaza de la Independencia (Querétaro)» | Cronología: mercado retirado 1880, bancas 1882, fuente 1843 (columna 10 m, estatua de cobre, 4 perros), cañonazo 1867, reconstrucción 1892 con estatua de cantera rosa de Diego Almaraz y Guillén |
| Transcripción del acta de primera piedra (28-mar-1843, UANL doc.) | Inscripciones originales del pedestal en las 4 caras, «cuatro perros de plomo… arrojando agua por el hocico», columna como de ocho metros |
| Azteca Querétaro / de-paseo (2024) | Estado actual: pedestal de cantera rosa 1892, escultura del Marqués, perros que echan agua por el hocico («Fuente de los Perritos») |
| El Universal Querétaro (2012) | Papel del Marqués (acueducto 1726–1738), modificaciones del monumento |
| Free Tours Free (guía Plaza de Armas) | Plaza peatonal rodeada de laureles recortados como muro verde; fuente con columna/estatua del caballero con casaca y perros de piedra en las esquinas |
| INAH Lugares, «Plaza de Armas» | Traza rectangular/polígono irregular, monumento central al Marqués |
| Wikimedia Commons | `Fuente del marques.jpg` (pedestal de dos cuerpos con placas 1892, perros en las 4 esquinas, chorros a la pila), `Perrito de la Fuente de los perritos.jpg` (detalle: perro agazapado de cantera rosa sobre la cornisa, cabeza baja, cola alzada, voluta bajo las patas), `Plaza de Armas y Fuente de los Perritos - panoramio.jpg` (jardineras con flor roja y friso, muro de seto, portales de la Casa) |
| Esri z18 recorte local (`refs/urbanlab/armas_hires_esri_z18.png`) | Rectángulo de setos bordeando el interior, fuente al centro, cuadrantes arbolados, explanada pavimentada |
| `queretaro.json` | `landmarks.plaza_armas = (-483.5, -2.4)`; parque pk[26] «Plaza de Armas», bounds **x[-521,-448] z[-40,41]**, 7 vértices (rejilla rotada) |

## 3. Layout en juego y paleta

- **Fuente** al centro exacto del parque (`lm.plaza_armas`): pila circular de cantera
  rosa r≈7 m; al centro, basamento cuadrado de dos cuerpos (inferior ~4.6 m de lado con
  paneles en relieve; superior escalonado con placas) coronado por la estatua del Marqués
  (~2.4 m, tricornio, casaca, de pie). Altura total ≈ 7.5 m. **Perros**: uno en cada
  esquina del basamento inferior, agazapados mirando en diagonal hacia fuera.
- **Jardineras**: 4 camas elevadas rectangulares (~13×4.5 m) en los cuadrantes, con
  costado de cantera/friso y flor roja densa.
- **Marco de seto**: setos recortados (~3.6 m) siguiendo el borde interior del pk[26].
- Paleta: cantera rosa `#c39a7d` (con juntas `#a37f63`) en todo el monumento, perros
  ligeramente más rojizos `#b08168`, estatua bronceado `#5a4632`, seto `#2f4d2a`,
  flor roja `#b03a48`, agua `#5d8a80`, herrería `#23282a`.

## 4. Huella y limpieza

El parque pk[26] no contiene edificios OSM ni huellas UrbanLab (0 intersecciones >5 m²
auditadas) ni locales DENUE. La fuente procedural actual (`city.ts` §6, cilindro +
estatua genérica) se retira a fallback `.catch()`; el hero (pila r7.5, jardineras,
seto interior) queda contenido en pk[26] ⇒ cero solape, verificado con `audit_renders.py`.
Los árboles GLB de la plaza (clusters actuales) se conservan dentro de los cuadrantes.
