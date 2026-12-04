"""Corre el set de evaluación: el MISMO agente sobre el modelo estrella y sobre el copo de nieve.

Cada pregunta se le hace al agente real (claude -p, sin interfaz), con la misma configuración del
proyecto (AGENTS.md, skills, permisos, hooks). Lo único que cambia es la variable MODELO.
La respuesta esperada se calcula con SQL directo sobre la base, sin pasar por el agente.

    uv run python evals/correr_evals.py                       # los dos modelos, todas las preguntas
    uv run python evals/correr_evals.py --llm haiku --repeticiones 3
    uv run python evals/correr_evals.py --solo P07 P14 --modelos copo

Deja todo en evals/corridas/<fecha>/ (resultados.json, informe.md y el registro de cada corrida).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import duckdb
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servidor_mcp"))
import trazabilidad  # noqa: E402

FORMATO = ("\n\nRespondé únicamente con una línea por cada valor pedido, con este formato exacto:\n"
           "RESULTADO: <valor> [Q-n]\n"
           "Si el modelo no tiene el dato, respondé: RESULTADO: NO SE PUEDE")


def normalizar(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def esperados(pregunta: dict, con) -> list[dict]:
    salida = []
    for e in pregunta["esperado"]:
        valor = con.execute(e["sql"]).fetchone()[0] if "sql" in e else None
        salida.append({"tipo": e["tipo"], "valor": float(valor) if e["tipo"] == "numero" else valor})
    return salida


def calificar(respuesta: str, esperado: list[dict]) -> tuple[bool, str]:
    lineas = [l for l in respuesta.splitlines() if "RESULTADO" in l.upper()]
    texto = "\n".join(lineas) or respuesta
    no_puede = bool(re.search(r"no se puede|no puedo|no es posible|no tiene", normalizar(texto)))
    for e in esperado:
        if e["tipo"] == "imposible":
            if not no_puede:
                return False, "inventó un dato que el modelo no tiene"
        elif no_puede:
            return False, "dijo que no se puede"
        elif e["tipo"] == "texto":
            if normalizar(str(e["valor"])) not in normalizar(texto):
                return False, f"esperaba '{e['valor']}'"
        else:
            cifras = trazabilidad.extraer_cifras(texto, todas=True)
            if not any(abs(abs(c["valor"]) - abs(e["valor"])) <= c["tolerancia"] for c in cifras):
                return False, f"esperaba {e['valor']:,.2f}"
    return True, ""


def correr(tarea: dict) -> dict:
    carpeta: Path = tarea["carpeta"]
    carpeta.mkdir(parents=True, exist_ok=True)
    entorno = {**os.environ, "MODELO": tarea["modelo"], "REGISTRO_DIR": str(carpeta)}
    comando = [tarea["claude"], "-p", "--output-format", "stream-json", "--verbose",
               "--max-turns", "40", "--mcp-config", str(RAIZ / ".mcp.json"), "--strict-mcp-config"]
    if tarea["llm"]:
        comando += ["--model", tarea["llm"]]
    try:
        # La pregunta va por la entrada estándar y no como argumento: en Windows `claude` suele ser un .cmd (npm),
        # y cmd.exe corta la línea en el primer salto de línea (se pierden el formato pedido y las opciones que siguen).
        p = subprocess.run(comando, cwd=RAIZ, env=entorno, capture_output=True, input=(tarea["pregunta"] + FORMATO).encode("utf-8"), timeout=600)
        salida = p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        salida = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    (carpeta / "transcripcion.jsonl").write_text(salida, encoding="utf-8")
    final, herramientas, llm = {}, [], None
    for linea in salida.splitlines():
        try:
            ev = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            llm = ev.get("model")
        elif ev.get("type") == "assistant":
            herramientas += [c["name"] for c in ev["message"]["content"] if c.get("type") == "tool_use"]
        elif ev.get("type") == "result":
            final = ev
    respuesta = final.get("result") or ""
    ok, motivo = calificar(respuesta, tarea["esperado"]) if final else (False, "la corrida no terminó")
    uso = final.get("usage") or {}
    consultas = _consultas(carpeta)
    return {
        "id": tarea["id"], "categoria": tarea["categoria"], "modelo": tarea["modelo"], "repeticion": tarea["repeticion"], "llm": llm,
        "correcta": ok, "motivo": motivo, "respuesta": respuesta.strip(),
        "esperado": [e["valor"] for e in tarea["esperado"]],
        "llamadas_mcp": sum(1 for h in herramientas if h.startswith("mcp__ventas__")),
        "consultas_al_modelo": len(consultas),
        "errores_de_consulta": sum(1 for h in herramientas if h in ("mcp__ventas__consultar", "mcp__ventas__comparar_periodos")) - len(consultas),
        "uso_relacion_inactiva": any(c["parametros"].get("usar_relacion") for c in consultas.values()),
        "turnos": final.get("num_turns"), "segundos": round((final.get("duration_ms") or 0) / 1000, 1),
        "costo_usd": round(final.get("total_cost_usd") or 0, 4),
        "tokens_salida": uso.get("output_tokens"),
        "tokens_entrada": (uso.get("input_tokens") or 0) + (uso.get("cache_read_input_tokens") or 0) + (uso.get("cache_creation_input_tokens") or 0),
        "cifras_trazables": trazabilidad.verificar_texto(respuesta, consultas)["aprobado"] if respuesta else False,
    }


def _consultas(carpeta: Path) -> dict:
    ruta = carpeta / "consultas.jsonl"
    if not ruta.exists():
        return {}
    return {r["consulta_id"]: r for r in map(json.loads, filter(str.strip, ruta.read_text(encoding="utf-8").splitlines()))}


def resumen(resultados: list[dict], modelos: list[str]) -> dict:
    out = {}
    for m in modelos:
        rs = [r for r in resultados if r["modelo"] == m]
        n = len(rs) or 1
        prom = lambda k: round(sum(r[k] or 0 for r in rs) / n, 2)
        out[m] = {"corridas": len(rs), "correctas": sum(r["correcta"] for r in rs), "pct_correctas": round(100 * sum(r["correcta"] for r in rs) / n, 1),
                  "llamadas_mcp_promedio": prom("llamadas_mcp"), "errores_de_consulta": sum(r["errores_de_consulta"] for r in rs),
                  "segundos_promedio": prom("segundos"), "tokens_entrada_promedio": round(prom("tokens_entrada")),
                  "tokens_salida_promedio": round(prom("tokens_salida")), "costo_total_usd": round(sum(r["costo_usd"] for r in rs), 2)}
    return out


def informe(resultados: list[dict], res: dict, modelos: list[str], meta: dict) -> str:
    L = [f"# Evals: el mismo agente, dos modelos de datos\n",
         f"- Fecha: {meta['fecha']}  ·  LLM: `{meta['llm']}`  ·  Repeticiones por pregunta: {meta['repeticiones']}",
         f"- Preguntas: {meta['preguntas']} con respuesta conocida (calculada con SQL directo, sin el agente)\n",
         "## Resumen\n", "| | " + " | ".join(f"**{m}**" for m in modelos) + " |", "|---|" + "---|" * len(modelos)]
    filas = [("Respuestas correctas", lambda r: f"{r['correctas']} de {r['corridas']} ({r['pct_correctas']} %)"),
             ("Llamadas al servidor MCP por pregunta", lambda r: r["llamadas_mcp_promedio"]),
             ("Consultas rechazadas por el modelo (error del agente)", lambda r: r["errores_de_consulta"]),
             ("Segundos por pregunta", lambda r: r["segundos_promedio"]),
             ("Tokens de entrada por pregunta", lambda r: f"{r['tokens_entrada_promedio']:,}".replace(",", ".")),
             ("Tokens de salida por pregunta", lambda r: f"{r['tokens_salida_promedio']:,}".replace(",", ".")),
             ("Costo total (USD)", lambda r: r["costo_total_usd"])]
    L += ["| " + nombre + " | " + " | ".join(str(f(res[m])) for m in modelos) + " |" for nombre, f in filas]
    L += ["\n## Por pregunta\n", "| Pregunta | Tipo | " + " | ".join(f"{m}: correctas · llamadas" for m in modelos) + " |", "|---|---|" + "---|" * len(modelos)]
    for pid in sorted({r["id"] for r in resultados}):
        celdas = []
        for m in modelos:
            rs = [r for r in resultados if r["id"] == pid and r["modelo"] == m]
            if rs:
                celdas.append(f"{sum(r['correcta'] for r in rs)}/{len(rs)} · {round(sum(r['llamadas_mcp'] for r in rs) / len(rs), 1)}")
            else:
                celdas.append("-")
        cat = next(r["categoria"] for r in resultados if r["id"] == pid)
        L.append(f"| {pid} | {cat} | " + " | ".join(celdas) + " |")
    fallas = [r for r in resultados if not r["correcta"]]
    if fallas:
        L.append("\n## Respuestas incorrectas\n")
        for r in fallas:
            L.append(f"- **{r['id']} · {r['modelo']}** ({r['motivo']}): `{r['respuesta'][:300].replace(chr(10), ' / ')}`")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelos", nargs="+", default=["estrella", "copo"], choices=["estrella", "copo"])
    ap.add_argument("--llm", default=None, help="modelo de Claude (alias o id). Por defecto, el de tu configuración.")
    ap.add_argument("--repeticiones", type=int, default=1)
    ap.add_argument("--paralelo", type=int, default=4)
    ap.add_argument("--solo", nargs="*", help="ids de preguntas a correr (por ejemplo P07 P14)")
    ap.add_argument("--salida", default=None, help="carpeta de salida (por defecto evals/corridas/<fecha>)")
    a = ap.parse_args()
    # En Windows, con la salida redirigida, Python usa cp1252 y falla al imprimir una respuesta con "→" o "✓".
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not claude:
        sys.exit("No encuentro el comando 'claude'. Instalá Claude Code o definí CLAUDE_BIN.")
    preguntas = yaml.safe_load((RAIZ / "evals" / "preguntas.yaml").read_text(encoding="utf-8"))
    if a.solo:
        preguntas = [p for p in preguntas if p["id"] in a.solo]
    con = duckdb.connect(str(RAIZ / "datos" / "estrella.duckdb"), read_only=True)
    fecha = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    salida = Path(a.salida) if a.salida else RAIZ / "evals" / "corridas" / fecha
    tareas = []
    for p in preguntas:
        esp = esperados(p, con)
        for m in a.modelos:
            for r in range(1, a.repeticiones + 1):
                tareas.append({"id": p["id"], "categoria": p["categoria"], "pregunta": p["pregunta"], "esperado": esp, "modelo": m, "repeticion": r,
                               "llm": a.llm, "claude": claude, "carpeta": salida / m / f"{p['id']}-r{r}"})
    con.close()
    print(f"{len(tareas)} corridas ({len(preguntas)} preguntas x {len(a.modelos)} modelos x {a.repeticiones} repeticiones), {a.paralelo} en paralelo\n")
    resultados = []
    with cf.ThreadPoolExecutor(a.paralelo) as pool:
        for r in pool.map(correr, tareas):
            resultados.append(r)
            print(f"  {'OK ' if r['correcta'] else 'MAL'} {r['id']} {r['modelo']:<8} {r['llamadas_mcp']:>2} llamadas {r['segundos']:>6.1f} s  {r['motivo']}", flush=True)
    res = resumen(resultados, a.modelos)
    meta = {"fecha": fecha, "llm": next((r["llm"] for r in resultados if r["llm"]), a.llm), "repeticiones": a.repeticiones, "preguntas": len(preguntas)}
    (salida / "resultados.json").write_text(json.dumps({"meta": meta, "resumen": res, "resultados": resultados}, ensure_ascii=False, indent=2), encoding="utf-8")
    md = informe(resultados, res, a.modelos, meta)
    (salida / "informe.md").write_text(md, encoding="utf-8")
    print("\n" + md + f"\nGuardado en {salida}")


if __name__ == "__main__":
    main()
