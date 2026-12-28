# TEATRO_REPUBLICA_FUENTES.md — Teatro de la República (Querétaro)

Preparado **antes** de modelar el hero landmark (encargo HÉROE-11, primer hero
gubernamental de la serie tras Palacio de Gobierno). Alineación medida con tres
fuentes cruzadas: polígono OSM real, recorte Esri z18 con overlay de calles/edificios
y fotografía de fachada. Fotos locales en `refs/teatro_republica/photos/`
(`fachada1.jpg`, `fachada2.jpg`, `esri_overlay.png`).

## 1. Qué es

- Recinto cultural del Estado (hoy sede de la Orquesta Filarmónica de Querétaro) y
  **recinto sagrado de la Constitución**: ahí sesionó el Congreso Constituyente
  (1-dic-1916 – 31-ene-1917), se juró la Carta Magna y se estrenó el Himno Nacional
  (16-sep-1854). También fue escenario del consejo de guerra contra Maximiliano (1867).
  El Poder Legislativo lo habilita como recinto oficial para sesiones solemnes
  (p. ej. instalación de la LXI Legislatura, 2024).
- Terreno de la antigua Alhóndiga (Caballero y Ocio), esquina de Juárez y Ángela
  Peralta. Construido 1845–1852 por iniciativa del gobernador Sabás Antonio Domínguez,
  proyecto de **Camilo San Germán** y conclusión del ingeniero inglés **Thomas Surplice**;
  inaugurado el **2-may-1852** como Gran Teatro Iturbide. En 1921–22 el gobernador José
  María Truchuelo mandó ampliar el escenario, construir camerinos, reconstruir localidades
  altas y cambiar las puertas de madera por **verjas de hierro** forjadas localmente;
  renombrado **Teatro de la República** el 5-feb-1922. El interior es de planta oval
  (luneta + herraduras de palcos de 3 niveles, ~500 butacas), con museo del Constituyente.
- **Fachada neoclásica sobria, en esquina ochavada («pan coupé»):** la cara en chaflán
  de dos niveles lleva el pórtico de **tres puertas/arcos de hierro** al vestíbulo de
  doble altura, flanqueada por dos bandas verticales de cantera con nichos y jarrones
  (sabiduría, justicia, igualdad, fraternidad). Arriba, tres balcones corridos con
  barandal de hierro y columnas/pilastras entre ellos; sobre los arcos, la franja con
  el rótulo **TEATRO DE LA REPUBLICA**. Las fachadas laterales repiten arcos de planta
  baja y ventanales altos con marcos oscuros; el remate es balaustrada corrida.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| Senado de la República, sitio oficial del Teatro (teatrodelarepublica.senado.gob.mx) | Historia completa (Alhóndiga/Caballero y Ocio, San Germán/Surplice, 1845–1852, reformas 1921–22 con verjas de hierro); descripción de fachada ochavada con 3 arcos, nichos con jarrones y pórtico de dos niveles; interior oval de 500 butacas |
| INAH, Repositorio Institucional (Fototeca Nacional) | Ficha de fachada: inicio 1845, inauguración 2-may-1852 (gobernador Ramón Canal), «sobrias líneas en el exterior» |
| Wikipedia ES «Teatro de la República (Querétaro)» | Cronología (estreno del Himno Nacional 1854, juicio a Maximiliano 1867, Constituyente 1916–17, mejoras de Truchuelo 1921, nombre actual 1922, sede de la OFEQ); foto de fachada 2024 |
| Decreto legislativo 2024 (La Sombra de Arteaga) | El Teatro como recinto oficial del Poder Legislativo; esquina Juárez × Ángela Peralta |
| Wikimedia Commons | `Teatro de la República, Querétaro - 1.jpg` (fachada ochavada desde la esquina: 3 arcos negros de hierro, rótulo, nichos con jarrones, balcones altos con columnas, cantera gris en basamento/pilastras/zócalo, balaustrada), `- 2.jpg` (aérea: masa de techo clara tras la fachada y cúpula-linterna posterior), `- 3.jpg`, `MX001.jpg`, panoramio |
| OSM way `304920474` «Teatro de la Republica» (amenity=theatre, Ángela Peralta) vía Nominatim/ODbL | Polígono del edificio = `b[39]` del juego: 5 vértices, bounds **x[-827.4,-787.9] z[-163.5,-125.2]**, **966 m²**, centroide de vértices **(-811.1,-144.9)**, eje PCA θ=-0.3929 rad; la arista corta NO es un lado: es el **chaflán (ochavo)** entre (-827.4,-144.3) y (-822.1,-155.2), mirando a la esquina Juárez×Peralta en (-835.6,-154.9) |
| Esri z18 recorte local con overlay (`refs/teatro_republica/photos/esri_overlay.png`) | La masa blanca del teatro cae **exacta** dentro del polígono b[39]: Juárez corre al poniente, Peralta/Hidalgo al norte, el ochavo mira a la esquina; la sala/caja escénica llena el resto del lote hacia el oriente |
| `queretaro.json` | `b[39]` nombrado, `h=6.2` (genérico, irreal para un teatro de 2 niveles + caja escénica), `landmarks.teatro_republica = (-808.5,-149.8)`; héroe conservado en el piloto Zenea (`keepOsmIndices` incluye 39) |

## 3. Layout en juego (medido, alineación)

- Origen del GLB: centroide de vértices **(-811.1, -144.9)**, sin rotación;
  Blender `(X=Δx, Y=-Δz, Z=altura)`.
- **Ochavo** (arista (-827.4,-144.3)→(-822.1,-155.2), ~12.1 m, normal hacia el NO):
  3 puertas-arco de hierro negro (verjas 1921) en planta baja, franja de cantera con el
  rótulo **TEATRO DE LA REPUBLICA**, y arriba 3 puertas-balcón con barandal de hierro y
  pilastras/columnas entre ellas; nichos con jarrones en ambos extremos del chaflán.
- **Fachada norte** (a Peralta): planta baja con arcos/puertas de madera y ventanales;
  planta alta con ventanales rectangulares de marco oscuro y jambas de cantera.
- **Fachada poniente** (a Juárez): idéntico ritmo de arcos bajos y ventanales altos.
- **Caja escénica** tras la fachada (mitad oriente): volumen más alto (~13 m) con techo
  claro y pequeña cúpula-linterna posterior visible en la aérea.
- Zócalo y bandas de **cantera gris** (basamento, pilastras de esquina, marco del ochavo,
  cornisas), muros de **estuco blanco**, balaustrada corrida en el remate.
- Paleta: blanco `#f2efe9`, cantera gris `#8d857c` (juntas `#6f6a66`), hierro negro
  `#17181a`, madera `#5a3d26`, techo claro `#cfc9bd`, rótulo en letras oscuras sobre cantera.

## 4. Huella y limpieza (auditoría previa, 2026-12-27)

- El polígono b[39] **no cruza ninguna cinta de calle** renderizada (único roce: **0.55 m²**
  con la cinta de Juárez en el borde poniente, la fachada va sobre la línea de calle como
  en la realidad) y **no tiene solapes** con edificios OSM vecinos ni con los pilotos
  Zenea/Centro Poniente (el piloto Zenea ya lo conservaba vía `keepOsmIndices`).
- Dentro del polígono quedan anclados 3 locales DENUE sobre sus fachadas
  (CERVECERIA 25 Y 50 en el ochavo, PAPA FRANK en el norte, CAFETERIA LA VIENESA en el
  poniente). La fachada real del teatro no lleva letreros comerciales, así que **se retiran**
  (506→503), mismo criterio que óptica/café en Teresitas: su anfitrión desaparece.
- Supresión en el motor por `srcIdx === 39` + polígono exacto `b[39]`; colisionador
  poligonal exacto del contorno. Los elementos salientes quedan dentro del polígono o en
  su borde (balcones sobre la calle son los del ochavo real, mínimos y a 5 m de altura).
- Incertidumbres: altura exacta de la caja escénica (±1 m, estimada de la aérea) y el
  detalle de la cúpula posterior (visible pero pequeña en foto).

## 5. Optimización

Mismo patrón Santa Rosa/Zenea: muros desde el anillo exacto del polígono, merge por
material (≤14 mallas), texturas JPEG 256 px (estuco blanco, cantera gris ya existente
en el set de Teresitas, rótulo con letras), `castShadow=false` en hierro fino/vidrios
y balaustrada, `matrixAutoUpdate=false`, meta < 1.2 MB.
