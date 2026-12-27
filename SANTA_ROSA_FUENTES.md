# SANTA_ROSA_FUENTES.md — Investigación Arquitectónica y Levantamiento del Templo de Santa Rosa de Viterbo

> **Propósito:** Fuente única de verdad arquitectónica, cromática, geométrica y de limpieza de terreno para modelar el héroe **Templo de Santa Rosa de Viterbo** (`public/models/santa_rosa_viterbo.glb`, pipeline **HD-first → PS1 derivado**) en **Querétaro en 3D**.
>
> **Cumplimiento de licencias:** **Cero datos de Google Maps / Places / Open Buildings.** Todo proviene de **OpenStreetMap (ODbL)**, **Wikidata**, **Wikimedia Commons (CC BY / CC BY-SA)**, **INAH / fuentes históricas públicas**, **Catastro UrbanLab Qro 2016**, **AWS Terrain Tiles / Copernicus DEM**, **INEGI DENUE** y **GTFS AMEQ**.

---

## 1. Ficha histórica y estilística

- **Nombre:** Templo (y Ex Convento) de Santa Rosa de Viterbo.
- **Ubicación real:** Centro Histórico de Santiago de Querétaro — manzana delimitada por **Calle José María Arteaga** (N), **Calle Ezequiel Montes** (O), **Calle Melchor Ocampo** (E) y **Av. Ignacio Zaragoza** (S), frente a la **Plaza Mariano de las Casas**.
- **Identificadores abiertos:** OSM `way 315814400` (`amenity=place_of_worship`, `building=temple`, `building:architecture=baroque`), Wikidata **`Q56354202`**, `public/data/queretaro.json` índice **`b[7]`**, `public/data/monumentos_centro.json` (`heroCandidate: true`, `inahDocExample: true`, actualmente `status: "procedural"`).
- **Época y autores:** Finales del s. XVII a **1752**. Obra atribuida al arquitecto queretano **Francisco Martínez Gudiño** (incluida la solución estructural de los *botareles* invertidos) y al arquitecto, escultor y relojero **Ignacio Mariano de las Casas** (portadas, torre, reloj y gran parte del programa barroco / retablos).
- **Estilo:** **Barroco queretano del s. XVIII** con notables acentos **mudéjares/manieristas** (cúpula bulbosa polilobulada de la torre, tambor octagonal profusamente moldurado, aplanados con decoración geométrica pintada en *trompe-l'œil*).
- **Conservación reciente (2023–2025):** Intervenciones de recimentación (micropilas y trabes de liga), consolidación de aplanados y **reintegración cromática de pintura mural exterior** bajo normatividad INAH (~700 m² de fachada ornamental), preservando el esquema histórico de estuco marfil-crema con sillares simulados gris pizarra y rombos terracota.

---

## 2. Orientación exacta y sistema de coordenadas del juego

Origen local de `queretaro.json`: `{ lat: 20.593, lon: -100.385 }` (`+X` este, `-Z` norte, `+Y` arriba).

- **Centroide de `b[7]` (`origin`):** `x = -1207.225`, `z = 547.950`.
- **Rotación Three.js Y-up (`rotationY`):** **`0.327739 rad` (`+18.778°`)** — alinea `local +X` con el eje largo `v3 → v0` (Oeste → Este) y `local -Z` con la normal de la fachada principal hacia **Calle José María Arteaga** y **Plaza Mariano de las Casas**.
- **Orientación de ejes locales:**
  - **`+X` (Este):** Torre-campanario y unión con el ala oriente del Ex Convento / CEART (`u[1175]`).
  - **`-X` (Oeste):** Bahía oeste y paño lateral que da al ras de **Calle Ezequiel Montes** (sentido vehicular sur).
  - **`-Z` (Norte):** **Fachada principal monumental** (torre + bahías de ventanas + portadas gemelas + 2 *botareles* + cúpula detrás + atrio elevado + escalinata continua) mirando hacia **Calle José María Arteaga** y **Plaza Mariano de las Casas**.
  - **`+Z` (Sur):** Muro posterior adosado al claustro del Ex Convento / CEART (`u[1175]`, altura `9.4 m`; el tramo superior del templo sobresale limpiamente sobre la azotea conventual).

```text
          Plaza Mariano de las Casas (cruzando Arteaga, norte -Z)
    ─────────────────── Calle José María Arteaga (→ O) ───────────────────
    [banqueta ~1.7–2.2 m]
    ┌─────────────────────────────────────────────────────────────────────┐ z = -11.90
    │  Escalinata continua de cantera (4–5 esc.; 2 esc. bajo torre E)    │
    ├─────────────────────────────────────────────────────────────────────┤ z = -10.45
    │  Atrio elevado (cantera rosa-gris + mojoneras) + base 2 botareles   │
    ╞═══════════════╤══════════════════════╤════════════╤════════╤════════╡ z = -8.15 (b[7] N)
    │  Bay 6 Oeste  │  Bay 5 Botareles (2) │ Bay 4  │B3 │  B2    │B1│Torre│
    │  (1 vent sup) │  + Gran Arco +       │ Port.  │P. │(2×2 v) │  │(E,  │
    │               │  Cúpula octagonal    │ gemela │g. │        │  │reloj│
    │  al ras de    │  atrás               │ S.Rosa │S.F│        │  │3 c.)│
    │  Ezequiel M.  │                      │        │   │        │  │     │
    └───────────────┴──────────────────────┴────────┴───┴────────┴──┴─────┘ z = +8.17 (b[7] S)
    x = -29.10          -18.0   -6.9       -4.85..+8.65          +22.9  +29.05
                          └── Ex Convento / CEART (u[1175]) ──┘
```

*(Diagrama a escala con polígonos reales OSM/UrbanLab/DEM disponible localmente en `refs/santa_rosa/site_plan.png`.)*

---

## 3. Volumetría y elevación verificada bahía por bahía (Este → Oeste)

Medidas horizontales ancladas al polígono OSM **`b[7]` (`58.15 × 16.32 m`)** y elevaciones verificadas contra la toma aérea frontal de drone **`Queretaro_2023_Santa_Rosa.jpg`** (4 escalas independientes convergen en `~10.1–10.6 px/m`: longitud `b[7] = 58.09 m`, autos estacionados `4.4 m`, personas `1.70 m` y proporción puerta/persona en `Exterior_06.jpg`):

| Bahía (`localX`) | Ancho | Elementos arquitectónicos exactos |
| --- | ---: | --- |
| **Bay 0 · Torre-campanario** (`+22.90..+29.05`) | `6.15 m` | Basamento cuadrado de estuco crema con almohadillado gris en esquinas, **óculo tetralobulado** bajo y ventanita alta. **2 cuerpos de campanario** en cantera rosa-café con vanos en arco de medio punto y campanas. En el primer cuerpo: **reloj monumental de 3 carátulas** (N, E, O — primero de América, atrib. I. M. de las Casas). Remata con **cúpula bulbosa/polilobulada mudéjar** en piedra/pizarra gris oscuro, **chapitel piramidal con crestería/festones** y cruz de hierro. |
| **Bay 1 · Paño E angosto** (`+17.55..+22.90`) | `5.35 m` | Estuco crema liso con cenefa terracota de rombos; **2 ventanas rectangulares enrejadas apiladas** con marcos de cantera rosa; gárgola cañón sobre pilastra. |
| **Bay 2 · Paño E ancho** (`+8.65..+17.55`) | `8.90 m` | Estuco crema liso con cenefa terracota; **2 ventanas rectangulares enrejadas apiladas** con marcos de cantera rosa; gárgolas diagonales de cantera/hierro sobre pilastras. |
| **Bay 3 · Portada gemela E** (`+2.25..+8.65`) | `6.40 m` | **Portada barroca gemela #1** en cantera rosa-café: arco de medio punto con concha/clave labrada, puertas dobles de madera oscura tallada, pilastras estriadas, friso y cornisa. Arriba: **hornacina con escultura de San Francisco** flanqueada por columnillas y obeliscos. En nivel alto: ventana enrejada enmarcada por roleos terracota/ocre pintados. |
| **Bay 4 · Portada gemela O** (`-4.85..+2.25`) | `7.10 m` | **Portada barroca gemela #2** simétrica a la #1: idéntico marco de cantera, puertas dobles talladas, **hornacina con escultura de Santa Rosa de Viterbo**, y ventana alta con decoración vegetal pintada. |
| **Bay 5 · *Botareles* y crucero** (`-20.00..-4.85`) | `15.15 m` | Paño central ligeramente saliente (`+0.5 m` al norte) con **gran arco de medio punto remetido** (dovelas grises pintadas) que enmarca fondo crema con **medallón oval pintado, filacteria/listón ondulante terracota** y ventana alta enrejada. Flanqueado por **EXACTAMENTE 2 arbotantes / *botareles* invertidos monumentales** en `localX = -6.9` y **`-18.0 m`** (separación `11.1 m` entre ejes): pilares de sillar gris/rosa de ~`8.2 m`, gran voluta en espiral/abanico radial hacia arriba y afuera, **mascarón policromado grotesco/burlesco** al frente en ocre-terracota (ver foto `SantaRosaViterbo_Querétaro1.jpg`) y **remate en jarrón/urna bulbosa** (`~13.0 m`). |
| **Bay 6 · Paño O esquina** (`-29.10..-20.00`) | `9.10 m` | Paño crema liso con **1 sola ventana rectangular alta enrejada**, **zócalo/rodapié alto de cantera rosa** en la base, pilastra esquinera de sillares grises + banda terracota de rombos, gárgola y pináculo. Al ras de **Calle Ezequiel Montes** (sin voladizos). |

### Cúpula del crucero (tras Bay 5, `localXZ ≈ [-12.4, 0.0]`)
- **Tambor octagonal alto** (`Ø ≈ 10.8 m`, alto `~7.6 m`) en cantera rosa-café, con **8 ventanas arqueadas** flanqueadas por **medias columnas anilladas pareadas** en cada arista, frontones curvos/rotos y 8 remates/pináculos esquineros.
- **Media naranja de 8 gajos** (`alto ~7.2 m`) en **terracota/salmón rosado mate con nervaduras de cantera** e **incrustaciones puntuales de tableros de azulejo talavera azul-blanco y crema** (1 cuadro + 1 rombo por gajo — **NO** es cúpula completamente azul).
- **Linternilla octagonal** (`alto ~3.8 m`) de cantera rosa-café con vanos arqueados y **cruz patriarcal/doble de hierro forjado**.

### Pretil, azotea y remates
- **Crestería / balaustrada calada** en todo el coronamiento del perímetro (`+1.7 m` sobre cornisa) con **7 pináculos piramidales escalonados** con bola superior alineados sobre las pilastras.
- **Azotea plana impermeabilizada en rojo carmesí / ladrillo quemado (`#8a322d`)** — confirmado directamente en la vista de drone 2023 (`Queretaro_2023_Santa_Rosa.jpg`).

### Alturas de referencia (metros sobre `streetY` de Calle Arteaga)
- **Atrio elevado (`templeBaseY`):** `+0.80 m` *(centro/oeste; baja a `~0.35–0.45 m` junto a la torre E).*
- **Cornisa principal de nave:** `18.4 m` (`17.6 m` sobre el atrio).
- **Balaustrada / crestería:** `20.1 m`.
- **Puntas de pináculos:** `22.8 m`.
- **Cúpula del crucero:** fin tambor `27.0 m` · cima media naranja `34.2 m` · linternilla `38.0 m` · cruz **`39.6 m`**.
- **Torre-campanario:** cuerpo 1 (reloj) `24.6 m` · cuerpo 2 (campanario) `29.4 m` · cima cúpula bulbosa gris oscuro `34.3 m` · chapitel `40.0 m` · cruz **`42.0 m`**.

---

## 4. Hallazgo clave sobre las **escalinatas** y el atrio exterior

> **Aclaración arquitectónica verificada con fotografía directa (2006, 2012, 2020, 2021 y 2023):**
> - **En el exterior (Calle José María Arteaga frente a Plaza Mariano de las Casas)** el Templo de Santa Rosa de Viterbo **NO tiene una gran escalinata monumental de 15–20 peldaños** estilo catedral. La famosa *«escalinata de arcos volados»* que citan las guías turísticas se encuentra **dentro del Ex Convento (CEART)**, no en la fachada a la calle.
> - **Lo que SÍ existe en el exterior y debe modelarse fielmente:**
>   - Una **plataforma atrial elevada continua** a todo lo largo de la fachada norte (`localZ = -10.45 .. -8.15`, `2.30 m` de profundidad, donde apoyan los dos pilares de los *botareles* y abren las portadas gemelas).
>   - A lo largo del borde norte (`localZ = -11.90 .. -10.45`, `1.45 m` de huella), una **escalinata/gradas continuas de cantera** de **4 a 5 escalones** (`contrahuella ≈ 0.17 m`, `huella ≈ 0.32 m`, desnivel total **`dropM = 0.80 m`** respecto al pavimento de Arteaga): **4 escalones** en las portadas gemelas, **5 escalones** en la zona oeste de *botareles*/Bay 6 (con el zócalo/rodapié rosa más alto por la leve caída del terreno hacia el SO), y **2 escalones bajos** en el extremo este junto a la base de la torre.
>   - **Mojoneras/bolardos bajos cuadrados de cantera labrada** (`~8` piezas) marcando el borde del atrio/escalinata.
>   - **Verificación vial:** al llegar a `localZ = -11.90`, la última grada queda **`1.72 m` detrás de la guarnición (`0.50·w`)** y **`2.20 m` detrás del asfalto (`0.42·w`)** de Calle Arteaga (`r[100]`, `w = 6.0 m`), coincidiendo al decímetro con la franja de banqueta/estacionamiento real observada en `Queretaro_2023_Santa_Rosa.jpg`.
>   - **Lado oeste (Ezequiel Montes, `r[64]`):** el eje vial está a `4.02 m` del muro `b[7]` (borde de asfalto a **`0.11 m`–`0.24 m`**), por lo que **no se proyectan escalones ni voladizos al oeste de `localX = -29.10`**.

---

## 5. Paleta cromática verificada (2020–2025)

> **Corrección crítica:** el color **ocre-amarillo** corresponde al **patio interior del Ex Convento / CEART** (`Jardín_Templo_de_Santa_Rosa_de_Viterbo2.jpg`), **NO** a la fachada exterior del templo. La fachada exterior real (verificada en 2012, 2020, 2021 y **drone junio 2023**) combina estuco marfil-crema, sillares fingidos gris pizarra, bandas terracota y cantera rosa-café.

| Material / Zona | Hex objetivo PBR | Referencia verificada | Uso en el modelo |
| --- | :---: | --- | --- |
| **Estuco marfil-crema** (paramentos) | `#e6dccb` | `2023` `#eedcc3`/`#e5cbbc`, `2020` overcast | Paños lisos de nave, torre baja y muro sur superior |
| **Estuco campo de gran arco** | `#d8ccb7` | `2020` `Exterior_01`, `2023` drone | Fondo remetido bajo el arco de los *botareles* |
| **Sillar fingido gris pizarra** | `#7b8189` | `2012` / `2020` `Exterior_04` | Pilastras almohadilladas, dovelas del arco, base *botareles* |
| **Sillar fingido gris claro** | `#c4c4c0` | `2012` / `2020` `Exterior_04` | Bloques alternos del almohadillado |
| **Cenefa de rombos terracota** | `#b57c73` | `2020` `Exterior_04`, `2021` | Bandas verticales en pilastras, filacteria y marcos de ventana |
| **Cantera rosa-café queretana** | `#8f6158` | `2023` `#a37a5b`/`#7d513d`, `2020` | Tambor de cúpula, linternilla, cuerpos de torre, portadas gemelas |
| **Cantera oscura / sombra envejecida** | `#6b4741` | `2012` / `2020` `Exterior_06` | Relieves, molduras profundas, cornisas de portadas |
| **Cantera pálida / pináculos** | `#c7c0b5` | `2020` `Exterior_04` | Balaustrada calada, 7 pináculos piramidales, urnas |
| **Zócalo / rodapié rosa** | `#94685d` | `2023` `#8e7053`, `2020` `Exterior_01` | Base perimetral de sillar expuesto (más alta hacia el O) |
| **Media naranja terracota-salmón** | `#a66c62` | `2020` `#a3807c`, `2012` sol | Casquete de la cúpula del crucero (mate/mineral, roughness ~`0.78`) |
| **Azulejo talavera azul** | `#3f6082` | `2012` / `2020` `Exterior_01` | Tableros incrustados (cuadros y rombos) en gajos (roughness ~`0.22`) |
| **Azulejo talavera crema-blanco** | `#e2dccb` | `2020` `Exterior_01`, `2023` | Fondos/alternancia de los tableros de azulejo |
| **Cúpula bulbosa de torre (pizarra)** | `#484d57` | `2020` `Exterior_04` | Chapitel bulboso mudéjar oscuro y cono escalonado |
| **Carátula de reloj** | `#eae3d2` | `2020` `Exterior_04` | 3 esferas con numeración romana negra (`#1e1b1a`) |
| **Madera tallada de portones** | `#2d211b` | `2020` `Exterior_06` | Dobles puertas artesanadas con arco y clavos |
| **Herrería / rejas / cruces** | `#222428` | `2020` `Exterior_04` | Rejas de ventanas, cruces de torre y linternilla |
| **Mascarones policromados** | `#b25f36` | `2006` `SantaRosaViterbo_Querétaro1` | Rostros en volutas de los 2 *botareles* |
| **Azotea roja impermeabilizada** | `#8a322d` | `2023` `#7c342d`/`#722a39` | Azotea plana de nave y cubiertas superiores |
| **Cantera atrio y escalinatas** | `#b49e8d` | `2012` / `2023` | Losas del atrio, 4–5 escalones continuos y mojoneras |
| *(Contexto CEART, no del templo)* | `#c2995c` | `2018` `Jardín_Templo...2.jpg` | Solo patio interior del Ex Convento |

---

## 6. Relieve DEM exacto (`queretaro_dem.json`)

- **Elevación en origen (`-1207.225, 547.950`):** `originDemY = -17.0544 m`.
- **Esquinas de `b[7]`:**
  - `v0` NE (torre): `-16.989 m`
  - `v1` SE (CEART): `-17.040 m`
  - `v2` SW (Ezequiel): `-17.114 m`
  - `v3` NW (Ezequiel): `-17.072 m`
  - Pendiente total a través de los `58.1 m`: **`0.125 m`** (desciende suavemente hacia el SO).
- **Calle José María Arteaga (`r[100]`, cinta menor `+0.08 m`, guarnición `+0.065 m`):** DEM eje `-16.96 m` (E) a `-17.05 m` (O). `streetY` promedio al pie de escalinata (`z = -11.90`): **`-16.96 m`** (`DEM -17.04 + 0.08`).
- **`groundSink` en `src/city.ts`:** el `0.22 m` (`L3307`) aplica **únicamente** al recorte del cauce del Vertical Slice Av. Universidad; Santa Rosa se apoya en `sampleY(origin.x, origin.z) = -17.0544 m`.
- **Niveles locales en el `.glb` (`minY` / `streetY` / `templeBaseY`):**
  - Faldón/cimentación enterrado: **`minY = -2.20 m`** (garantiza 0 flotación en la esquina baja SW y ante cualquier variación de terreno).
  - Pie de la última grada (calle): **`y ≈ +0.02 m`** (continuación limpia sobre la cinta de calle/banqueta de Arteaga).
  - Nivel del atrio / piso de portadas: **`y ≈ +0.85 m`** (`dropM = 0.80 m`, 4–5 escalones continuos; **2** en el tramo E bajo la torre).

---

## 7. Auditoría de limpieza y solapes (`heroFootprintWorld = 1,167.1 m²`)

**Polígono total del héroe (`refs/santa_rosa/site_survey.json` → `heroFootprintWorld`):**
`[(-1238.61, 546.05), (-1183.55, 527.33), (-1177.09, 546.33), (-1232.15, 565.05)]` (`58.15 × 20.07 m`, abarca `b[7]` completo + franja norte de `3.75 m` para *botareles*, atrio y escalinata continua).

| Capa / Elemento | Índice / Ubicación | Relación / Solape | Acción requerida (`@sr-cleanup`) |
| --- | --- | --- | --- |
| **Iglesia procedural anterior** | `src/city.ts:2640` `addChurch(lm.santa_rosa...)` | Doble render (`14×30 m` + arbotantes falsos) | Mover dentro de `.catch()` como fallback solo si falla `loadPbrGlb('./models/santa_rosa_viterbo.glb')` |
| **OSM templo host** | `queretaro.json` **`b[7]`** (`way 315814400`) | Host exacto (`946.28 m²`) | Ya suprimido en `src/city.ts:936` (`entry.srcIdx === 7`) y `audit_renders.py:92`. **Mantener suprimido.** |
| **UrbanLab Centro Poniente** | **`u[1175]`** (Ex Convento / CEART, `2,683.9 m²`, `h=9.4`) | **SOLAPE `17.23 m²`** en la franja norte (`lz = -9.42..-8.40`, `lx = +10.2..+29.05`, frente a las portadas/torre!) | **Recortar limpiamente** en `scripts/build_urbanlab_poniente.py` usando `heroFootprintWorld` (o `santa_rosa_footprint.json`), **conservando** el ala E (`lx > +29.05`) y el claustro S (`lz > +8.17`). |
| **UrbanLab Centro Poniente** | `u[1119]` (`195.1 m²`, `h=5.8`) | `dist = 16.3 m` (al otro lado de Arteaga, borde O de Plaza Mariano de las Casas) | Mantener fuera de este cambio (ver nota de contexto abajo). |
| **Otros `urbanlab_*.json`** | Los otros 7 pilotos | `0` huellas en `< 25 m` | Ninguna acción. |
| **Auditoría de renders** | `refs/urbanlab/audit_renders.py:183` | Tenía rect procedural `14×30` `rot=0.1` | Sustituir por polígono exacto `santa_rosa_footprint.json` y exigir **`TOTAL solapes >5 m² = 0`**. |
| **Inventario de monumentos** | `public/data/monumentos_centro.json` (`b[7]`) | `status: "procedural"` | Actualizar a `"blender-hero"`. |
| **DENUE** | `denue[365]` *Anticuario Cronos Cafe* (`58.2 m`), `denue[499]` *Miscelanea Arteaga* (`64.4 m`) | Fuera de huella (al norte de la plaza) | **Conservar intactos.** `0` negocios anclados a `b[7]`. |
| **QroBus GTFS** | `qbus[55]` **`P-0981`** *Ezequiel Montes/Templo de Santa Rosa* (`-1235.0, 601.1`) | `dist = 60.0 m` SO sobre Ezequiel Montes | **Conservar intacto.** |
| **Árboles OSM** | `queretaro.json` `trees` | **`0` árboles en `< 60 m`** | Ninguno que invada. *(Revisar en `city.ts` que ningún árbol procedural caiga dentro de `heroFootprintWorld` ni frente a la escalinata.)* |

### Hallazgo fuera de alcance (contexto para futura etapa de Plaza Mariano de las Casas)
En `public/data/queretaro.json`, **Plaza Mariano de las Casas** (`relation 3236581` / `way 207125979`, al norte de Arteaga a `~11 m` de la escalinata) **no está incluida en `parks`**. Por ello, cuatro cajas OSM genéricas (`b[4416]`, `b[4441]`, `b[4474]` —encima de la fuente `way 239956085`— y `b[4503]`) y el recorte `u[1119]` permanecen hoy dibujados sobre la plaza. No tocan al Templo de Santa Rosa (`dist > 15 m`), por lo que se documentan **fuera de alcance** de esta etapa (`un cambio = una etapa`) y quedan como excelente candidato para un futuro ticket de *Plaza Mariano de las Casas*.

---

## 8. Fuentes abiertas y archivos locales (`refs/santa_rosa/`, no versionados)

| Archivo local | Fuente / Licencia | Fecha | Qué valida |
| --- | --- | :---: | --- |
| `Queretaro_2023_Santa_Rosa.jpg` | Wikimedia Commons · `File:Queretaro Mexico Santa Rosa de Viterbo.jpg` | 2023-06 | **Drone frontal casi ortográfico:** azotea roja carmesí, 7 bahías exactas, proporciones reales, estado cromático 2023, relación calle/atrio/plaza y ala CEART |
| `Templo_de_Santa_Rosa_de_Viterbo_Querétaro.jpg` | Wikimedia Commons · CC BY-SA 4.0 | 2021-09 | Color general 2021, cúpula, torre y letras *QUERÉTARO* en plaza |
| `Templo_de_Santa_Rosa_de_Viterbo_(Querétaro).jpg` | Wikimedia Commons · CC BY-SA 4.0 | 2021-09 | Detalle de coronamiento, balaustrada, pináculos, torre y cúpula |
| `Exterior_de_la_Iglesia_de_Santa_Rosa_de_Viterbo_en_Querétaro_01.jpg` | Wikimedia Commons | 2020-07 | Gran arco, *botareles*, medallón oval, filacteria, tambor y azulejos de cúpula |
| `Exterior_de_la_Iglesia_de_Santa_Rosa_de_Viterbo_en_Querétaro_04.jpg` | Wikimedia Commons | 2020-07 | Torre de 2 cuerpos, reloj de 3 carátulas, cúpula bulbosa gris oscuro, Bay 0/1/2/3 |
| `Exterior_de_la_Iglesia_de_Santa_Rosa_de_Viterbo_en_Querétaro_06.jpg` | Wikimedia Commons | 2020-07 | Escala humana vs portada gemela, talla de puertas oscuras, cantera y sillares |
| `Santa_Rosa_del_Viterbo_Queretaro.JPG` | Wikimedia Commons · CC BY-SA 3.0 | 2012-09 | **Mejor vista de los 4–5 escalones continuos, mojoneras y atrio elevado** bajo sol |
| `SantaRosaViterbo_Querétaro1.jpg` | Wikimedia Commons · CC BY-SA 3.0 | 2006-05 | Close-up de **mascarón policromado** en voluta del *botarel* |
| `SantaRosaViterbo_Querétaro2.jpg` | Wikimedia Commons · CC BY-SA 3.0 | 2006-05 | Relación Plaza Mariano de las Casas — Arteaga — escalinata — fachada |
| `Queretaro_2011_-_16.jpg` | Wikimedia Commons · CC BY-SA 3.0 | 2011-06 | Panorama completo fachada + ala CEART oriente |
| `Calle_Ezequiel_Montes_(Santiago_de_Querétaro).jpg` | Wikimedia Commons | 2021-09 | Vista poniente desde Ezequiel Montes, cúpula, Bay 6 y portales de plaza |
| `Jardín_Templo_de_Santa_Rosa_de_Viterbo2.jpg` | Wikimedia Commons · CC BY-SA 4.0 | 2018-01 | Confirma que el ocre-amarillo es del claustro CEART (no fachada exterior) |
| `overpass_raw.json` | OpenStreetMap Overpass API (ODbL) | 2026-12 | Vías `315814400`, `207125979` (Plaza), `239956085` (Fuente), calles y banquetas |
| `site_plan.png` · `_ruler_2023.png` · `site_survey.json` | Generados localmente para este swarm | 2026-12 | Plano geométrico exacto, regla de medición en px y spec JSON para Blender/cleanup |

*(Nota: `SantaRosaViterbo_Querétaro3.jpg` en el geosearch de Commons corresponde en realidad al Templo de Santo Domingo — excluido como referencia arquitectónica.)*

**Referencias web abiertas consultadas:** Wikipedia ES (*Templo de Santa Rosa de Viterbo*), Wikidata (`Q56354202`), Municipio de Querétaro / INAH (notas de conservación y pintura mural 2023–2025), IMPLAN Querétaro y México Desconocido / Ciudades Patrimonio (atribución de autores, reloj de 3 carátulas, portadas gemelas y *botareles*).
