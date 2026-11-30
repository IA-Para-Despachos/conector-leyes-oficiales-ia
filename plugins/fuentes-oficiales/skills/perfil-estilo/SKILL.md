---
name: perfil-estilo
description: Crea o actualiza el perfil de estilo de escritura del despacho (tono, tratamiento, estructura, fórmulas de saludo y despedida, cómo cita, longitud, palabras que usa y que evita) a partir de 3 a 5 escritos suyos, y lo guarda en local en estilo-despacho.md para que todos los escritos y revisiones lo sigan. Úsala cuando digan "aprende cómo escribimos", "que suene como nosotros", "perfil de estilo", "guarda nuestro estilo", o la primera vez que se pida redactar un escrito y no exista estilo-despacho.md.
---

<!-- Fuentes oficiales (versión abierta) 0.3.3. Hecho por Jurium. Licencia MIT (LICENSE). -->

# Perfil de estilo del despacho (en local)

Para qué: que los escritos que redacta Claude suenen al despacho desde el primer borrador. El perfil vive en un
archivo de la carpeta del despacho (`estilo-despacho.md`), no sale del equipo y lo usan las skills `escritos-asesoria`,
`escrito-con-fuentes` y `revision-contrato`.

## 1. Pedir los ejemplos
- Pide **de 3 a 5 escritos reales** del despacho de tipos distintos (un correo a un cliente, un escrito a Hacienda o a
  la Seguridad Social, un informe, un recurso...).
- **Antes de pegarlos, que quiten los datos del cliente** (nombres, DNI, direcciones, importes que identifiquen): con
  huecos tipo [CLIENTE], [NIF], [IMPORTE] basta. Si llegan con datos, no los copies al perfil.

## 2. Sacar el estilo
Del conjunto, anota solo lo que se repite (no lo de un escrito suelto):
- **Tono y tratamiento:** tú o usted, cercano o formal; primera persona del despacho ("le informamos") o impersonal.
- **Estructura** por tipo de escrito: cómo empieza, cómo ordena (conclusión primero o al final), apartados y su
  numeración (romanos, PRIMERO/SEGUNDO, 1., a)).
- **Fórmulas** de saludo, de cortesía y de despedida; firma (sin nombres de personas: "[FIRMA]").
- **Citas:** cómo cita normas ("art. 27 LGT", "artículo 27 de la Ley 58/2003"), doctrina y sentencias.
- **Longitud** de frases y párrafos; uso de negritas, listas y tablas.
- **Palabras y giros** que usa y que evita (incluidas expresiones que no le gustan).

## 3. Guardar
Escribe (o actualiza, conservando lo que siga valiendo) `estilo-despacho.md` en la carpeta del despacho con esta forma:
```
# Estilo del despacho (actualizado AAAA-MM-DD, a partir de N escritos)
## Tono y tratamiento
## Estructura por tipo de escrito
## Fórmulas
## Cómo cita
## Longitud y formato
## Usa / evita
```
Sin datos de clientes ni nombres de personas. Enseña el resultado al usuario y pregúntale si algo no le representa.

## 4. Usarlo
Las demás skills, si existe `estilo-despacho.md`, lo leen antes de redactar. El estilo nunca cambia el fondo: las citas
siguen leyéndose en la fuente y comprobándose. Si el usuario corrige un borrador ("esto no lo decimos así"), ofrece
añadir la corrección al perfil.
