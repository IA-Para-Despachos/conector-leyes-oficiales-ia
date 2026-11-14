# Novedades del conector de fuentes oficiales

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
- **`calcular_plazo`:** fecha de vencimiento de un plazo administrativo (también tributario), procesal, laboral o civil,
  con la norma de cómputo citada y los festivos nacionales y autonómicos leídos de la resolución anual del BOE; los
  locales se pueden añadir.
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
