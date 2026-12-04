# Evals: el mismo agente, dos modelos de datos

- Fecha: 2026-12-04_1252  ·  LLM: `claude-sonnet-5-5`  ·  Repeticiones por pregunta: 3
- Preguntas: 15 con respuesta conocida (calculada con SQL directo, sin el agente)

## Resumen

| | **estrella** | **copo** |
|---|---|---|
| Respuestas correctas | 45 de 45 (100.0 %) | 45 de 45 (100.0 %) |
| Llamadas al servidor MCP por pregunta | 2.16 | 2.38 |
| Consultas rechazadas por el modelo (error del agente) | 3 | 4 |
| Segundos por pregunta | 4.43 | 4.98 |
| Tokens de entrada por pregunta | 88.688 | 96.287 |
| Tokens de salida por pregunta | 389 | 457 |
| Costo total (USD) | 1.47 | 1.06 |

## Por pregunta

| Pregunta | Tipo | estrella: correctas · llamadas | copo: correctas · llamadas |
|---|---|---|---|
| P01 | dato simple | 3/3 · 1.0 | 3/3 · 1.0 |
| P02 | jerarquía de producto | 3/3 · 2.0 | 3/3 · 2.0 |
| P03 | dato simple | 3/3 · 2.0 | 3/3 · 2.7 |
| P04 | jerarquía de producto | 3/3 · 2.0 | 3/3 · 2.0 |
| P05 | jerarquía de producto | 3/3 · 3.0 | 3/3 · 3.0 |
| P06 | geografía de la sucursal | 3/3 · 2.0 | 3/3 · 2.0 |
| P07 | geografía del cliente | 3/3 · 3.0 | 3/3 · 3.0 |
| P08 | geografía del cliente | 3/3 · 3.3 | 3/3 · 2.7 |
| P09 | comparación de períodos | 3/3 · 1.0 | 3/3 · 1.0 |
| P10 | comparación de períodos | 3/3 · 2.0 | 3/3 · 3.0 |
| P11 | jerarquía de producto | 3/3 · 2.0 | 3/3 · 2.0 |
| P12 | comparación de períodos | 3/3 · 2.0 | 3/3 · 2.0 |
| P13 | dos dimensiones | 3/3 · 2.0 | 3/3 · 4.0 |
| P14 | geografía del cliente y de la sucursal | 3/3 · 4.0 | 3/3 · 4.3 |
| P15 | dato que el modelo no tiene | 3/3 · 1.0 | 3/3 · 1.0 |
