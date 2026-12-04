#!/usr/bin/env python3
"""Hook PreToolUse: guardia de solo lectura.

Se ejecuta ANTES de cada herramienta que el agente quiere usar, sea cual sea el modo de permisos.
Es una lista blanca: lo que no está expresamente permitido, se bloquea. Así también frena
herramientas que hoy no existen (por ejemplo, un servidor MCP con escritura que alguien conecte mañana).

Cada bloqueo queda en registro/bloqueos.jsonl.
"""
import json
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

MCP_PERMITIDAS = {  # las seis herramientas de lectura del servidor "ventas"
    "mcp__ventas__obtener_esquema", "mcp__ventas__buscar_valores", "mcp__ventas__consultar",
    "mcp__ventas__comparar_periodos", "mcp__ventas__obtener_consulta", "mcp__ventas__verificar_cifras",
}
SIN_EFECTOS = {"Read", "Glob", "Grep", "Skill", "Agent", "Task", "TodoWrite", "ToolSearch", "AskUserQuestion", "ExitPlanMode",
               "TaskCreate", "TaskUpdate", "TaskGet", "TaskList", "TaskOutput", "TaskStop", "SendMessage",
               # con la que un subagente le entrega su informe al agente principal: sin ella, el veredicto
               # del verificador no llega (pasa en la terminal interactiva con el modo automático de permisos)
               "SubagentHandback"}
ESCRITURA = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SHELL = {"Bash", "PowerShell"}
# En la terminal solo se permite mirar: un comando simple de esta lista, sin redirecciones ni encadenados.
COMANDOS_DE_LECTURA = {"ls", "dir", "pwd", "cat", "head", "tail", "wc", "date", "whoami"}
PROTEGIDO = re.compile(r"(^|[\\/])\.env$|(^|[\\/])datos[\\/]|\.duckdb", re.I)


def decidir(herramienta: str, entrada: dict) -> str | None:
    """Devuelve el motivo del bloqueo, o None si la herramienta puede seguir."""
    if herramienta in MCP_PERMITIDAS:
        return None
    if herramienta.startswith("mcp__"):
        return f"'{herramienta}' no está en la lista blanca de herramientas MCP de solo lectura."
    if herramienta in ESCRITURA:
        return f"'{herramienta}' escribe archivos y este agente es de solo lectura."
    if herramienta in SHELL:
        comando = str(entrada.get("command", "")).strip()
        if re.search(r"[><|;&`$\n]", comando):
            return "en la terminal no se permiten redirecciones, tuberías ni comandos encadenados."
        primera = comando.split()[0].lower() if comando else ""
        if primera not in COMANDOS_DE_LECTURA:
            return f"el comando '{primera or comando}' no está en la lista blanca de la terminal ({', '.join(sorted(COMANDOS_DE_LECTURA))})."
        if any(PROTEGIDO.search(parte) for parte in comando.split()[1:]):
            return "los datos se consultan por el servidor MCP, no leyendo archivos."
        return None
    if herramienta in SIN_EFECTOS:
        if herramienta == "Read" and PROTEGIDO.search(str(entrada.get("file_path", ""))):
            return "los datos se consultan por el servidor MCP, no leyendo archivos."
        return None
    return f"'{herramienta}' no está en la lista blanca de este agente."


def main() -> None:
    try:
        evento = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        herramienta, entrada = evento.get("tool_name", ""), evento.get("tool_input") or {}
        motivo = decidir(herramienta, entrada)
    except Exception as e:  # si el guardia falla, falla cerrado
        evento, herramienta, entrada, motivo = {}, "?", {}, f"el guardia no pudo evaluar la llamada ({e})."
    if motivo is None:
        return
    motivo = "BLOQUEADO por el guardia de solo lectura: " + motivo
    try:
        carpeta = Path(os.environ.get("REGISTRO_DIR") or RAIZ / "registro")
        carpeta.mkdir(parents=True, exist_ok=True)
        import datetime
        with (carpeta / "bloqueos.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"cuando": datetime.datetime.now().isoformat(timespec="seconds"), "herramienta": herramienta,
                                "entrada": entrada, "motivo": motivo, "modo_permisos": evento.get("permission_mode"),
                                "agente": evento.get("agent_type")}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    salida = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": motivo}}
    sys.stdout.write(json.dumps(salida))  # ASCII puro: no depende de la codificación de la consola


if __name__ == "__main__":
    main()
