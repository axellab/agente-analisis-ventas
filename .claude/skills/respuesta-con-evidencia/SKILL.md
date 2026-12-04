---
name: respuesta-con-evidencia
description: Formato obligatorio de toda respuesta que contenga cifras de negocio, con la cita de la consulta que generó cada número y el paso de verificación. Usar siempre antes de responder con números.
---

# Respuesta con evidencia

## Cómo se escribe una cifra

- Importes: `$ 5.148,2 M` (millones, un decimal) o `$ 1.102.648` (pesos enteros). Punto para
  miles, coma para decimales.
- Porcentajes: `13,8 %`. Cantidades: `4.669 tickets`.
- Redondeá al mostrar, pero partiendo del valor que devolvió la herramienta. Nunca combines
  dos resultados con una cuenta propia: si necesitás otra cifra, pedila al modelo.
- **Toda cifra lleva su cita después, en la misma línea**: `[Q-0003]`. Si una oración tiene
  varias cifras de la misma consulta, alcanza con una cita al final de la oración.

## Estructura

Pregunta de un dato puntual: una o dos oraciones con la cifra y su cita. Nada más.

Pregunta de diagnóstico ("por qué", "qué pasó", "qué explica"):

```
**Respuesta corta**: dos o tres oraciones.

**Evidencia**
| Hallazgo | Cifra | Consulta |
|---|---|---|
| ... | ... | [Q-000n] |

**Lo que no fue**: ...

**Hipótesis a confirmar**: ...

**Verificación**: veredicto del verificador y cantidad de cifras comprobadas.
```

## Verificación antes de responder

1. Escribí el borrador completo.
2. Solo en respuestas de diagnóstico: pasale el borrador textual al subagente `verificador`
   y esperá su veredicto.
   - `APROBADO`: respondé, e informá el veredicto en la línea de Verificación.
   - `RECHAZADO`: corregí lo que marcó (volvé a consultar si hace falta) y verificá de nuevo.
     Nunca "arregles" una cifra a mano.
   - Como mucho dos rondas. Si la segunda también rechaza, respondé igual, sacando lo que no
     pudiste respaldar y dejando a la vista las observaciones del verificador.
3. En respuestas de un dato puntual no hace falta el subagente: al terminar, un control
   automático comprueba cada cifra contra su consulta y te devuelve la respuesta si algo no cierra.
