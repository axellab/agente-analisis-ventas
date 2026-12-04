#!/usr/bin/env python3
"""Hook Stop: ninguna respuesta sale con una cifra sin respaldo.

Cuando el agente va a terminar, extrae las cifras de su respuesta y comprueba cada una contra
el resultado de la consulta que cita (registro/consultas.jsonl). Si alguna no tiene cita o no
coincide, bloquea el cierre y le devuelve el detalle para que la corrija consultando de nuevo.

Es código, no un pedido en el prompt: se ejecuta siempre. Como mucho insiste MAX_INTENTOS veces
por respuesta; si aun así no cierra, deja pasar y lo anota como NO VERIFICADA en registro/verificaciones.jsonl.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "servidor_mcp"))
MAX_INTENTOS = 2


def main() -> None:
    import trazabilidad

    evento = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    texto = evento.get("last_assistant_message") or ""
    sesion = str(evento.get("session_id", "sesion"))
    informe = trazabilidad.verificar_texto(texto)
    contador = trazabilidad.dir_registro() / f".intentos-{sesion}"
    intentos = int(contador.read_text()) if contador.exists() else 0
    problemas = [d for d in informe["detalle"] if d["estado"] != "OK"]

    if not problemas:
        contador.unlink(missing_ok=True)
        trazabilidad.anotar("verificaciones.jsonl", {"sesion": sesion, "resultado": "VERIFICADA", "cifras": informe["cifras"]})
        return
    if intentos >= MAX_INTENTOS:
        contador.unlink(missing_ok=True)
        trazabilidad.anotar("verificaciones.jsonl", {"sesion": sesion, "resultado": "NO VERIFICADA", "cifras": informe["cifras"], "problemas": problemas})
        return
    contador.write_text(str(intentos + 1))
    lineas = [f"- {p['cifra']} (línea {p['linea']}): {p['estado']}. {p.get('motivo', '')}" for p in problemas]
    motivo = ("Control de trazabilidad: la respuesta todavía no puede salir. "
              f"{len(problemas)} de {informe['cifras']} cifras no están respaldadas:\n" + "\n".join(lineas) +
              "\nCada cifra debe llevar después, en la misma línea, la cita [Q-n] de la consulta cuyo resultado contiene ese valor. "
              "Si la cifra salió de una cuenta propia, pedísela al modelo con consultar o comparar_periodos. "
              "Reescribí la respuesta completa y corregida.")
    sys.stdout.write(json.dumps({"decision": "block", "reason": motivo}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # un error del control no debe dejar colgada la sesión
        sys.stderr.write(f"exigir_trazabilidad: {e}\n")
