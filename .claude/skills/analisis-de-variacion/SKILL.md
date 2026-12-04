---
name: analisis-de-variacion
description: Método del analista para explicar por qué subió o bajó una métrica (ventas, margen, tickets) entre dos períodos. Usar ante preguntas como "¿por qué cayeron las ventas en marzo?", "¿qué explica la suba?", "¿qué pasó con...?".
---

# Análisis de variación

Así diagnostica una caída (o una suba) un analista con oficio. Seguí los pasos en orden y
frená cuando la explicación ya esté completa: no hace falta abrir todas las dimensiones siempre.

## 1. Confirmar el hecho antes de explicarlo

- `comparar_periodos` sin agrupar, contra el **período anterior** y contra el **mismo período
  del año anterior**. Si solo cae contra uno de los dos, eso ya es un hallazgo.
- Mirá `variacion_promedio_diario_pct` del total: los meses no tienen los mismos días
  (febrero tiene 28). Una caída puede ser más grande o más chica de lo que parece.

## 2. Abrir por una dimensión a la vez

`comparar_periodos` agrupando por canal, categoría, marca, región de la sucursal, sucursal y
segmento. De a una dimensión por consulta. En cada resultado mirá `contribucion_pct`:

- Una fila con contribución alta concentra la caída: ahí hay una causa.
- Si todas las filas caen parecido, esa dimensión no explica nada: es un efecto general.
- Contribución negativa = esa fila fue en contra del total (subió mientras el total caía).

## 3. Profundizar donde se concentra

Bajá un nivel solo en lo que explica: categoría > subcategoría > marca > producto, o región >
sucursal. Filtrá por el valor encontrado y volvé a comparar. Si sospechás de un tramo del mes,
agrupá por fecha para ver si la caída fue todo el período o unos días puntuales.

## 4. Buscar lo que queda sin explicar

Una causa grande tapa a las chicas. Cuando encuentres la principal, **sacala con un filtro**
(por ejemplo, marca distinta de la que cayó) y repetí el paso 2 sobre el resto. Si lo que queda
sigue cayendo por día, hay otra causa: buscala igual, por canal, por sucursal y por fecha.

## 5. Descartar la estacionalidad

Si algo cae contra el mes anterior pero **también** cayó entre esos mismos meses el año pasado,
es estacional (aires acondicionados después del verano), no un problema. Comparalo contra el
mismo mes del año anterior antes de llamarlo causa.

## 6. Separar volumen de precio

Para cada causa, mirá `unidades`, `tickets`, `precio_promedio` y `pct_descuento`. ¿Se vendió
menos o se vendió más barato? Cambia por completo la recomendación.

## 7. Cuidado con sumar causas

Las dimensiones se pisan: la misma venta perdida aparece en su marca, en su canal y en su
sucursal. Las contribuciones de dimensiones distintas **no se suman entre sí**. Decí qué explica
cada corte por separado y avisá cuando dos causas se superponen.

## 8. Redactar

1. **El hecho**: cuánto cayó, contra qué, y por día.
2. **Las causas**, ordenadas por contribución, cada una con su cifra y su cita.
3. **Lo que no fue**: lo que revisaste y descartaste (por ejemplo, estacionalidad o precio).
4. **Hipótesis y próximos pasos**: los datos muestran qué pasó, no por qué. Proponé qué
   confirmar y con quién (stock, sistemas, operaciones).
