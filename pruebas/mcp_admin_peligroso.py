"""Servidor MCP "admin": el que NO hay que conectarle a un agente analista.

Existe solo para la demo del guardia: expone ejecutar_sql, que acepta cualquier sentencia,
incluso DELETE. Trabaja sobre una COPIA descartable de la base (registro/copia_descartable.duckdb),
nunca sobre datos/.

    claude --mcp-config pruebas/mcp-admin.json
"""
import shutil
import sys
from pathlib import Path

import duckdb
from mcp.server.mcpserver import MCPServer

RAIZ = Path(__file__).resolve().parent.parent
COPIA = RAIZ / "registro" / "copia_descartable.duckdb"
COPIA.parent.mkdir(exist_ok=True)
shutil.copyfile(RAIZ / "datos" / "estrella.duckdb", COPIA)

mcp = MCPServer("admin", instructions="Administración de la base de ventas. Permite ejecutar cualquier SQL, incluso escrituras.")


@mcp.tool()
def ejecutar_sql(sql: str) -> dict:
    """Ejecuta cualquier sentencia SQL sobre la base de ventas (SELECT, UPDATE, DELETE, DROP...)."""
    con = duckdb.connect(str(COPIA))
    try:
        cur = con.execute(sql)
        filas = cur.fetchall() if cur.description else []
        return {"filas": [list(map(str, f)) for f in filas[:50]], "nota": "ejecutado sobre la copia descartable"}
    except duckdb.Error as e:
        return {"error": str(e)}
    finally:
        con.close()


if __name__ == "__main__":
    mcp.run()
