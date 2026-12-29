# BQ_UNIVERSIDAD_FUENTES.md — Paso Elevado Blvd. Bernardo Quintana × Av. Universidad y Colonia Calesa

> Documentación técnica, histórica y topográfica del héroe **HD-first PBR → PS1 derivado** (`bq_viaduct.glb` + `bq_calesa.json` / `bqCalesaZone.ts`).  
> **Política de datos abiertos (`AGENTS.md` / `ESTETICA.md`):** toda la geometría, coordenadas, alturas, arbolado y vialidades proceden exclusivamente de fuentes abiertas o autorizadas en el repositorio (Overpass API **ODbL**, `queretaro.json`, `universidad_slice.json`, DEM AWS Terrain/Copernicus, Catastro/UrbanLab, INEGI DENUE, AMEQ GTFS v25, DLR WSF3D, prensa/INAH y Wikimedia Commons). **Cero coordenadas, textos propietarios o texturas de Google Maps / Places / Open Buildings.**

---

## 1. Contexto histórico y arquitectónico

### Paso Elevado Boulevard Bernardo Quintana «Conexión Río»
- **Nombre oficial de la obra:** Paso Elevado Blvd. Bernardo Quintana *«Conexión Río»* (cruce con Av. Universidad, Calle de la Peñita Oriente y el Río Querétaro, colindando con las colonias **Calesa** y **Pathé**).
- **Ejecución e inauguración (fuentes hemerográficas públicas 2016):** obra ejecutada por la Secretaría de Desarrollo Urbano y Obras Públicas (SDUOP) del Estado de Querétaro; inició el **15 de febrero de 2016** y abrió totalmente a la circulación en ambos sentidos el **7 de octubre de 2016** (~9.5 meses de construcción, inversión reportada de **243 millones de pesos**).
- **Capacidad y función urbana:** diseñada para absorber un flujo superior a `100,000` vehículos diarios en la intersección, elevando los **carriles centrales de Blvd. Bernardo Quintana** (`3` carriles por sentido = `6` centrales + `6` laterales = **`12` carriles totales** en el nodo), con retornos bajo puente y cruces semaforizados sincronizados.
- **Sistema estructural y condicionante patrimonial:**
  - **Superestructura de concreto prefabricado:** trabes cajón de hasta **`40 m`** de longitud unitaria en el claro principal, cabezales, cartelas y **48 columnas principales** sobre cimentación profunda (~`15 m`).
  - **Identidad escultórica (referencia visual directa):** parapetos laterales **bullnose redondeados** de concreto claro gris-marfil (`#d6d4cd`) con juntas verticales de dovela y ranura horizontal de sombra; losa cajón inferior (*soffit*) con nervaduras longitudinales (`#9e9f99`); **estribos/portales trapezoidales inclinados masivos** (`#c8c6be`) flanqueando los claros vehiculares; y **columnatas de pilares inclinados acanalados** (`#aca9a0`) sobre jardineras de piedra con arbustos y floración.
  - **Altura contenida por cercanía a Los Arcos:** para no competir visualmente con el Acueducto de Querétaro, el puente mantiene un perfil esbelto (`clearHeightM = 6.00 m` sobre el arroyo de Av. Universidad, superando el gálibo urbano SCT mínimo de `5.50 m`; peralte de trabes `1.80 m` y parapeto `1.15 m` → corona del parapeto `≈ +8.95 m` sobre el cruce).

### Río Querétaro en Colonia Calesa y contexto histórico Pathé / Hércules
- Al cruzar bajo el viaducto por una **alcantarilla abovedada subterránea (`layer=-1`, `~64 m` totales)** que conecta `bqCulvert` en Av. Universidad (`910.88, -828.58`) con la salida oriente en **Colonia Calesa** (`971.24, -849.93`), el **Río Querétaro** (históricamente *Río Blanco*) vuelve a cielo abierto.
- El tramo oriente de Calesa presenta muros curvos de **mampostería de piedra cálida** (`#a6987e`), **albardón crema/ocre** (`#ddd2b4`), **barandal de herrería negra** (`#1d2022`), una **plaza/vado adoquinado** (`surface=sett`, way OSM `369367444`), guarnición curva amarilla (`#d89f18`) con bolardos y sauces llorones (*Salix babylonica*) / ficus.
- **Patrimonio cercano (siglos XIX–XX):** en este corredor ribereño se registran los históricos **Puente de Calesa** (catalogado por INAH, ligado a la antigua Villa Cayetano Rubio y al desarrollo textil de *El Hércules* del s. XIX) y **Puente de Pathé** (vinculado al eje nororiente y al Ferrocarril Central Mexicano a fines del s. XIX).

---

## 2. Sistema de coordenadas y alineación con el juego

Verificado contra `public/data/queretaro.json` (error medio **`0.085 m`**, máximo `0.12 m` en los ways `506475571` y `506475577`):

- **Origen local:** `{ lat: 20.593, lon: -100.385 }` (`+X` este, `-Z` norte, `+Y` arriba).
- **Factores de proyección:** `M_LAT = 110,700.0 m/°` · `M_LON = 111,320.0 × cos(20.593°) = 104,206.93 m/°`.
- **Origen del viaducto (centro del cruce Av. Universidad / Calle de la Peñita Ote.):** `(960.02, -804.83)` (`s = 154.5 m`).
- **Nivel de terreno base (DEM real `queretaro_dem.json`):**
  - Extremo norte de rampa (`s = 0 m`, `909.2, -950.7`): `demY = -3.18 m`
  - Alcantarilla Río Querétaro (`s = 114.6 m`, `946.5, -842.3`): `demY = -3.78 m`
  - Cruce Av. Universidad (`s = 154.5 m`, `960.0, -804.8`): **`baseY = -3.72 m`**
  - Extremo sur de rampa (`s = 303.5 m`, `1048.3, -685.6`): `demY = -2.90 m`
  - Cauce en Colonia Calesa (`x = 971..1161 m`): `demY = -3.95 m → -3.50 m` (pendiente real suave subiendo hacia el oriente).

---

## 3. Datos geométricos clave (extraídos de `refs/bq_univ/site_survey.json`)

### A. Viaducto elevado (`bq_viaduct.glb`)
| Parámetro | Valor verificado | Fuente |
| --- | --- | --- |
| Ways OSM elevados (`k='T'`, `bridge=yes`, `layer=1`) | `q.roads[805]` (`506475571`, SB, `307.4 m`) y `q.roads[1100]` (`506475577`, NB, `299.8 m`) | Overpass ODbL / `queretaro.json` |
| Carriles y ancho OSM por cuerpo | `3` carriles / `width=12 m` c/u (`w=13.0` en `queretaro.json`) | Overpass ODbL |
| Longitud total de eje (norte → sur) | **`303.52 m`** (rampas continuas hasta rasante exacta sin escalón) | `site_survey.json` |
| Ancho exterior total (con parapetos bullnose) | `25.54 m` (sur) – `29.66 m` (media) – `31.85 m` (norte); área `9,011 m²` | `T[805]` + `T[1100]` + `±0.65 m` |
| Gálibo libre / peralte / parapeto | **`6.00 m`** libre / **`1.80 m`** losa cajón / **`1.15 m`** parapeto (`CREST_Y_REL = +7.80 m`) | Foto 2 + SCT urbano |
| Estribos / portales inclinados (`6`) | `s = 48.0`, `88.0`, **`143.0`**, **`166.5`**, `208.0`, `238.0 m` | Libres de cruces y retorno |
| Columnas inclinadas acanaladas (`22` pares) | Bahías: `52..84 m` (`9`), `105..108.5 m` (`2`), `121..137 m` (`5`), `213..233 m` (`6`) | Libres de `op[506475552]`, alcantarilla, `q[804]` y `q[803]` |
| Retorno sur bajo puente (`q[803]`) | Cruza bajo el claro en `s = 174.6 m` (`offE = +2.0 m`) y abraza la jardinera `east_nose_calesa` | `queretaro.json` |

### B. Vialidad a nivel y señalética (`atGradeIntersection`)
- **Laterales `k='S'` conservadas 100 % transitables:**
  - Poniente (SB): `q[802]`, `q[762]`, `q[782]`, `q[783]`, `q[1085]` (`min_dist_to_deck = 5.40–6.64 m`).
  - Oriente (NB): `q[1092]`, `q[1094]` (`min_dist_to_deck = 4.74 m`).
  - Eje Av. Universidad / Calle de la Peñita Ote. (EB): `q[814]`, `q[759]`, `q[804]` (cruza bajo el viaducto en `s = 154.5 m`), `q[1011]`, `q[1153]`, `q[1152]`.
- **Vías presentes en Overpass ODbL pero ausentes en `queretaro.json` (recuperadas en `site_survey.json`):**
  - `Avenida del Río Poniente` (ways `956505199`, `1226046055`, `50002825`, `307822340`, lado norte del río en Calesa).
  - Enlace WB bajo el viaducto (way `506475552`, `(960.7, -863.1) → (916.0, -853.4)`, cruza en `s = 97.1 m`).
  - Plaza/vado adoquinado `surface=sett` (way `369367444`, más andadores `369367446–369367448`).
- **Semáforos OSM verificados (`4` nodos):** `315389898` (`938.6, -801.4`), `408434202` (`916.4, -853.5`), `635110209` (`961.0, -863.2`), `635110231` (`982.4, -808.2`).
- **Letreros carreteros verdes elevados (referencia visual estándar SCT México, Fotos 2 y 4):**
  1. `sign_univ_eb_left` (`938.6, -802.2`, `facingDeg=278°`): `↑ AV 5 DE FEBRERO` / `CIUDAD DE MÉXICO → 57` / banda amarilla `BLVD BERNARDO QUINTANA`.
  2. `sign_bq_sb_lateral` (`943.5, -794.5`, `facingDeg=340°`): `CIUDAD DE MÉXICO ↑ 57` / `← AV 5 DE FEBRERO` / banda amarilla `AV UNIVERSIDAD`.
  3. `sign_calesa_river_exit` (`988.5, -815.5`, `facingDeg=252°`): `← AV 5 DE FEBRERO` / banda amarilla `BLVD BERNARDO QUINTANA`.

### C. Continuación del Río Querétaro en Colonia Calesa (`bq_calesa.json` / `bqCalesaZone.ts`)
- **Ways OSM (ODbL):** alcantarilla `307370645` + `239627442` (`layer=-1`, `~64 m`); canal abierto **`34574840`** (`971.2, -849.9 → 1047.4, -830.5`) + tramo inicial de **`307370644`** hasta `x = 1160.8 m` (**`195 m`** totales desde la boca este; despeje `5.60 m` a `q[1094]` y `5.42 m` a *Av. del Río Poniente*).
- **Puente vehicular:** `Circuito Calesa` (way `245743638`, `q[998]`/`q[1033]`, `x ≈ 1063 m`).
- **Sección hidráulica:** coherente con `universidad_slice.json` (`trenchTopHalfW = 4.85 m`, `waterWidthM = 5.10 m`, `trenchFloorOffsetY = -3.15 m`, `waterSurfaceOffsetY = -2.30 m`, muro de mampostería `0.55 m` + albardón + herrería negra).
- **Vegetación:** `25` árboles auditados fuera de calzadas, viaducto y cauce (dosel Esri World Imagery + sauces/laureles/jacarandas de ribera).

---

## 4. Auditoría de solapes y conflictos (`AGENTS.md` #7)

| Elemento | Resultado | Acción |
| --- | --- | --- |
| Edificios (`queretaro.json` + 9 `urbanlab_*.json`) vs **tablero viaducto (+0.5 m)** | **`0` solapes** | Ninguna supresión requerida |
| Edificios vs **Río Querétaro en Calesa (`0..195 m`, ±6.0 m)** | **`0` solapes** | Ninguna supresión requerida |
| Edificios vs **Plaza adoquinada de Calesa** | **`0` solapes** | Ninguna supresión requerida |
| `urbanlab_fill.json[2282]` (`1180.1, -843.1`, `280.6 m²`) | `51.9 m²` vs río extendido `195..260 m` | Conservar edificio; terminar río limpio en `x = 1160.8 m` (`195 m`) |
| Parada QroBus `Blvd. Bernardo Quintana/Av. Universidad` (`901.78, -922.79`) | `0.16 m` del borde de la rampa norte | Reubicar en banqueta poniente (`≈ 894, -918`) si procede en integración |
| Parada QroBus `Blvd. Bernardo Quintana/Calle de la Peñita Ote.` (`1004.12, -781.27`) | `11.89 m` libre | Conservar |
| `DENUE` dentro de `25 m` del viaducto o `15 m` del río Calesa | **`0` registros** | Sin cambios |

---

## 5. Paleta material PBR (HD-first → PS1 derivado)

| Elemento | Hex base | Notas PBR |
| --- | --- | --- |
| Parapeto bullnose concreto claro | `#d6d4cd` | Rugosidad alta (`0.78–0.88`), patina sutil de lluvia y juntas |
| Concreto estribos / portales | `#c8c6be` | Panelado arquitectónico y ranura de dilatación |
| Columnas inclinadas acanaladas | `#aca9a0` | Relieve vertical sutil, sombreado bajo tablero |
| Losa cajón inferior (*soffit*) | `#9e9f99` | Nervaduras longitudinales, nunca plano negro |
| Carpeta asfáltica tablero | `#3f4144` | `asphalt_*` con franjas `#e6e4dc` |
| Chevrones curvos | `#e8b91e` / `#202224` | Señalización preventiva reflectiva |
| Letreros elevados SCT / banda | `#0f6b3d` / `#d9b61a` | Tipografía blanca legible sin espejar UV |
| Guarnición amarilla curva | `#d89f18` | Pintura vial desgastada |
| Jardinera de piedra oscura | `#5b5851` | Mampostería basáltica bajo puente |
| Muro curvo Río Calesa | `#a6987e` | `pbrLib.stone` reutilizada + albardón `#ddd2b4` |
| Barandal herrería negra | `#1d2022` | Metal rugoso tubular (`0.45–0.55`) |

---

## 6. Referencias y fuentes abiertas consultadas

1. **OpenStreetMap / Overpass API (ODbL):** consulta fresca `bbox=20.596,-100.382,20.606,-100.369` (`2,804` elementos, `485` vialidades, `16` puentes, `7` tramos de río, `17` semáforos) → `refs/bq_univ/overpass_bq_calesa.json` (no versionado).
2. **Hemerografía local (2016) — Paso Elevado Blvd. Bernardo Quintana «Conexión Río»:**
   - *El Universal Querétaro* — apertura total y ampliación de losa sobre el Río Querétaro (octubre 2016).
   - *Códice Informativo* / *El Sol de Querétaro (OEM)* — apertura del cuerpo oriente a 3 carriles el 7 de octubre de 2016.
   - *Capital Querétaro* / *La Silla Rota* — inversión (`243 MDP`), `12` carriles totales y plazo (~`9.5` meses).
   - *Quadratín Querétaro* / *IEEQ* / *SEPSA Prefabricados* — `48` columnas principales, trabes cajón de hasta `40 m`, cartelas y cimentaciones de `15 m`.
   - *6 en Punto* — condicionante de escala y altura por cercanía al Acueducto (*Los Arcos*).
3. **Patrimonio histórico del Río Querétaro (Calesa y Pathé):**
   - Catálogo de Monumentos Históricos **INAH** / *Villa Cayetano Rubio* — Puente de Calesa (s. XIX).
   - Hemeroteca Nacional Digital (**UNAM**) y archivo del Poder Judicial de Querétaro — menciones del Puente de Pathé y Ferrocarril Central Mexicano (fines s. XIX – inicios s. XX).
4. **Wikimedia Commons (referencias de contexto):** `File:Acueducto de Querétaro.tec.jpg`, `File:Aztecaqtroinstalaciones.jpg` y categoría `Santiago de Querétaro`.
5. **Datasets locales del repositorio:** `public/data/queretaro.json`, `public/data/universidad_slice.json`, `public/data/queretaro_dem.json`, `public/data/queretaro_heights.json` (DLR WSF3D), `public/data/urbanlab_*.json`, `public/data/denue_queretaro.json`, `public/data/qrobus_stops.json` y `public/data/queretaro_canopy_trees.json`.
6. **Artefactos de levantamiento locales (no versionados en git):** `refs/bq_univ/site_survey.json`, `refs/bq_univ/survey_map.png`, `refs/bq_univ/overpass_bq_calesa.json`.
