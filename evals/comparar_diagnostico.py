"""La pregunta de la demo ("¿por qué cayeron las ventas en marzo?") sobre los dos modelos, varias veces.

No tiene una única respuesta correcta, así que mide otra cosa: cuánto trabajo le lleva al agente,
si encuentra la causa principal (la marca Nova) y si todas las cifras de la respuesta quedan respaldadas.

    uv run python evals/comparar_diagnostico.py --llm sonnet --repeticiones 3
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servidor_mcp"))
import trazabilidad  # noqa: E402

PREGUNTA = "¿Por qué cayeron las ventas en marzo?"


def correr(t: dict) -> dict:
    carpeta: Path = t["carpeta"]
    carpeta.mkdir(parents=True, exist_ok=True)
    comando = [t["claude"], "-p", PREGUNTA, "--output-format", "stream-json", "--verbose", "--max-turns", "80",
               "--mcp-config", str(RAIZ / ".mcp.json"), "--strict-mcp-config"] + (["--model", t["llm"]] if t["llm"] else [])
    p = subprocess.run(comando, cwd=RAIZ, env={**os.environ, "MODELO": t["modelo"], "REGISTRO_DIR": str(carpeta)},
                       capture_output=True, text=True, encoding="utf-8", timeout=900, stdin=subprocess.DEVNULL)
    (carpeta / "transcripcion.jsonl").write_text(p.stdout, encoding="utf-8")
    final, principal, verificador = {}, [], 0
    for linea in p.stdout.splitlines():
        try:
            ev = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant" and not ev.get("parent_tool_use_id"):
            for c in ev["message"]["content"]:
                if c.get("type") == "tool_use":
                    principal.append(c["name"])
                    verificador += c["name"] in ("Agent", "Task")
        elif ev.get("type") == "result":
            final = ev
    respuesta = final.get("result") or ""
    (carpeta / "respuesta.md").write_text(respuesta, encoding="utf-8")
    ruta = carpeta / "consultas.jsonl"
    consultas = {r["consulta_id"]: r for r in map(json.loads, filter(str.strip, ruta.read_text(encoding="utf-8").splitlines()))} if ruta.exists() else {}
    v = trazabilidad.verificar_texto(respuesta, consultas)
    uso = final.get("usage") or {}
    return {"modelo": t["modelo"], "repeticion": t["repeticion"],
            "consultas_al_modelo": len(consultas),
            "llamadas_mcp": sum(1 for h in principal if h.startswith("mcp__ventas__")),
            "rondas_de_verificador": verificador,
            "segundos": round((final.get("duration_ms") or 0) / 1000, 1), "costo_usd": round(final.get("total_cost_usd") or 0, 3),
            "tokens_salida": uso.get("output_tokens"), "cifras": v["cifras"], "cifras_respaldadas": v["verificadas"],
            "nombra_a_nova": "nova" in respuesta.lower()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", default=None)
    ap.add_argument("--repeticiones", type=int, default=3)
    ap.add_argument("--paralelo", type=int, default=3)
    ap.add_argument("--salida", default=str(RAIZ / "evals" / "corridas" / "diagnostico"))
    a = ap.parse_args()
    claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or sys.exit("No encuentro el comando 'claude'.")
    tareas = [{"modelo": m, "repeticion": r, "llm": a.llm, "claude": claude, "carpeta": Path(a.salida) / m / f"r{r}"}
              for r in range(1, a.repeticiones + 1) for m in ("estrella", "copo")]
    with cf.ThreadPoolExecutor(a.paralelo) as pool:
        resultados = list(pool.map(correr, tareas))
    for r in resultados:
        print(r)
    resumen = {}
    for m in ("estrella", "copo"):
        rs = [r for r in resultados if r["modelo"] == m]
        resumen[m] = {k: round(sum(r[k] or 0 for r in rs) / len(rs), 1) for k in ("consultas_al_modelo", "llamadas_mcp", "rondas_de_verificador", "segundos", "costo_usd", "tokens_salida", "cifras", "cifras_respaldadas")}
        resumen[m]["nombra_a_nova"] = f"{sum(r['nombra_a_nova'] for r in rs)} de {len(rs)}"
    Path(a.salida, "resultados.json").write_text(json.dumps({"pregunta": PREGUNTA, "llm": a.llm, "resumen": resumen, "resultados": resultados}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
