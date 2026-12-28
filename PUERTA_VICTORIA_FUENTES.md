# PUERTA_VICTORIA_FUENTES.md — Documentación de la Plaza Puerta La Victoria

Preparado **antes** de modelar el hero landmark (encargo HÉROE-10, mismo protocolo que
HÉROE-4…9). El conjunto es el **centro comercial Puerta La Victoria** (Av. Constituyentes
40, Villas del Sol), inaugurado el **17-sep-2017**: un «lifestyle center» de Grow
Arquitectos (Archetonic/GVA) para Abilia, parte del desarrollo mixto **Latitud Victoria**
(2 hoteles, 2 torres de oficinas, 4+2 torres residenciales y estacionamiento subterráneo
de 3 niveles/2,348 autos). Fotos locales en `refs/puerta_victoria/photos/`
(`ea_1..ea_5.jpg` de e-architect, `esri_big.png`).

## 1. Qué es

- La idea rectora es una **calle peatonal cubierta-descubierta («Track Comercial»)** que
  prolonga la Av. Constituyentes hacia el sur: dos barras comerciales de **3 niveles**
  flanquean el track curvo, con locales, departamental ancla, cines, gimnasio y un
  corredor gastronómico con terrazas. Accesos peatonales: **Norte** (principal, desde
  Constituyentes), **Oriente** (motor lobby/drop-off con valet y acceso al hotel y a
  restaurantes de nivel 2) y **Sur** (conecta con Latitud Victoria).
- **Dos lonarias iluminadas de origen alemán** (velarias tensadas) marcan las plazas
  extremas del track: la **norte**, un gran disco elíptico blanco con cubierta traslúcida
  acanalada sobre mástiles ramificados, junto al acceso principal; la **sur**, un disco
  cupular blanco mayor, sobre la piazza meridional. Entre ambas, a media altura del
  recorrido, una **velaria tipo silla de montar (hiperboloide)** cubre un tramo del track.
- Materiales: paneles claros de aluminio/compuesto en fachadas (grises y blancos),
  **ranuras diagonales iluminadas azules** en el ala oriente, barandales de vidrio en
  terrazas, techos de los cuerpos norte/oriente con **arreglos fotovoltaicos** (visibles
  en la vista aérea), jardineras con setos bajos y mobiliario en las piazzas. Los tótems
  de ancla (p. ej. el cubo blanco de H&M) son parte del paisaje; en el modelo se recrean
  como paneles limpios **sin marcas** (criterio de los héroes anteriores: nada de logos).

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| Grow Arquitectos (ficha del proyecto) | 170,000 m² construidos / 60,000 m² GLA, cliente Abilia, premio NORDI SCHRECK |
| Radio Arquitectura / Architizer / e-architect (Grow Arquitectos, 2015–2019) | Track Comercial abierto y cubierto en la mayoría del recorrido de Constituyentes al sur; 3 accesos (Norte, Oriente con drop-off/hotel, Sur a Latitud Victoria); 4 núcleos de circulaciones verticales; materiales nacionales y paisajismo de bajo requerimiento hídrico |
| GVA Arquitectos | Centro comercial de 3 niveles (162,512 m²) con andadores peatonales y **áreas para exposición de esculturas** y descanso; dos hoteles de 120 cuartos; dos torres de oficinas; residencial de 600 departamentos en torres de 13 niveles |
| Sitio oficial (puertalavictoria.mx) | Inauguración 17-sep-2017; «2 lonarias iluminadas de origen alemán»; 41,255 m² de terreno, 179,092 m² construidos; Av. Constituyentes 40, Villas del Sol |
| Fotografía de arquitectura (e-architect, Alberto Moreno) | `ea_1/ea_4`: acceso norte desde Constituyentes con la lonaria elíptica de mástiles ramificados sobre la terraza curva, barandales de vidrio, jardineras y bolardos; `ea_2`: detalle de la lonaria norte y del ala oriente curva; `ea_3/ea_5`: interior del track — fachada oriente de panel gris con **ranuras diagonales azules iluminadas**, velaria media tipo silla de montar, terrazas con barandal de vidrio y locales en dos niveles |
| Esri z18 recorte local (`refs/urbanlab/puerta_hires_esri_z18.png`) | Planta completa: track curvo N–S, disco claro de la lonaria norte (≈`(366,782)`), velaria media (≈`(385,891)`), cúpula de la lonaria sur (≈`(419,942)`), techos fotovoltaicos al norte/oriente, ancla departamental al suroeste con techo blanco |
| `queretaro.json` | El mall es el edificio **b[831]** (`t:'reta'`, 23 vértices, bounds **x[307.4,473.7] z[753.4,993.8]**, 28,047 m², centroide de vértices (410, 875.5)); en el piloto Centro Sur está **conservado** (`keepOsmIndices`), por lo que hoy se renderiza como volumen genérico único |

## 3. Layout en juego (medido)

- Eje del juego: **+x este, +z sur**. El track entra por el norte desde Constituyentes
  (lonaria norte en `(366,782)`), baja en curva al sureste (velaria media en `(385,891)`)
  y termina en la piazza sur (lonaria sur en `(419,942)`) con salida sur hacia Latitud
  Victoria (`(428,990)`).
- **Ala poniente** (polígono resultante de restar el corredor del track de 22 m de ancho
  al contorno de b[831]): 11,526 m², incluye el ancla departamental suroeste de techo blanco.
- **Ala oriente**: 11,379 m², con la fachada curva al este (drop-off) y los paneles
  fotovoltaicos en la azotea norte/oriente.
- **Track peatonal**: 4,988 m² de piso continuo entre ambas alas, con jardineras, bancas
  y áreas de escultura en las piazzas de las lonarias.
- Paleta: paneles blanco `#e8e6e1` / gris claro `#b9b7b2` con juntas finas, vidrio oscuro
  `#2c3438` en frentes de local, ranuras **azul eléctrico** `#2f6fd6` (emisión suave),
  lonarias blanco marfil `#f0ede6` con trasluz azulado bajo el disco norte, fotovoltaico
  azul-negro `#232c3d`, piso del track gris medio `#8a857e`, setos `#33502c`.

## 4. Huella y limpieza

- El hero ocupa **exactamente el polígono de b[831]** (supresión por `srcIdx 831` y por
  polígono). El piloto Centro Sur ya excluía el mall (**0 solapes** medidos contra sus
  huellas), por lo que no requiere recortes.
- Dentro del polígono solo hay **2 locales DENUE** anclados a las fachadas exteriores
  (CABANNA RESTAURANTE en la esquina noroeste y H&M PUNTO LA VICTORIA en el ala oriente
  norte): las fachadas exteriores del hero siguen los bordes del polígono de b[831], así
  que los letreros conservan su plano de apoyo. Se conservan ambos (sin logos reproducidos
  en el modelo; el letrero DENUE es dato del juego).
- Los elementos del track (lonarias, velaria media, jardineras, bancas, esculturas) caen
  dentro del corredor auditado; colisionadores poligonales exactos de ambas alas.
- Incertidumbres: anchos exactos del track por tramo (tomados del Esri, ±2 m), y la
  identidad de las esculturas de piazza (no localizadas en foto: se modelan dos piezas
  abstractas de bronce genéricas, documentadas como tales).

## 5. Optimización

Mismo patrón Santa Rosa/Zenea: merge por material (≤16 mallas), texturas JPEG 256 px
(panel claro, fotovoltaico, piso), `castShadow=false` en vidrios/ranuras/lonas finas
(incl. mástiles ramificados), `matrixAutoUpdate=false`, meta < 1.2 MB. La velaria media
es una malla fina de doble cara (una sola pieza).
