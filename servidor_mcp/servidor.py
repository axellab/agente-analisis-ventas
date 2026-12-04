"""Servidor MCP "ventas": acceso de SOLO LECTURA al modelo semántico de Pampa Hogar.

Variables de entorno:
  MODELO        estrella (por defecto) | copo
  REGISTRO_DIR  carpeta del registro de consultas (por defecto ./registro)

Todas las herramientas son de lectura. No existe ninguna que reciba SQL: el agente
pide medidas y el modelo calcula. Cada resultado vuelve con un consulta_id (Q-0001...)
y con el SQL exacto que lo generó, y queda guardado en registro/consultas.jsonl.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trazabilidad  # noqa: E402
from motor import ErrorDeModelo, Modelo  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_MODELO = os.environ.get("MODELO") or "estrella"
if NOMBRE_MODELO not in ("estrella", "copo"):
    sys.exit(f"MODELO debe ser 'estrella' o 'copo' (llegó {NOMBRE_MODELO!r})")
modelo = Modelo(RAIZ / "modelo" / f"{NOMBRE_MODELO}.yaml", RAIZ / "datos" / f"{NOMBRE_MODELO}.duckdb")

mcp = MCPServer(
    "ventas",
    instructions="Modelo semántico de ventas de Pampa Hogar, solo lectura. Empezá por obtener_esquema. "
                 "Pedí medidas con consultar o comparar_periodos: el modelo hace todas las cuentas. "
                 "Citá cada cifra con el consulta_id que la generó.",
)
LECTURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def _error(e: Exception) -> dict:
    return {"error": str(e)}


@mcp.tool(annotations=LECTURA)
def obtener_esquema() -> dict[str, Any]:
    """Devuelve el modelo semántico completo: tablas, columnas, relaciones y medidas con su definición de negocio.

    Llamala una vez antes de consultar. Las columnas se nombran siempre como 'tabla.columna'.
    """
    return modelo.esquema()


@mcp.tool(annotations=LECTURA)
def buscar_valores(columna: str, contiene: str | None = None, limite: int = 50) -> dict[str, Any]:
    """Lista los valores distintos de una columna de dimensión, para no adivinar cómo se escribe un filtro.

    columna: 'tabla.columna'. contiene: texto a buscar (opcional, sin distinguir mayúsculas).
    """
    try:
        _, valores = modelo.valores(columna, contiene, limite)
        return {"columna": columna, "valores": valores}
    except ErrorDeModelo as e:
        return _error(e)


@mcp.tool(annotations=LECTURA)
def consultar(medidas: list[str], agrupar_por: list[str] | None = None, filtros: list[dict[str, Any]] | None = None,
              periodo: str | None = None, ordenar_por: str | None = None, descendente: bool = True, limite: int = 50,
              usar_relacion: list[str] | None = None) -> dict[str, Any]:
    """Calcula una o más medidas del modelo, opcionalmente agrupadas y filtradas. El modelo arma los JOIN y hace las cuentas.

    medidas: nombres de medidas del esquema, por ejemplo ["ventas_netas", "tickets"]. No se aceptan fórmulas.
    agrupar_por: columnas 'tabla.columna' por las que abrir el resultado.
    filtros: lista de {"columna": "tabla.columna", "op": "=", "valor": ...}.
             op: =, !=, >, >=, <, <=, en (lista), no_en (lista), entre ([desde, hasta]), contiene.
    periodo: '2026' (año), '2026-03' (mes), '2026-T1' (trimestre) o '2026-03-09..2026-03-15' (rango de días).
    ordenar_por: una medida o columna del resultado. Por defecto, la primera medida de mayor a menor.
    usar_relacion: relaciones inactivas a activar para esta consulta, por ejemplo ["clientes.ciudad_id"].
    Devuelve consulta_id, el SQL ejecutado y las filas. Citá el consulta_id junto a cada cifra que uses.
    """
    try:
        sql, columnas, filas = modelo.consultar(medidas, agrupar_por, filtros, periodo, ordenar_por, descendente, limite, usar_relacion)
    except ErrorDeModelo as e:
        return _error(e)
    parametros = {"medidas": medidas, "agrupar_por": agrupar_por or [], "filtros": filtros or [], "periodo": periodo, "usar_relacion": usar_relacion or []}
    cid = trazabilidad.registrar("consultar", parametros, sql, columnas, filas)
    return {"consulta_id": cid, "sql": sql, "filas": filas}


@mcp.tool(annotations=LECTURA)
def comparar_periodos(medida: str, periodo_base: str, periodo_actual: str, agrupar_por: list[str] | None = None,
                      filtros: list[dict[str, Any]] | None = None, limite: int = 20,
                      usar_relacion: list[str] | None = None) -> dict[str, Any]:
    """Compara una medida entre dos períodos y calcula la variación. Es la herramienta para explicar una caída o una suba.

    periodo_base / periodo_actual: mismos formatos que 'periodo' en consultar (por ejemplo '2026-02' y '2026-03').
    agrupar_por: abre la variación por esas columnas. Cada fila trae valor_base, valor_actual, variacion,
      variacion_pct y, si la medida es aditiva, contribucion_pct = qué parte de la variación TOTAL explica esa fila
      (positivo = empuja en el mismo sentido que el total). Las filas vienen ordenadas de la mayor caída a la mayor suba.
    total: la variación sin agrupar, con la cantidad de días de cada período y el promedio diario
      (los meses no tienen la misma cantidad de días).
    Devuelve consulta_id, el SQL ejecutado, las filas y el total. Citá el consulta_id junto a cada cifra que uses.
    """
    try:
        sql, columnas, filas, total = modelo.comparar_periodos(medida, periodo_base, periodo_actual, agrupar_por, filtros, limite, usar_relacion)
    except ErrorDeModelo as e:
        return _error(e)
    parametros = {"medida": medida, "periodo_base": periodo_base, "periodo_actual": periodo_actual, "agrupar_por": agrupar_por or [],
                  "filtros": filtros or [], "usar_relacion": usar_relacion or []}
    cid = trazabilidad.registrar("comparar_periodos", parametros, sql, columnas, filas, {"total": total})
    return {"consulta_id": cid, "sql": sql, "total": total, "filas": filas}


@mcp.tool(annotations=LECTURA)
def obtener_consulta(consulta_id: str) -> dict[str, Any]:
    """Recupera del registro una consulta ya ejecutada: parámetros, SQL y resultado. Sirve para auditar una cifra."""
    r = trazabilidad.leer_consultas().get(consulta_id.strip().strip("[]"))
    return r or _error(ValueError(f"No existe {consulta_id} en el registro."))


@mcp.tool(annotations=LECTURA)
def verificar_cifras(texto: str) -> dict[str, Any]:
    """Verificación determinística: extrae cada cifra del texto y comprueba que figure, con ese valor, en el resultado de la consulta que cita.

    Por cada cifra devuelve el estado (OK, SIN_CITA, CITA_INEXISTENTE, NO_COINCIDE) y, si está OK, en qué fila y
    columna de qué consulta aparece. En consultas_citadas van los parámetros de cada consulta (medida, períodos, filtros).
    No decide si la oración dice lo mismo que la consulta: eso lo revisa quien verifica, con estos datos.
    """
    return trazabilidad.verificar_texto(texto)


if __name__ == "__main__":
    mcp.run()
