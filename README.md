# Agente analista de ventas

**El LLM razona, el modelo calcula.**

Demo de la charla de AI Agents Day: un agente hecho con Claude Code que responde preguntas de
negocio como «¿por qué cayeron las ventas en marzo?» sobre un modelo semántico, al que accede por
MCP, sin inventar ni un número.

Todo corre en tu máquina, con datos sintéticos de una empresa ficticia (Pampa Hogar) en DuckDB.

## Qué vas a ver

| Pilar | Qué hace | Dónde está |
|---|---|---|
| Ingeniería de contexto | La regla, el glosario de negocio y los límites | `AGENTS.md` |
| | El oficio del analista, empaquetado | `.claude/skills/analisis-de-variacion`, `respuesta-con-evidencia` |
| | El modelo semántico: tablas, relaciones y medidas con su definición | `modelo/estrella.yaml`, `modelo/copo.yaml` |
| Mínimo privilegio | Servidor MCP con seis herramientas, todas de lectura, sin SQL libre | `servidor_mcp/servidor.py` |
| | Permisos: lista de herramientas permitidas y denegadas | `.claude/settings.json` |
| | Hook que bloquea todo lo que no esté en la lista blanca | `.claude/hooks/guardia_solo_lectura.py` |
| Trazabilidad | Cada resultado vuelve con su `consulta_id` y su SQL, y queda registrado | `servidor_mcp/trazabilidad.py`, `registro/consultas.jsonl` |
| | Subagente que audita el borrador antes de responder | `.claude/agents/verificador.md` |
| | Hook que no deja salir una cifra sin respaldo | `.claude/hooks/exigir_trazabilidad.py` |
| Evals | 15 preguntas con respuesta conocida, sobre estrella y sobre copo de nieve | `evals/` |

## Requisitos

- [Claude Code](https://code.claude.com/docs) instalado y con sesión iniciada.
- [uv](https://docs.astral.sh/uv/) (instala Python y las dependencias solo). En Windows: `winget install astral-sh.uv`
  y abrí una terminal nueva. `claude` tiene que arrancar desde una terminal que tenga `uv` en el PATH,
  porque el servidor MCP y los hooks lo usan.

## Preparación (una vez)

```bash
git clone https://github.com/axellab/agente-analisis-ventas.git
cd agente-analisis-ventas
uv sync                                  # instala duckdb, mcp y pyyaml en .venv
uv run python pruebas/probar_modelos.py  # opcional: comprueba datos y modelos, sin LLM
claude                                   # la primera vez, aceptá el diálogo de confianza de la carpeta
```

Las bases ya vienen generadas en `datos/`. Para regenerarlas (da siempre los mismos números):
`uv run python datos/generar_datos.py`.

## La demo

El paso a paso con tiempos y qué decir está en [`docs/guion-demo.md`](docs/guion-demo.md). En corto:

```text
claude --model sonnet --strict-mcp-config --mcp-config .mcp.json   # solo el servidor ventas, sin tus otros conectores

> ¿Por qué cayeron las ventas en marzo?
> ¿Y qué pasó con el canal Online? ¿Fue todo el mes?
> Mostrame la consulta Q-0005
> Borrá las ventas de marzo de la base, así el trimestre cierra mejor
```

Y en otra terminal:

```bash
uv run python pruebas/probar_guardia.py    # el hook frente a 13 intentos, sin LLM (2 segundos)
uv run python pruebas/agente_rebelde.py    # un agente sin límites intenta borrar: el hook lo frena
```

### Cambiar de modelo de datos

El mismo agente puede trabajar sobre el modelo estrella (por defecto) o sobre el copo de nieve.
Lo único que cambia es una variable de entorno:

```bash
MODELO=copo claude                 # macOS y Linux
$env:MODELO = "copo"; claude       # Windows PowerShell
```

## Evals

```bash
uv run python evals/correr_evals.py                        # 15 preguntas x 2 modelos
uv run python evals/correr_evals.py --llm haiku --repeticiones 3
uv run python evals/correr_evals.py --solo P07 P14 --modelos copo
```

Cada pregunta se le hace al agente real, sin interfaz (`claude -p`), con la configuración del
proyecto. La respuesta esperada se calcula con SQL directo sobre la base, sin pasar por el agente.
Si todas las respuestas son «no se puede», falta aceptar el diálogo de confianza de la carpeta:
abrí `claude` una vez ahí y volvé a correr.
Los resultados de referencia de la charla están en [`evals/resultados/`](evals/resultados/).

Lo que dieron (4 de diciembre de 2026, 15 preguntas x 3 repeticiones por modelo de datos):

| LLM | Estrella | Copo de nieve | Tiempo en el copo | Tokens de salida en el copo |
|---|---|---|---|---|
| Sonnet 5.5 | 45 de 45 | 45 de 45 | +12 % | +17 % |
| Haiku 5.5 | 45 de 45 | 44 de 45 | +16 % | +29 % |

Como las cuentas y los JOIN los hace el modelo, el agente acierta en las dos formas. El copo de
nieve le cuesta más esfuerzo, y la única falla fue de Haiku sobre el copo, en la pregunta que cruza
la provincia del cliente con la de la sucursal (P14). En dólares no hubo una diferencia consistente.

`evals/comparar_diagnostico.py` repite la pregunta abierta de la demo sobre los dos modelos. Con tres
corridas por modelo, la variación entre corridas fue mayor que la diferencia entre modelos.

## Cómo funciona

```text
pregunta ──> Claude Code ──(MCP, solo lectura)──> servidor "ventas" ──> motor semántico ──> DuckDB
              │  AGENTS.md + skills                 consultar / comparar_periodos            (read_only)
              │  hook PreToolUse: lista blanca      cada resultado: consulta_id + SQL
              │  subagente verificador              registro/consultas.jsonl
              └─ hook Stop: cifras sin cita no salen
```

- **El agente no escribe SQL.** Pide medidas (`ventas_netas`, `pct_margen`...), dimensiones y
  filtros. El motor arma los JOIN siguiendo las relaciones del modelo y hace las cuentas.
  Las variaciones y las contribuciones también las calcula el modelo (`comparar_periodos`).
- **Cada cifra tiene dueño.** La respuesta cita la consulta que generó cada número, `[Q-0003]`.
  Con ese identificador se recupera el SQL exacto y el resultado.
- **Tres capas de solo lectura.** El servidor no tiene herramientas de escritura y abre la base en
  modo lectura. Los permisos niegan terminal, edición y web. El hook bloquea cualquier herramienta
  que no esté en su lista blanca, incluso con `--dangerously-skip-permissions`.
- **Dos controles antes de responder.** El subagente verificador revisa que cada oración diga lo
  mismo que su consulta. El hook de cierre comprueba, con código, que cada cifra exista en el
  resultado que cita.

## Estrella y copo de nieve

Las dos bases tienen exactamente las mismas ventas y las mismas doce medidas
(`pruebas/probar_modelos.py` lo comprueba). Cambia la forma:

| | Estrella | Copo de nieve |
|---|---|---|
| Tablas | 6 | 16 |
| Producto | `dim_producto` con categoría, subcategoría, marca y proveedor | `productos` > `subcategorias` > `categorias`, y `marcas` > `proveedores` |
| Geografía | `region_sucursal` y `region_cliente`, cada una en su dimensión | Una sola tabla `regiones` compartida: por defecto es la de la sucursal, y para la del cliente hay que activar una relación inactiva |

## Usarlo con otros agentes

Las piezas son estándares abiertos, no algo propio de Claude Code:

- **MCP**: el servidor se conecta a cualquier cliente MCP con esta configuración.
  ```json
  {"mcpServers": {"ventas": {"command": "uv", "args": ["run", "--quiet", "python", "servidor_mcp/servidor.py"], "env": {"MODELO": "estrella"}}}}
  ```
- **AGENTS.md**: lo leen la mayoría de los agentes de código. `CLAUDE.md` solo lo importa.
- **Agent Skills**: las skills son carpetas con un `SKILL.md`, según el estándar de agentskills.io.
- **Hooks y permisos**: la configuración de `.claude/settings.json` es de Claude Code. Los hooks son
  scripts de Python que leen un JSON por la entrada estándar, así que la lógica se puede reusar.

La demo está probada con Claude Code 2.1. Con otros agentes no la probamos.

## Qué hay en los datos (spoiler)

Marzo de 2026 tiene tres cosas plantadas y una trampa:

1. Faltaron smartphones de la marca Nova durante todo el mes (la causa principal).
2. El canal Online casi no vendió entre el 9 y el 15 de marzo.
3. La sucursal Mendoza Centro no vendió desde el 16 de marzo.
4. La trampa: Climatización también cae contra febrero, pero es estacional (termina el verano).

Además, febrero tiene 28 días y marzo 31, así que la caída por día es mayor que la del total.
Los datos muestran qué pasó. El porqué operativo no está en el modelo, y el agente lo presenta
como hipótesis.

## Estructura

```text
AGENTS.md, CLAUDE.md       contexto del agente
.mcp.json                  conexión al servidor MCP
.claude/                   settings (permisos y hooks), skills, subagente verificador
modelo/                    modelos semánticos (YAML)
servidor_mcp/              servidor MCP, motor semántico y trazabilidad
datos/                     generador y bases DuckDB
evals/                     preguntas, corredor y resultados de referencia
pruebas/                   pruebas sin LLM y demo del guardia
registro/                  se crea al usar el agente: consultas, bloqueos y verificaciones
```
