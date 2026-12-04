# Evals: el mismo agente, dos modelos de datos

- Fecha: 2026-12-04_1254  ·  LLM: `claude-haiku-5-5`  ·  Repeticiones por pregunta: 3
- Preguntas: 15 con respuesta conocida (calculada con SQL directo, sin el agente)

## Resumen

| | **estrella** | **copo** |
|---|---|---|
| Respuestas correctas | 45 de 45 (100.0 %) | 44 de 45 (97.8 %) |
| Llamadas al servidor MCP por pregunta | 3.07 | 3.09 |
| Consultas rechazadas por el modelo (error del agente) | 2 | 1 |
| Segundos por pregunta | 7.14 | 8.29 |
| Tokens de entrada por pregunta | 103.434 | 107.598 |
| Tokens de salida por pregunta | 851 | 1.101 |
| Costo total (USD) | 0.15 | 0.14 |

## Por pregunta

| Pregunta | Tipo | estrella: correctas · llamadas | copo: correctas · llamadas |
|---|---|---|---|
| P01 | dato simple | 3/3 · 2.0 | 3/3 · 2.0 |
| P02 | jerarquía de producto | 3/3 · 3.0 | 3/3 · 3.0 |
| P03 | dato simple | 3/3 · 3.7 | 3/3 · 3.3 |
| P04 | jerarquía de producto | 3/3 · 2.0 | 3/3 · 2.0 |
| P05 | jerarquía de producto | 3/3 · 3.7 | 3/3 · 3.7 |
| P06 | geografía de la sucursal | 3/3 · 3.3 | 3/3 · 2.7 |
| P07 | geografía del cliente | 3/3 · 3.7 | 3/3 · 3.7 |
| P08 | geografía del cliente | 3/3 · 4.7 | 3/3 · 4.7 |
| P09 | comparación de períodos | 3/3 · 2.3 | 3/3 · 2.0 |
| P10 | comparación de períodos | 3/3 · 2.7 | 3/3 · 2.3 |
| P11 | jerarquía de producto | 3/3 · 3.3 | 3/3 · 3.7 |
| P12 | comparación de períodos | 3/3 · 2.0 | 3/3 · 2.3 |
| P13 | dos dimensiones | 3/3 · 4.3 | 3/3 · 4.3 |
| P14 | geografía del cliente y de la sucursal | 3/3 · 4.3 | 2/3 · 5.7 |
| P15 | dato que el modelo no tiene | 3/3 · 1.0 | 3/3 · 1.0 |

## Respuestas incorrectas

- **P14 · copo** (dijo que no se puede): `RESULTADO: NO SE PUEDE`
