"""Trazabilidad: registro de consultas y verificación determinística de cifras.

Solo usa la biblioteca estándar, así lo pueden importar los hooks sin instalar nada.

Contrato: en una respuesta, toda cifra lleva la cita de la consulta que la generó,
por ejemplo  "$ 5.148,2 M [Q-0003]".  Este módulo extrae las cifras de un texto y
comprueba que cada una exista, con ese valor, en el resultado de la consulta citada.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def dir_registro() -> Path:
    d = Path(os.environ.get("REGISTRO_DIR") or RAIZ / "registro")
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ registro
def registrar(herramienta: str, parametros: dict, sql: str, columnas: list, filas: list, extra: dict | None = None) -> str:
    """Guarda la consulta y su resultado. Devuelve el identificador (Q-0001, Q-0002...)."""
    ruta = dir_registro() / "consultas.jsonl"
    n = 0
    if ruta.exists():
        with ruta.open(encoding="utf-8") as f:
            n = sum(1 for _ in f)
    cid = f"Q-{n + 1:04d}"
    registro = {"consulta_id": cid, "cuando": dt.datetime.now().isoformat(timespec="seconds"), "modelo": os.environ.get("MODELO", "estrella"),
                "herramienta": herramienta, "parametros": parametros, "sql": sql, "columnas": columnas, "filas": filas}
    if extra:
        registro.update(extra)
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    return cid


def leer_consultas() -> dict[str, dict]:
    ruta = dir_registro() / "consultas.jsonl"
    if not ruta.exists():
        return {}
    with ruta.open(encoding="utf-8") as f:
        return {r["consulta_id"]: r for r in map(json.loads, filter(str.strip, f))}


def anotar(archivo: str, dato: dict) -> None:
    dato = {"cuando": dt.datetime.now().isoformat(timespec="seconds"), **dato}
    with (dir_registro() / archivo).open("a", encoding="utf-8") as f:
        f.write(json.dumps(dato, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ cifras
CITA = re.compile(r"\[\s*(Q-\d{4,}(?:\s*[,;y]\s*Q-\d{4,})*)\s*\]")
_NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+,\d+|\d+"
_ESCALA = r"mil\s+millones|millones|millón|MM|M|mil|K"
CIFRA = re.compile(
    rf"(?P<moneda>(?:US)?\$\s?)?(?P<signo>[-−–+])?\s?(?P<num>{_NUM})(?:\s?(?P<escala>{_ESCALA})\b)?(?:\s?(?P<pct>%|pp\b|puntos\s+porcentuales))?"
)
ESCALAS = {"mil millones": 1e9, "millones": 1e6, "millón": 1e6, "mm": 1e9, "m": 1e6, "mil": 1e3, "k": 1e3}


def _numero(txt: str) -> tuple[float, int]:
    """'1.234,5' (formato argentino) -> (1234.5, 1 decimal)."""
    entero, _, dec = txt.partition(",")
    return float(entero.replace(".", "") + ("." + dec if dec else "")), len(dec)


def extraer_cifras(texto: str, todas: bool = False) -> list[dict]:
    """Cifras que exigen cita: importes ($), porcentajes y números con separador de miles o coma decimal.

    No cuentan: años, días, enteros sueltos ("3 causas"), ni lo que esté dentro de bloques de código.
    Con todas=True también devuelve los enteros sueltos (lo usan los evals).
    """
    texto = re.sub(r"```.*?```", "", texto, flags=re.S)
    cifras = []
    for n_linea, linea in enumerate(texto.splitlines(), 1):
        limpia = re.sub(r"`[^`]*`", lambda m: " " * len(m.group()), linea)
        citas = [(m.start(), re.findall(r"Q-\d{4,}", m.group())) for m in CITA.finditer(limpia)]
        sin_citas = CITA.sub(lambda m: " " * len(m.group()), limpia)
        sin_citas = re.sub(r"\d{4}-\d{2}(?:-\d{2})?|\bQ-\d+", lambda m: " " * len(m.group()), sin_citas)  # fechas ISO
        for m in CIFRA.finditer(sin_citas):
            num = m.group("num")
            formateado = "." in num or "," in num
            if not (todas or m.group("moneda") or m.group("pct") or m.group("escala") or formateado):
                continue  # entero suelto: no es una cifra de negocio
            inicio = min(m.start(g) for g in ("moneda", "signo", "num") if m.group(g))
            if inicio > 0 and (sin_citas[inicio - 1].isalnum() or sin_citas[inicio - 1] in "_/"):
                continue  # parte de un código o identificador
            valor, decimales = _numero(num)
            escala = ESCALAS.get(re.sub(r"\s+", " ", (m.group("escala") or "")).lower(), 1) if m.group("escala") else 1
            if (m.group("escala") or "") in ("M", "MM", "K"):
                escala = {"M": 1e6, "MM": 1e9, "K": 1e3}[m.group("escala")]
            cita = next((ids for pos, ids in citas if pos >= m.end()), None)
            cifras.append({"texto": sin_citas[inicio:m.end()].strip(), "linea": n_linea, "valor": valor * escala,
                           "tolerancia": 0.5 * 10 ** (-decimales) * escala * 1.0001 + 1e-9, "citas": cita or []})
    return cifras


def _celdas(consulta: dict):
    """Cada número del resultado, con la fila y la columna donde está."""
    for fila in consulta.get("filas") or []:
        etiqueta = {k: v for k, v in fila.items() if not isinstance(v, (int, float)) or isinstance(v, bool)}
        for columna, v in fila.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                yield float(v), {"consulta": consulta["consulta_id"], "fila": etiqueta or "(única)", "columna": columna}
    for columna, v in (consulta.get("total") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            yield float(v), {"consulta": consulta["consulta_id"], "fila": "(total)", "columna": columna}


def verificar_texto(texto: str, consultas: dict[str, dict] | None = None) -> dict:
    """Comprueba cada cifra del texto contra el resultado de la consulta que cita."""
    consultas = leer_consultas() if consultas is None else consultas
    detalle, ok, citadas = [], 0, {}
    for c in extraer_cifras(texto):
        item = {"cifra": c["texto"], "linea": c["linea"], "citas": c["citas"]}
        if not c["citas"]:
            item |= {"estado": "SIN_CITA", "motivo": "la cifra no tiene una cita [Q-n] después, en la misma línea"}
        elif faltan := [i for i in c["citas"] if i not in consultas]:
            item |= {"estado": "CITA_INEXISTENTE", "motivo": f"no existe la consulta {', '.join(faltan)} en el registro"}
        else:
            for i in c["citas"]:
                citadas[i] = {"herramienta": consultas[i]["herramienta"], "parametros": consultas[i]["parametros"]}
            donde = [etq for i in c["citas"] for x, etq in _celdas(consultas[i]) if abs(abs(x) - abs(c["valor"])) <= c["tolerancia"]]
            if donde:
                item |= {"estado": "OK", "coincide_con": donde[:3]}
            else:
                item |= {"estado": "NO_COINCIDE", "motivo": f"ese valor no aparece en el resultado de {', '.join(c['citas'])}"}
        ok += item["estado"] == "OK"
        detalle.append(item)
    return {"cifras": len(detalle), "verificadas": ok, "aprobado": ok == len(detalle), "detalle": detalle, "consultas_citadas": citadas}
