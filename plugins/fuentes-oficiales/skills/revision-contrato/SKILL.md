---
name: revision-contrato
description: Revisa un contrato (arrendamiento, compraventa, prestación de servicios, laboral, préstamo, pacto de socios, encargo profesional...) cláusula a cláusula con un semáforo (verde, ámbar, rojo), cada riesgo apoyado en el artículo vigente leído en la fuente oficial con el conector fuentes-oficiales, y propone redacciones alternativas. Úsala cuando pidan "revisa este contrato", "¿qué riesgos tiene?", "semáforo", "¿está bien este contrato de alquiler?", "mira las cláusulas", aunque no digan semáforo.
---

<!-- Fuentes oficiales (versión abierta) 0.3.2. Hecho por Jurium. Licencia MIT (LICENSE). -->

# Revisión de contrato con semáforo (cada riesgo, con su artículo leído)

Para qué: que el despacho vea de un vistazo qué cláusulas están bien, cuáles conviene negociar y cuáles son nulas o
peligrosas, con el porqué en la norma vigente. Nada se afirma de memoria: **cada referencia legal se lee con el
conector antes de usarla.**

## 0. Antes de empezar
- `estado` del conector: si no responde, se dice y no se revisa de memoria.
- **Datos del cliente:** el contrato se lee para entenderlo, pero a las fuentes solo va la materia jurídica (nunca
  nombres, DNI, direcciones ni importes que identifiquen a nadie). En la entrega, las partes como "ARRENDADOR",
  "ARRENDATARIO", "EMPRESA", "TRABAJADOR".
- Pregunta, si no está claro: **a quién representa el despacho** (cambia qué es un riesgo), el tipo de contrato, la
  comunidad autónoma (derecho foral, normativa de vivienda) y si hay convenio colectivo (contratos laborales).
- Si existe `estilo-despacho.md` en la carpeta del despacho (skill `perfil-estilo`), sigue su tono en las redacciones.

## 1. Encuadre legal (leer, no recordar)
Identifica la ley que rige el contrato y lee sus artículos clave con `articulo_vigente` (sigla o número):
| Contrato | Normas de partida (leerlas) |
|---|---|
| Arrendamiento de vivienda o de uso distinto | LAU (y la normativa de vivienda o zonas tensionadas que aplique: `buscar_ley`) |
| Compraventa, obra, servicios, préstamo civil | Código Civil (arts. del contrato concreto) y, si una parte es consumidor, TRLGDCU |
| Mercantil, pacto de socios, préstamo entre empresas | Código de Comercio, LSC, Ley 3/2004 de morosidad |
| Laboral | ET y el convenio aplicable (`buscar_convenio` -> `leer_convenio` con `articulo=` o `buscar_en=`; si tu versión del conector no tiene convenios, dilo y da el enlace de REGCON) |
| Encargo profesional del despacho | CC (arrendamiento de servicios) y normas deontológicas que aplique |
Si una cláusula toca protección de datos: `articulo_ue` (RGPD) y `buscar_ley` (LOPDGDD). Si toca plazos o intereses:
calcúlalos con `calculadoras` -> `calcular` (nunca de cabeza).

## 2. Semáforo cláusula a cláusula
Para cada cláusula (o bloque de cláusulas):
- **Verde:** conforme a la norma leída y equilibrada para el cliente.
- **Ámbar:** válida pero desfavorable, ambigua o incompleta (falta un plazo, una garantía, una forma de notificación...):
  se recomienda negociar o precisar.
- **Rojo:** contraria a una norma imperativa (nula o tenida por no puesta), abusiva frente a un consumidor, o un riesgo
  grave (penalización desproporcionada, renuncia a derechos irrenunciables, falta de algo obligatorio).
Cada ámbar y rojo, con: **qué dice la cláusula** (en una línea), **por qué** (el artículo leído, con su cita literal si
importa) y **propuesta de redacción** alternativa. Lo que sea interpretación, márcalo como tal.

Busca también **lo que falta** (cláusulas obligatorias u omitidas: duración, actualización de renta, fianza, preaviso,
protección de datos, jurisdicción...).

## 3. Control antes de entregar
1. Toda cita del informe tiene que estar entre lo leído en esta sesión; si no, se lee ahora o se quita.
2. Pasa `verificar_escrito` sobre el informe (en trozos de 15 artículos como mucho) y corrige lo que salga mal.
3. Entrega:
   - **Resumen:** número de verdes, ámbar y rojos y los 3 puntos que más importan.
   - **Tabla:** cláusula | semáforo | motivo (con artículo) | propuesta.
   - **Lo que falta.**
   - **Fuentes:** cada norma con su enlace oficial y la fecha de consulta; y la línea "Texto consolidado del BOE:
     informativo. La decisión es del profesional."

## Lo que no se hace
- Dar por nula una cláusula sin haber leído el artículo que lo dice.
- Mandar a las fuentes datos de las partes.
- Guardar el contrato o sus datos en el cerebro del despacho fuera de la carpeta del asunto.
