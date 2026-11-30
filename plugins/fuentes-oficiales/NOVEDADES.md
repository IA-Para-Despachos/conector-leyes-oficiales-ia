# Novedades del conector de fuentes oficiales

## 0.3.4 · noviembre de 2026
- **Renta del alquiler con el límite extraordinario del 2 %:** entre el 8-oct-2026 y el 31-dic-2027 la disposición final
  sexta del RDL 29/2026 limita la actualización anual de la renta de vivienda: sin nuevo pacto entre las partes, como
  mucho el 2 %, y ningún incremento si la renta supera el índice de precios de referencia (dato nuevo:
  `supera_indice_referencia`). La calculadora lo lee en el BOE y lo aplica; antes daba solo el tope del IRAV, que este
  año es mayor. Si calculaste alguna actualización desde el 8 de octubre, repítela.

## 0.3.3 · noviembre de 2026
- **Menos roces con los antivirus de empresa (SentinelOne, CrowdStrike…):** el conector ya no lanza un proceso en cada
  mensaje (el recordatorio va solo en tu `CLAUDE.md`), Claude ya no descarga el paquete por su cuenta (lo bajas tú con
  el navegador) y la instalación empieza preguntando por el antivirus, con el mensaje para tu informático. Si ya tenías
  el conector, al actualizar desaparece la carpeta `hooks`: es lo esperado.
- **`FAQ.md`:** qué hacer si el antivirus de empresa bloquea Claude.

## 0.3.2 · noviembre de 2026
- **Antivirus que analizan HTTPS (Avast, AVG, ESET, Kaspersky…):** si se ponen en medio de la conexión, algunas fuentes
  (subvenciones, ICAC) fallaban como si la web estuviera caída. Ahora el conector lo reconoce, no reintenta
  y `diagnostico` dice qué programa es y qué direcciones añadir como excepción. Más detalle en `FAQ.md`.
- **Calculadoras nuevas:** actualización de la renta del alquiler con el IRAV del INE, plazos de tanteo y retracto y
  mayorías de la junta de propietarios. Como las demás, leen en el BOE el artículo del que salen.
- **Reales decretos-ley:** si la redacción de un artículo la dio un RDL, se dice si el Congreso lo convalidó o lo derogó
  (en `articulo_vigente`, `relaciones_norma`, `verificar_escrito` y las calculadoras).

## 0.3.1 · noviembre de 2026
- **Arreglo para Mac:** el conector no arrancaba en macOS («el sistema no dejó poner el tope de memoria»). macOS no
  admite el límite de memoria que usábamos; ahora, en Mac, el servidor vigila la memoria de las herramientas y de la
  lectura de PDF y las corta si se pasan, con el mismo tope que en Windows y Linux.

## 0.3.0 · noviembre de 2026
- **Dos versiones, un solo código:** la versión abierta (BOE, UE, Catastro, VIES, subvenciones y BORME del día) y la de
  Líder IA (todo).
- **`diagnostico`:** comprueba Python, la carpeta del plugin, las herramientas y las skills, el índice del BORME y qué
  fuentes responden, con una consulta de control por fuente que distingue «la web no responde» de «la web ha cambiado».
  Dice el siguiente paso en lenguaje llano.
- **Instalación con un solo texto** (`INSTALAR.md`), para Windows y Mac, sin ejecutables, con el aviso de privacidad.
- **Skill `fuentes-ayuda`:** diez ejemplos copiables por áreas. Nueva `FAQ.md`.
- `estado` y `diagnostico` indican la versión y quién hace el conector.
- **Calculadoras que comprueban la ley antes de calcular** (`calculadoras` y `calcular`): plazos con festivos oficiales,
  intereses legales y de demora con el tipo de cada año, plazo de pago de una liquidación o un apremio. Cada una lee en el BOE el artículo del que sale: si la
  ley ha cambiado, calcula con lo nuevo y lo dice.
- **Skills nuevas:** revisión de contratos con semáforo y perfil de estilo del despacho.
- **Redacción a una fecha:** `articulo_vigente(fecha=...)` da la redacción que regía ese día y `comparar_redacciones`,
  qué frases cambiaron entre dos fechas y qué norma dio cada redacción.
- `verificar_escrito` comprueba que lo entrecomillado junto a la cita de un artículo está literal en él.
- `leer_boe(buscar_en=...)`: solo los párrafos que importan de un documento del BOE.

## 0.2.1
- Normas autonómicas: `buscar_ley` y `articulo_vigente` encuentran las consolidadas en el BOE por número y comunidad.
- Una norma pedida por su número que está derogada o sin texto consolidado sale igualmente, marcada y con la norma que la
  derogó.
- `leer_documento_oficial`: lee un PDF o una página del BOE o de un boletín oficial con el lector del conector.
- `verificar_escrito` entiende «del mismo texto legal», «de la misma ley» o «ibídem».
- `buscar_norma_ue`: si ningún título lleva todas las palabras, busca con las más significativas y lo dice.
- Regla nueva: no se instalan paquetes ni programas para consultar fuentes.
## 0.2.0
- Plugin de Claude Code que funciona en cualquier carpeta; los datos quedan aparte y se conservan al actualizar.
- `verificar_escrito`: «existe y está vigente» (o «existe», en doctrina): que la cita exista no quiere decir que diga lo
  que afirma el borrador.
