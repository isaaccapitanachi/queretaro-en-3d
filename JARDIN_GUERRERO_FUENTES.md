# JARDIN_GUERRERO_FUENTES.md — Documentación del Jardín Guerrero

Preparado **antes** de modelar el hero landmark (encargo HÉROE-6, mismo protocolo que
HÉROE-4 Santa Rosa y HÉROE-5 Jardín Zenea). Fotos locales en `refs/plazas/photos/`
(`guerrero_panoramio.jpg`, `guerrero2.jpg`, `guerrero_hires_big.png` Esri z18).

## 1. Qué es

- Terreno del antiguo **Convento de Santa Clara de Jesús** (Clarisas, 1633; ~3 manzanas
  entre Madero, Allende, Hidalgo y Guerrero). Desamortizado en la Reforma (1862–1867);
  solo sobrevivió el templo. En 1910 el obispo Manuel Rivera compró el solar para la
  **nueva Catedral**, proyecto abortado por los yacimientos de agua del subsuelo.
- **1921–1922**: el Arq. José Fernández Mendizábal traza el jardín público (~450 m²
  útiles, frente de 42 m a Madero), inaugurado el **16-sep-1922** por el gobernador
  José María Truchuelo y dedicado al insurgente **Vicente Guerrero**. Diseño original:
  dos fuentes circulares de cantera, islas jardinadas, 24 bancas de madera y asta bandera.
- Porfirio Díaz… no: las fuentes se sucedieron (la 2ª se trasladó a la glorieta de
  Corregidora/Panamericana en los 60–70). En **1983** (gobernador Rafael Camacho Guzmán)
  se transformó en luminosa plaza con **balaustrada de cantera rosa** y fuente monumental;
  en **1988–1991** se pusieron piso de cantera, barandales y la actual **fuente de cantera**
  (estilo colonial de Mendizábal), además del **monumento a Vicente Guerrero**: estatua de
  **bronce** del escultor Abraham González colocada el 27-sep-1989, en el centro mirando
  al Palacio Municipal (Delegación Centro Histórico, al sur).
- **2012–2015**: remodelación de accesibilidad (sin escalones); la fuente central se
  desmanteló y recolocó un escalón más abajo, conservándola tras la protesta vecinal
  («Acampada Guerrero», abr-2013) documentada por CIDUR/UAQ.

## 2. Fuentes (verificadas 2026-12-27)

| Fuente | Aporta |
| --- | --- |
| Wikipedia ES «Jardín Guerrero (Querétaro)» | Convento de Santa Clara, proyecto Catedral 1910 abortado, inauguración 1922, estatua central mirando al Palacio; 1983 balaustrada de cantera rosa + fuente monumental |
| PULSE (jun-2025) | Mendizábal 1921/1922, 450 m²; 1988–91 piso/barandales/fuente de cantera actual + monumento a Guerrero; 2012–15 accesibilidad |
| La Verdad (mar-2020) | Diseño original (2 fuentes, islas, 24 bancas, asta), inauguración 16-sep-1922, estatua de bronce de Abraham González 27-sep-1989 |
| Diario de Querétaro / OEM (oct-2019, E. Moreno P.) | Memoria del jardín: fuente central con palomas, jardineras con amapolas/geranios, pista de patinaje 60–70, fuente trasladada a Corregidora |
| CIDUR-UAQ «Lo legal y lo legítimo… jardín Guerrero» (Duering et al.) | Historia del solar clarisano, proyecto catedral y acuíferos, remodelación 2013–15 y conservación de la fuente |
| Asomarte «Las fuentes de Querétaro» (Septién y Septién) | Las 3 fuentes del jardín; la actual colonial de Mendizábal |
| Wikimedia Commons | `Jardin Guerrero - panoramio.jpg` (estatua de bronce sobre pedestal de cantera con placa y reja; fuente escalonada al fondo; muros de seto recortado; farolas de globos), `Jardín Guerrero, Santiago de Querétaro, México.jpg` (plaza pavimentada con motivo circular, fuente larga de cantera con 3 surtidores escalonados, muros de seto, Palacio al fondo) |
| Esri z18 recorte local (`refs/urbanlab/guerrero_hires_esri_z18.png`) | Layout: rectángulo de 68×107 m, **muros de seto recortado** en U/rectángulo bordeando el interior, fuente al centro-norte, explanada pavimentada al sur con el motivo circular del pavimento |
| `queretaro.json` | `landmarks.jardin_guerrero = (-1057.1, 96.9)`; parque pk[5] «Jardín Guerrero» 12 vértices, bounds **x[-1081,-1013] z[59,166]** (4,354 m²) |

## 3. Layout en juego y paleta

- **Eje N–S** (el parque es más largo en z). Fuente de cantera escalonada al centro-norte
  (≈ `(-1050, 100)`, junto al landmark), de cuenca alargada (~26 m) con surtidor central
  alto y dos menores en los extremos.
- **Estatua de Vicente Guerrero** al sur de la fuente (≈ `(-1052, 142)`): bronce oscuro,
  de pie en uniforme militar (chaqueta con charreteras, mano en la cintura), sobre pedestal
  de cantera con placa conmemorativa, cercado por reja baja de herrería negra.
- **Muros de seto**: ficus/laureles recortados en bloques macizos de ~4 m de alto que
  bordean el jardín por tres lados (característica dominante en las fotos y en el Esri).
- Piso de cantera con motivo circular de lajas oscuras (2013) — ya lo cubre la malla del
  parque; no se modela el dibujo (textura del suelo existente).
- Paleta: cantera rosa `#c39a7d` (fuente, pedestal, balaustrada), bronce `#4a3a28`,
  seto `#2f4d2a`, agua `#3f7d74`, herrería `#23282a`, pavimento arena (existente).

## 4. Huella y limpieza

El parque pk[5] no contiene edificios OSM ni huellas UrbanLab (auditado 2026-12-27:
0 intersecciones >5 m²) ni locales DENUE en su interior. El hero (setos en el borde
interior del parque, fuente, estatua) queda contenido en pk[5] ⇒ cero solape por
construcción; se verifica con `audit_renders.py`. Incertidumbre: la posición exacta de
la fuente (±3 m) se tomó del recorte Esri; la estatua a ~40 m al sur de la fuente
según la foto panoramio (estatua en primer plano, fuente detrás).
