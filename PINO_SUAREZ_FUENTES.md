# PINO_SUAREZ_FUENTES.md — Calle José María Pino Suárez y Templo de Santo Domingo

Levantamiento documental y topográfico preparado **antes** de modelar los dos héroes del conjunto:
1. **`santo_domingo.glb`** — Templo y Ex Convento de Santo Domingo, Capilla de la Tercera Orden, Capilla del Rosario, atrio abierto, ala conventual norte de 4 arcos y cruz atrial (`@ps-church`).
2. **`pino_suarez_block.glb`** — Tramo emblemático de **Calle José María Pino Suárez** entre **Calle Melchor Ocampo** y **Calle Vicente Guerrero** (`131.08 m`), incluyendo la **Fuente de Santo Domingo (Caja de Agua)** en la esquina, fachadas coloniales de ambos costados, cascadas de bugambilia, ciprés, arbolitos podados, bolardos y mobiliario (`@ps-street`).

> **Regla de licencias:** toda la geometría, coordenadas, cotas y nombres provienen de fuentes abiertas (**OpenStreetMap / ODbL**, **UrbanLab Querétaro Catastro 2016**, **Esri World Imagery z19** solo verificación cenital, **INEGI DENUE**, **DEM AWS/Copernicus**, **INAH / Wikipedia / Wikimedia Commons CC BY-SA**). Las fotografías subidas por el usuario se usaron exclusivamente como **referencia visual** (cero datos, coordenadas o texturas de Google Maps en el repo).

---

## 1. Corrección topográfica clave respecto al encargo inicial

El levantamiento sobre coordenadas reales de `queretaro.json` y Overpass OSM corrige la orientación cardinal descrita de memoria en el brief:

- **Calle Melchor Ocampo × Pino Suárez** está al **poniente** (`-1142.4, 352.4`).
- **Calle Vicente Guerrero × Pino Suárez** está al **oriente** (`-1018.3, 310.2`). *(Allende queda una cuadra más al oriente, en `-858.2, 256.4`.)*
- **Longitud exacta del tramo:** **`131.079 m`**, rumbo **ENE** (`dir = (0.946759, -0.321944)`, acimut `-18.781°`, `rotationY = +0.327782 rad`).
- **La Fuente de Santo Domingo (Caja de Agua)** se ubica en la esquina **nororiente de Melchor Ocampo × Pino Suárez** (`Pino Suárez 58`, nodo OSM `4434591493`, esquina SW de `cp[910]`), **no** en Allende.
- **La postal clásica de Pino Suárez** mira hacia el **oriente-nororiente (ENE)** desde Melchor Ocampo:
  - **Izquierda (acera norte):** Fuente de Santo Domingo (`cp[910]`) → casa rosa viejo (`cp[905]`) con gran cascada de bugambilias fucsia y morada.
  - **Derecha (acera sur):** esquina naranja terracota (`cp[936]`) → casonas ocre/verde salvia (`cp[932]`, `cp[929]`, `cp[921]`) → ciprés y arbolitos podados → al fondo las **3 cúpulas rojas**, **torre central de 3 cuerpos** y **campanario norte** de Santo Domingo.
- **La doble portada y el atrio de Santo Domingo** miran al **oriente** hacia **Calle Vicente Guerrero** (`(-1018.3, 310.2) → (-983.9, 454.3)`):
  - **Izquierda (sur):** ala conventual de 2 niveles con **4 arcos de medio punto** (`cp[911]` cara norte).
  - **Centro-izquierda:** portada principal del **Templo de Santo Domingo** (`b[3]`) con frontón ondulado y medallón mariano oval.
  - **Centro-derecha:** portada barroca de la **Capilla de la Tercera Orden** (`b[4]`) con estípites/atlantes tallados, conchas y óculo vitral de la paloma.
  - **Entre ambas portadas:** **torre central de 3 cuerpos** en crema y rojo carmesí.
  - **Esquina noreste sobre Pino Suárez:** **campanario menor** de un solo arco con campana.

---

## 2. Ficha histórica y arquitectónica (fuentes abiertas)

### Templo y Ex Convento de Santo Domingo
- **Nombre histórico:** Convento de los Santos Apóstoles Pedro y Pablo / **Templo de Santo Domingo** (Orden de Predicadores).
- **Fundación:** licencia real del **28 de junio de 1692**; capítulo provincial de **1693** por iniciativa de **fray Felipe Galindo** con patrocinio de **Juan Caballero y Ocio** para administrar las misiones dominicas en la Sierra Gorda.
- **Construcción del templo:** concluido entre **1697** (dos inscripciones) y el **27 de marzo de 1701** (dedicación formal). Planta de cruz latina, atrio abierto hacia el oriente y convento/claustro al sur.
- **Capillas anexas (siglo XVIII):**
  - **Capilla de la Tercera Orden** (dedicada originalmente a Santa Rosa de Lima, c. **1740–1759**; atribuida al círculo de **Mariano de las Casas**): portada barroca gris-rosa con dos esculturas/estípites laterales, veneras, cartela fitomorfa y óculo vitral circular con paloma del Espíritu Santo.
  - **Capilla del Rosario:** capilla anexa dominica del siglo XVIII; en la vista cenital Esri z19 el cuerpo norte (`b[4]`) aloja **dos grandes cúpulas rojas** alineadas E–O junto a la cúpula principal de `b[3]` (**3 cúpulas rojas en total**).
- **Leyes de Reforma:** entregado al gobierno en **1859–1860** por el último prior fray Miguel Loaria; hoy forma parte de la Zona de Monumentos Históricos de Querétaro (UNESCO).
- **Cruz atrial:** cruz monolítica de cantera rosa sobre pedestal escalonado cuadrado con relieves de las ***Arma Christi*** (*INRI*, *SPQR*, escalera, gallo, jarro, lanza, tenazas, dados).

### Fuente de Santo Domingo (Caja de Agua / «La Estampa»)
- **Placa oficial UNESCO / Zona de Monumentos Históricos de Querétaro** (verificada en Wikimedia Commons):
  > *«Se construyó en el siglo XVIII para abastecer de agua limpia a los frailes del convento de Santo Domingo y a los habitantes del mismo barrio. Fabricada con cantera rosa, cuenta con dos arcos de medio punto y una bóveda de arista. Construcciones como esta, distribuidas en espacios públicos y privados de la ciudad, eran llamadas "cajas de agua" por su estructura rectangular.»*
- Vinculada a la red hidráulica del **Acueducto de Querétaro** (concluido en **1738** bajo el Marqués de la Villa del Villar del Águila).
- Ubicada en la esquina **Pino Suárez Poniente × Melchor Ocampo** (`Pino Suárez 58`, nodo OSM `4434591493`). Conserva surcos/muescas de cántaros en los bordes del pretil de cantera rosa, escalón perimetral, interior terracota con guardapolvo gris claro y rosetón de cantera del caño.

### Fuentes consultadas (verificadas 2026-12-28)
| Fuente | Aporte |
| --- | --- |
| **INAH** (`lugares.inah.gob.mx`) / **Wikipedia ES** (*Templo de Santo Domingo (Querétaro)*) | Historia 1692–1701, misiones Sierra Gorda, capillas de la Tercera Orden (c. 1740) y del Rosario, Leyes de Reforma 1859–1860 |
| **El Universal Querétaro / Quadratín / Okey Querétaro** | Historia hidráulica y denominación «Caja de Agua de Santo Domingo / La Estampa» en Pino Suárez × Melchor Ocampo |
| **Overpass OSM (ODbL)** | `way 315519588` (`b[3]`, `Templo de Santo Domingo`), `way 315519591` (`b[4]`), `way 309147884` (`Calle José María Pino Suárez`, `surface=paving_stones`, `oneway=yes`), `node 4434591493` (`Fuente de Santo Domingo`), `node 4582895990` (`Ocote Hostal #57`) |
| **Wikimedia Commons (CC BY-SA 3.0 / 4.0)** | `Iglesia_de_Santo_Domingo,_Queretaro.JPG`, `Templo_de_Santo_Domingo_Querétaro.JPG`, `Fachada_de_la_capilla_de_la_Tercera_Orden_de_Santo.Domingo,_Qro._.jpg`, `Templo_de_Santo_Domingo_2013-02-02_09-58-45.jpg`, `Fuente_de_Santo_Domingo_en_Querétaro{,_02,_04}.jpg` |
| **UrbanLab Catastro 2016** | `public/data/urbanlab_centro_poniente.json` (`cp[885..936]`, `cp[911]` ex-convento) |
| **Esri World Imagery z19** | Comprobación cenital (`refs/pino_suarez/survey_map.png`, `santo_domingo_grid.png`, no versionados) |
| **Datasets locales del repo** | `queretaro.json`, `queretaro_dem.json`, `queretaro_heights.json`, `queretaro_roof_colors.json`, `denue_queretaro.json`, `monumentos_centro.json` |

---

## 3. Levantamiento métrico y vial (`src/streetSurfaces.ts` + DEM)

- **Proyección local del repo:** origen `{ lat: 20.593, lon: -100.385 }`, `m_lat = 111320.0`, `m_lon = 111320.0 * cos(20.593°)`.
- **Pendiente DEM (`sampleY`):**
  - `Melchor Ocampo × Pino Suárez (-1142.4, 352.4)`: **`-16.001 m`**
  - `s = 25 m`: `-15.913 m` · `s = 50 m`: `-15.888 m` · `s = 75 m`: `-15.856 m` · `s = 100 m`: `-15.819 m`
  - `Vicente Guerrero × Pino Suárez (-1018.3, 310.2)`: **`-15.782 m`**
  - Desnivel total WSW→ENE: **`+0.219 m`** (`+0.167 %`). Cimentación de ambos héroes: `minY <= -1.8 m`.
- **Cotas de superficie (Etapa 11):** `ROAD_SURFACE_Y_OFFSET = +0.02 m`, `CURB_HEIGHT = 0.16 m`, `SIDEWALK_TOP_Y_OFFSET = +0.18 m`.
- **Anchos `cwHalfWidth` actuales (`streetSurfaces.ts`):**
  - `Calle José María Pino Suárez` (`r[49]`, `k='S'`, `w=9.0`): **`cwHW = 3.780 m`** (`7.56 m` entre paños UrbanLab!)
  - `Calle Vicente Guerrero` (`r[57]/r[58]`, `k='L'`, `w=6.0`): **`cwHW = 2.460 m`**
  - `Calle Melchor Ocampo` (`r[62]`, `k='R'`, `w=7.5`): **`cwHW = 3.075 m`**

> [!IMPORTANT]
> **Hallazgo vial para `@ps-integrate`:** OSM (`way 309147884`) marca `surface = paving_stones`, pero `r[49]` está clasificado como `k = 'S'` en `queretaro.json`, por lo que `streetSurfaces.ts` lo pinta hoy como **`urbanAsphalt`** y además su `cwHW = 3.78 m` toca exactamente las fachadas Catastro (`t = ±3.78 m`, dejando `0.00 m` de banqueta).
> Se recomienda evaluar (etapa de integración vial): pintar el tramo Centro de Pino Suárez con **`centroAdoquin`** y ajustar `cwHW` a **`2.65–2.75 m`** (`~1.05 m` de banqueta elevada de cantera por lado para los bolardos, escalón de la fuente, troncos de bugambilia, bote y arbolitos).

---

## 4. Geometría verificada y auditoría de solapes (`refs/pino_suarez/site_survey.json`)

### A. Templo de Santo Domingo (`santo_domingo.glb`)
- **Huella real (`templePolyWorld`):** unión de `b[3]` (`way 315519588`, `569.5 m²`) + `b[4]` (`way 315519591`, `860.2 m²`) **recortada** al paño real catastral norte (`cp[911]` `v17→v16`, `t = -4.06..-6.74 m`) y fuera de `cwHW` de Pino Suárez (`b[4]` original invadía `109.98 m²` de la calle!).
- **Área resultante:** **`1,293.97 m²`** (`10` vértices), origen centroide **`(-1056.904, 343.632)`**, `baseY = -15.952 m`, eje nave **`+0.255515 rad` (`14.64°`)**.
- **Atrio abierto (`atriumPolyWorld`):** **`542.48 m²`** (`8` vértices), al oriente del templo hasta banqueta de Vicente Guerrero y al norte del ala conventual (`17.09 m`, **4 arcos**, `cp[911]` `v15→v14`).
- **Contención exacta de hitos (100 % verificada):**
  - `mainCrossingDome` `(-1063.0, 354.5)`, `r=4.9 m` → `inTemple = true` (`6.46 m` al borde)
  - `rosarioWestDome` `(-1066.2, 339.5)`, `r=4.4 m` → `inTemple = true` (`7.47 m`)
  - `terceraOrdenEastDome` `(-1052.5, 337.2)`, `r=5.2 m` → `inTemple = true` (`8.89 m`, cúpula mayor)
  - `mainCentralTower` `(-1037.5, 342.5)`, `5.4×5.4 m`, 3 cuerpos + cupulino + cruz (`~29.8 m`) → `inTemple = true` (`4.66 m`)
  - `northBelfry` `(-1039.8, 329.8)`, `4.2×4.2 m`, 1 cuerpo + campana (`~19.2 m`) → `inTemple = true` (`3.76 m`)
  - `cruzAtrial` `(-1023.2, 329.6)` → `inAtrium = true` (`12.38 m` al templo)
- **Solapes auditados:**
  - `temple` vs `Pino Suárez cwHW`: **`0.000 m²`** · vs `Vicente Guerrero cwHW`: **`0.000 m²`**
  - `atrium` vs `Pino`/`VG`/`temple`/`cp[911]` recortado: **`0.000 m²`**
  - **`cp[911]` (Ex Convento) REQUIERE RECORTE** en `urbanlab_centro_poniente.json` contra `santo_domingo_footprint.json`: el Catastro original incluye `b[4]` (`690.5 m²` de solape), así que tras recortar conserva intacto todo el claustro + ala sur + ala de 4 arcos (**`1,364.2 m²`**).
  - **`cp[921]`** (acera sur, parte de `pinoSuarezBlock`) roza **`18.54 m²`** del extremo poniente de `templePolyWorld`: `@ps-street` debe recortarlo fuera de `templePolyWorld`.

### B. Calle Pino Suárez (`pino_suarez_block.glb`, `s = 0..131.08 m`)
- **Acera norte (`suppressUrbanlabIndices` — 9 predios):**
  | Índice | Dirección / rol | `s` (m) | Altura prop. | Color fachada / moldura | Rasgos |
  | --- | --- | --- | --- | --- | --- |
  | `cp[910]` | Pino Suárez 58 · **Fuente de Santo Domingo** | `5.2–37.6` | `7.6 m` (2N) | `#efe1c8` / `#c9a087` | Caja de agua esquinera (2 arcos, bóveda de arista, pretil cantera), balcones hierro, inicio enredadera |
  | `cp[905]` | Pino Suárez 52–54 · **Bugambilias** | `36.6–49.7` | `7.4 m` (2N) | `#cfa3a1` / `#ba9484` | Rosa viejo, puerta madera, óculo, gran cascada fucsia/morada + troncos retorcidos |
  | `cp[897]` | Pino Suárez 50 | `49.5–56.4` | `6.8 m` (2N) | `#d8a898` / `#a87966` | Cascada secundaria magenta |
  | `cp[895]` | Pino Suárez 48 | `56.1–63.0` | `6.4 m` (1N) | `#dfd0b4` / `#9c624d` | Crema/arena |
  | `cp[892]` | Pino Suárez 46 | `62.7–69.5` | `6.8 m` (2N) | `#c79a88` / `#8e5f50` | Terracota suave |
  | `cp[890]` | Pino Suárez 44 | `69.1–75.9` | `6.2 m` (1N) | `#e6d8be` / `#8f715d` | Crema colonial |
  | `cp[888]` | Pino Suárez 42 | `75.5–81.4` | `6.5 m` (2N) | `#d48b63` / `#a34e3d` | Ocre/naranja suave |
  | `cp[887]` | Pino Suárez 40 | `81.1–86.9` | `6.0 m` (1N) | `#c7a495` / `#8d6b5e` | Rosa grisáceo |
  | `cp[885]` | Pino Suárez 38 | `86.3–92.2` | `6.2 m` (1N) | `#e2d4bd` / `#a56952` | Crema antes de `cp[860]` (esquina VG conservada) |
- **Acera sur (`suppressUrbanlabIndices` — 4 predios):**
  | Índice | Dirección / rol | `s` (m) | Altura prop. | Color fachada / moldura | Rasgos |
  | --- | --- | --- | --- | --- | --- |
  | `cp[936]` | Pino Suárez 59 · **Esquina naranja** | `3.6–30.0` | `6.9 m` (2N) | `#e47c4b` / `#ad4236` | Protagonista: naranja terracota, marcos rojo óxido, balcón, placa, 3 bolardos, bote, arbolito podado. *Conserva hueco `b[4596]`* |
  | `cp[932]` | Pino Suárez 57 (junto a Ocote Hostal) | `29.6–38.3` | `6.4 m` (1N) | `#e2985c` / `#a64538` | Ocre-naranja + **ciprés columnar (`7.6 m`)** + farola muro |
  | `cp[929]` | Pino Suárez 55 | `38.3–49.4` | `6.2 m` (2N) | `#a6ab96` / `#a24339` | Verde salvia/olivo, 3 marcos rojo óxido |
  | `cp[921]` | Pino Suárez 51 | `46.6–63.0` | `5.8 m` (1N) | `#d8be98` / `#9e493c` | Muro bajo crema (despeja vista a las cúpulas); **recortar `18.54 m²` vs Santo Domingo** |

### C. Negocios DENUE, árboles, CFE, QroBus y otros héroes
- **DENUE conservados (NO suprimir sus anfitriones OSM):**
  - `denue[285]` **FONDA DE PON PITICON** (`-1123.18, 355.06`, host `b[4596]` dentro del hueco de `cp[936]`)
  - `denue[235]` **LA COMPAÑIA CAFE** (`-1101.23, 351.76`, host `b[4627]` detrás de `cp[929]`)
  - `denue[315]` **CAFE DEL FONDO** (`-1099.07, 326.24`, host `b[4626]` detrás de `cp[897]`)
  - *(No afectado: `denue[330]` **VIAJES OCAMPO**, al oriente de Vicente Guerrero.)*
- **Postes CFE / cables (`streetLife.ts`):** `getPoleZone` `centro` termina en `z = 260`; Pino Suárez corre en `z = 310..352` → **`0` postes ni cables**.
- **Paradas QroBus (`qrobus_stops.json`):** **`0`** paradas a menos de `100 m`.
- **Árboles OSM / dosel Esri en el tramo:** **`0`** (los árboles/ciprés/bugambilias se colocan explícitamente en `pino_suarez_block.glb`).
- **Héroes más cercanos:** San Agustín (`122.0 m` E), Palacio Municipal (`124.7 m` N), Catedral (`179.7 m` NO), Santa Clara (`195.7 m` NNE), Santa Rosa (`206.0 m` SSO).

---

## 5. Paleta verificada (hex)

- **Templo de Santo Domingo:** estuco durazno-crema `#ebd2b3` / `#e9d7b8`, rojo carmesí torres `#a6403e`, terracota cúpulas `#be574d`, cantera rosa portadas `#b5968a`, cantera gris labrada `#96857f`, cantera cruz `#8c726c`, guardapolvo vino `#6f3339`, ala conventual durazno `#dfc1ab`, marcos/arcos `#8c3b38`, madera oscura `#5a3d28`, herrería `#26282a`, vitral azul paloma `#3a5a8c`, laja atrio `#bfa18e`.
- **Calle Pino Suárez:** crema fuente `#efe1c8`, cantera rosa fuente `#c79a83`, arco ocre `#b87a4a`, interior terracota `#8f513c` + zoclo gris `#bcbab5`, esquina naranja `#e47c4b` + marco rojo óxido `#ad4236`, rosa viejo `#cfa3a1`, rosa pálido `#dfbec0`, verde salvia `#a6ab96`, bugambilia fucsia `#d4266f`, bugambilia morada `#942892`, follaje verde `#3f6028`, tronco leñoso `#6b5a4b`, herrería `#242628`.

---

## 6. Cámaras de postal sugeridas (`SPOTS`)

- **`pino-suarez`** (vista postal principal ENE): `pos = [-1149.37, -13.68, 355.19]`, `target = [-1076.89, -8.68, 333.82]`, `fov = 50°` — encuadra Fuente (izq.), esquina naranja (der.), bugambilias cascada (izq.) y las 3 cúpulas rojas + 2 torres de Santo Domingo al fondo.
- **`santo-domingo`** (vista atrio OSO desde Vicente Guerrero): `pos = [-1011.5, -13.676, 323.0]`, `target = [-1038.5, -6.444, 340.0]`, `fov = 54°` — encuadra cruz atrial, 4 arcos conventuales (izq.), doble portada (centro), torre 3 cuerpos y campanario norte.
