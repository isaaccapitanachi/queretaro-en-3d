# PALACIO_MUNICIPAL_FUENTES.md — Antiguo Palacio Municipal de Querétaro (hoy Delegación Centro Histórico)

Preparado **antes** de modelar el hero landmark (encargo HÉROE-13, tercero de la serie
gubernamental). Alineación medida con huella catastral del piloto Poniente cruzada con
Esri z18 (overlay con calles/edificios) y fotografía de fachada. Fotos locales en
`refs/palacio_municipal/photos/`.

> Nota de alcance: se modela el **antiguo Palacio Municipal** (Madero 81, frente sur del
> Jardín Guerrero, hoy sede de la Delegación Centro Histórico). La Presidencia Municipal
> actual opera en el Centro Cívico (Blvd. Bernardo Quintana), fuera del perímetro del centro.

## 1. Qué es

- Inmueble de principios del s. XIX en el lado sur de la antigua huerta del Convento de
  Santa Clara (hoy Jardín Guerrero). Fue **Casa de Diligencias** sobre el Camino Real de
  Tierra Adentro y luego el **Mesón del Águila Roja** (huéspedes: Guillermo Prieto, Ángela
  Peralta). En el s. XX: Monte de Piedad (1882), Escuela de Artes y Oficios San José (1895),
  Palacio Episcopal, Jefatura de la 17ª Zona Militar (1920) y alojamiento de los diputados
  del Congreso Constituyente (1916–17).
- Restaurado por el gobernador Rafael Camacho Guzmán y entregado al Municipio en 1983 como
  sede oficial del H. Ayuntamiento (último alcalde ahí: Rolando García Ortiz, quien mandó
  construir el Centro Cívico y reubicó la Presidencia). Hoy: Delegación Centro Histórico,
  Registro Civil y atención ciudadana (planta baja) y oficinas delegacionales (planta alta).
- **Fachada ecléctica de cantera rosa almohadillada** (sillares con paneles rehundidos),
  tres niveles: planta baja con grandes puertas de madera y ventanales con reja, nivel
  medio con ventanales y balconcitos, nivel superior con **cinco puertas-balcón** bajo un
  balcón corrido de hierro; al centro, portal en arco con patio interior, **escudo** labrado
  sobre el eje y **frontón triangular** en la cornisa rematado por un pináculo.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| HMdb, marcador «Jardín Guerrero / Municipal Palace» (2018) + foto 4 «The Municipal Palace, south of the marker» | Historia del inmueble (Casa de Diligencias → Mesón Águila Roja → Constituyentes); **fotografía de fachada** completa (cantera rosa almohadillada, 3 niveles, portal central en arco, escudo, frontón triangular, balcones); el palacio está **al sur del marcador**, en Calle Vicente Guerrero Sur junto a 16 de Septiembre |
| Wikipedia ES «Jardín Guerrero (Querétaro)» | El jardín está «junto a las oficinas de la delegación Centro Histórico (antiguo Palacio Municipal)»; remodelación 1983 que le dio prestancia al nuevo Palacio Municipal inaugurado ese año |
| Plaza de Armas (2024), «493 razones» / libro del cronista Eduardo Rabell | Historia del inmueble (Mesón de Berezaluce/Águila Roja, Montepío 1882, Escuela de Artes y Oficios 1895, Palacio Episcopal, Zona Militar 1920, restauración de Camacho Guzmán 1982–83, Registro Civil y Delegación hoy); análisis geométrico de fachada (rectángulos/triángulos) y escudos |
| México Desconocido, «Querétaro, una ciudad señorial» | Palacio Municipal de **fachada ecléctica** en el lado sur de la antigua huerta, flanqueado por laureles recortados |
| Guía Anfitrión México — Delegación Centro Histórico y Jardín Guerrero | Edificio de principios del s. XIX; hotel, escuela, palacio episcopal, comandancia y Palacio Municipal |
| Exa/Google Places | «Antiguo Palacio Municipal», C. Francisco I. Madero 81, Centro (pin 20.591407,-100.39498 → juego ≈ (-1040, 177)) |
| Esri z18 recorte local con overlay (`refs/palacio_municipal/photos/guerrero_overlay.png`) | La masa con patio al sur del jardín entre el andador Madero y la calle del sureste coincide con la huella catastral `cp[777]` del piloto Centro Poniente (1,194 m², 1 patio), cuyo interior hoy renderiza esa misma huella |
| `public/data/urbanlab_centro_poniente.json` | `cp[777]`: polígono de 8 vértices bounds **x[-1052.3,-1008.1] z[163.9,221.4]**, 1 hueco (patio NO, x[-1049.4,-1032.6] z[171.8,188.4] — ojo: el hueco catastral es el patio norponiente tras la fachada) |

## 3. Layout en juego (medido)

- Origen del GLB: centroide de vértices de `cp[777]` **(-1027.6, 185.8)**; sin rotación.
- **Frente principal al norponiente**, sobre el Andador Francisco I. Madero (borde sur del
  Jardín Guerrero): la fachada corre por la polilínea (-1052.3,174.7)→(-1024.1,164.0)→
  (-1021.6,171.4)→(-1030.8,173.2)→(-1028.3,185.9)→(-1017.5,183.9); el portal central con
  frontón se ubica en la arista (-1024.1,163.95)→(-1052.29,174.69), mirando al NO/jardín.
- **Patio interior** (hueco de `cp[777]`): [(-1046.7,188.4), (-1049.4,174.5),
  (-1035.3,171.8), (-1032.6,185.7)] — queda abierto con su piso y vegetación existente.
- Alturas: tres niveles ≈ 10.8 m a cornisa + pretil/balaustrada baja; frontón central.
- Paleta: **cantera rosa** `#c39a7d` almohadillada en todo el frente, madeira oscura en
  puertas (`#6e4a2f`), hierro negro en balcones/barandales, azotea plana clara.

## 4. Huella y limpieza (auditoría previa)

- La huella `cp[777]` **no cruza ninguna cinta de calle** renderizada (0.0 m² contra todas;
  el Andador Madero corre por su borde norte).
- Hoy renderiza como huella del piloto Poniente. Bajo ella quedan las cajas OSM `b[4749]`
  y `b[4750]` (ya suprimidas por el piloto) y `b[4714]` —que es el relleno del patio en OSM
  y **sí renderiza** por estar en `keepOsmIndices` del piloto—: el hero lo suprime por
  polígono lleno y el patio queda abierto.
- DENUE: **CAFE GRAMLICH** (anfitrión `b[4714]`, el relleno del patio) se retira;
  **OXXO** (anfitrión `b[4748]`, al norte fuera de la huella en todas las pruebas de
  contención) **se conserva** alineado a su edificio, que sigue renderizando.
- Supresión en el motor por polígono lleno de `cp[777]`; colisionador poligonal exacto.
- Incertidumbre: la asignación `cp[777]` = Palacio Municipal se apoya en posición (frente
  sur del jardín), pin de Madero 81, marcador HMdb «south of the marker» y la masa con patio
  del Esri; no hay way OSM nominal para este edificio (confirmado por búsqueda Nominatim).

## 5. Optimización

Mismo patrón de héroes: merge por material, texturas JPEG 256 px (cantera rosa existente,
placa con escudo generada por `build_palacio_textures.py`), sombras selectivas,
`matrixAutoUpdate=false`, meta < 1.2 MB.
