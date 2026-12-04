"""Motor del modelo semántico: traduce "medidas + dimensiones + filtros" a SQL.

La regla de diseño de la demo vive acá: el LLM nunca escribe SQL ni hace cuentas.
Pide medidas (definidas una sola vez en modelo/*.yaml) y el motor arma los JOIN
siguiendo las relaciones del modelo, calcula, y devuelve el resultado junto con la
consulta exacta que lo generó.

La base se abre SIEMPRE en modo solo lectura.
"""
from __future__ import annotations

import calendar
import datetime as dt
import decimal
import re
from pathlib import Path

import duckdb
import yaml

OPERADORES = {"=": "=", "!=": "<>", ">": ">", ">=": ">=", "<": "<", "<=": "<="}
MAX_FILAS = 200


class ErrorDeModelo(ValueError):
    """Error que el agente puede corregir (columna inexistente, filtro mal armado, etc.)."""


def _literal(v) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return f"DATE '{v.isoformat()[:10]}'"
    return "'" + str(v).replace("'", "''") + "'"


def rango_de_periodo(periodo: str) -> tuple[dt.date, dt.date]:
    """'2026' | '2026-03' | '2026-T1' | '2026-03-09..2026-03-15' -> (desde, hasta)."""
    p = str(periodo).strip()
    try:
        if m := re.fullmatch(r"(\d{4})", p):
            a = int(m[1])
            return dt.date(a, 1, 1), dt.date(a, 12, 31)
        if m := re.fullmatch(r"(\d{4})-(\d{2})", p):
            a, mes = int(m[1]), int(m[2])
            return dt.date(a, mes, 1), dt.date(a, mes, calendar.monthrange(a, mes)[1])
        if m := re.fullmatch(r"(\d{4})-[TtQq]([1-4])", p):
            a, t = int(m[1]), int(m[2])
            return dt.date(a, 3 * t - 2, 1), dt.date(a, 3 * t, calendar.monthrange(a, 3 * t)[1])
        if m := re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s*\.\.\s*(\d{4}-\d{2}-\d{2})", p):
            d, h = dt.date.fromisoformat(m[1]), dt.date.fromisoformat(m[2])
            if d > h:
                raise ValueError
            return d, h
        if m := re.fullmatch(r"(\d{4}-\d{2}-\d{2})", p):
            d = dt.date.fromisoformat(m[1])
            return d, d
    except ValueError:
        pass
    raise ErrorDeModelo(f"Período inválido: {periodo!r}. Formatos: '2026', '2026-03', '2026-T1', '2026-03-09..2026-03-15'.")


class Modelo:
    def __init__(self, ruta_yaml: str | Path, ruta_db: str | Path):
        self.definicion = yaml.safe_load(Path(ruta_yaml).read_text(encoding="utf-8"))
        d = self.definicion
        self.nombre: str = d["nombre"]
        self.hechos: str = d["tabla_de_hechos"]
        self.columna_fecha: str = d["columna_fecha"]
        self.tablas: dict = d["tablas"]
        self.medidas: dict = d["medidas"]
        self.relaciones = []
        for r in d["relaciones"]:
            (dt_, dc), (at, ac) = r["de"].split("."), r["a"].split(".")
            self.relaciones.append({"id": r["de"], "de_tabla": dt_, "de_col": dc, "a_tabla": at, "a_col": ac, "activa": r.get("activa", True)})
        self.con = duckdb.connect(str(ruta_db), read_only=True)
        self._validar()

    # ------------------------------------------------------------ validación
    def _validar(self):
        reales = {}
        for tabla, columna in self.con.execute("SELECT table_name, column_name FROM information_schema.columns").fetchall():
            reales.setdefault(tabla, set()).add(columna)
        for t, info in self.tablas.items():
            if t not in reales:
                raise RuntimeError(f"El modelo declara la tabla {t} y no existe en la base")
            for c in info["columnas"]:
                if c not in reales[t]:
                    raise RuntimeError(f"El modelo declara {t}.{c} y no existe en la base")
        for r in self.relaciones:
            for t, c in ((r["de_tabla"], r["de_col"]), (r["a_tabla"], r["a_col"])):
                if c not in reales.get(t, ()):
                    raise RuntimeError(f"Relación inválida: {t}.{c} no existe")
        self._caminos([])  # falla si las relaciones activas son ambiguas
        self._col(self.columna_fecha)

    def _col(self, ref: str) -> tuple[str, str]:
        if not isinstance(ref, str) or ref.count(".") != 1:
            raise ErrorDeModelo(f"Columna inválida: {ref!r}. Usá el formato 'tabla.columna' tal como figura en obtener_esquema.")
        t, c = ref.split(".")
        if t not in self.tablas:
            raise ErrorDeModelo(f"La tabla '{t}' no existe en el modelo. Tablas: {', '.join(self.tablas)}.")
        if c not in self.tablas[t]["columnas"]:
            raise ErrorDeModelo(f"La columna '{c}' no existe en '{t}'. Columnas de {t}: {', '.join(self.tablas[t]['columnas'])}.")
        return t, c

    def _medida(self, nombre: str) -> dict:
        if nombre not in self.medidas:
            raise ErrorDeModelo(f"La medida '{nombre}' no existe. Medidas disponibles: {', '.join(self.medidas)}. No se pueden inventar medidas ni fórmulas.")
        return self.medidas[nombre]

    # ------------------------------------------------------------ relaciones
    def _caminos(self, usar_relacion: list[str]) -> dict:
        """Árbol de JOIN desde la tabla de hechos siguiendo las relaciones activas."""
        activas = {r["id"] for r in self.relaciones if r["activa"]}
        for rid in usar_relacion or []:
            r = next((x for x in self.relaciones if x["id"] == rid), None)
            if r is None:
                raise ErrorDeModelo(f"usar_relacion: no existe la relación '{rid}'. Relaciones: {', '.join(x['id'] for x in self.relaciones)}.")
            # igual que USERELATIONSHIP: activa esta y desactiva las que llegan a la misma tabla por otro lado
            activas -= {x["id"] for x in self.relaciones if x["a_tabla"] == r["a_tabla"]}
            activas.add(rid)
        padre, cola = {self.hechos: None}, [self.hechos]
        while cola:
            t = cola.pop(0)
            for r in self.relaciones:
                if r["id"] in activas and r["de_tabla"] == t:
                    if r["a_tabla"] in padre:
                        raise RuntimeError(f"Camino ambiguo hacia {r['a_tabla']}: dejá una sola relación activa")
                    padre[r["a_tabla"]] = r
                    cola.append(r["a_tabla"])
        return padre

    def _from(self, tablas: set[str], usar_relacion: list[str]) -> str:
        padre = self._caminos(usar_relacion)
        orden = list(padre)  # orden BFS: cada tabla aparece después de la que la une
        necesarias = set()
        for t in tablas:
            if t not in padre:
                inactivas = [r["id"] for r in self.relaciones if not r["activa"]]
                raise ErrorDeModelo(
                    f"No hay un camino de relaciones activas desde {self.hechos} hasta '{t}'."
                    + (f" Hay relaciones inactivas que se pueden activar con usar_relacion: {', '.join(inactivas)}." if inactivas else ""))
            while t != self.hechos:
                necesarias.add(t)
                t = padre[t]["de_tabla"]
        sql = self.hechos
        for t in orden:
            if t in necesarias:
                r = padre[t]
                sql += f"\n  JOIN {t} ON {r['de_tabla']}.{r['de_col']} = {t}.{r['a_col']}"
        return sql

    def _tablas_de_expresion(self, expresion: str) -> set[str]:
        return {t for t in re.findall(r"\b([a-z_]+)\.[a-z_]+\b", expresion) if t in self.tablas}

    # ------------------------------------------------------------ filtros
    def _where(self, filtros: list[dict] | None, periodo: str | None) -> tuple[list[str], set[str]]:
        condiciones, tablas = [], set()
        if periodo:
            d, h = rango_de_periodo(periodo)
            t, _ = self._col(self.columna_fecha)
            tablas.add(t)
            condiciones.append(f"{self.columna_fecha} BETWEEN {_literal(d)} AND {_literal(h)}")
        for f in filtros or []:
            # Una clave que no existe (por ejemplo "operador" en lugar de "op") se rechaza: si se ignorara,
            # el filtro se aplicaría con "=" y la consulta devolvería otra cosa sin avisar.
            if not isinstance(f, dict) or "columna" not in f or "valor" not in f or set(f) - {"columna", "op", "valor"}:
                raise ErrorDeModelo(f"Filtro inválido: {f!r}. Formato: {{\"columna\": \"tabla.columna\", \"op\": \"=\", \"valor\": ...}}.")
            t, c = self._col(f["columna"])
            tablas.add(t)
            op, v, ref = f.get("op", "="), f["valor"], f"{t}.{c}"
            if op in OPERADORES:
                if isinstance(v, (list, dict)):
                    raise ErrorDeModelo(f"El operador '{op}' lleva un único valor. Para listas usá 'en'.")
                condiciones.append(f"{ref} {OPERADORES[op]} {_literal(v)}")
            elif op in ("en", "no_en"):
                if not isinstance(v, list) or not v:
                    raise ErrorDeModelo(f"El operador '{op}' lleva una lista de valores.")
                condiciones.append(f"{ref} {'NOT IN' if op == 'no_en' else 'IN'} ({', '.join(_literal(x) for x in v)})")
            elif op == "entre":
                if not isinstance(v, list) or len(v) != 2:
                    raise ErrorDeModelo("El operador 'entre' lleva una lista [desde, hasta].")
                condiciones.append(f"{ref} BETWEEN {_literal(v[0])} AND {_literal(v[1])}")
            elif op == "contiene":
                condiciones.append(f"{ref} ILIKE {_literal('%' + str(v) + '%')}")
            else:
                raise ErrorDeModelo(f"Operador desconocido: {op!r}. Válidos: =, !=, >, >=, <, <=, en, no_en, entre, contiene.")
        return condiciones, tablas

    # ------------------------------------------------------------ ejecución
    def _ejecutar(self, sql: str) -> tuple[list[str], list[dict]]:
        try:
            cur = self.con.execute(sql)
        except duckdb.Error as e:
            raise ErrorDeModelo(f"La base rechazó la consulta: {e}") from e
        columnas = [c[0] for c in cur.description]
        filas = []
        for fila in cur.fetchall():
            limpio = []
            for v in fila:
                if isinstance(v, (decimal.Decimal, float)):
                    v = round(float(v), 2)
                elif isinstance(v, (dt.date, dt.datetime)):
                    v = v.isoformat()[:10]
                limpio.append(v)
            filas.append(dict(zip(columnas, limpio)))
        return columnas, filas

    def esquema(self) -> dict:
        d = self.definicion
        return {
            "modelo": d["nombre"], "descripcion": d["descripcion"], "tabla_de_hechos": self.hechos,
            "columna_fecha": self.columna_fecha, "datos_desde_hasta": d["datos_desde_hasta"],
            "tablas": {t: {"descripcion": i["descripcion"], "columnas": i["columnas"]} for t, i in self.tablas.items()},
            "relaciones": [{"de": r["id"], "a": f"{r['a_tabla']}.{r['a_col']}", "activa": r["activa"]} for r in self.relaciones],
            "medidas": {n: {k: m[k] for k in ("descripcion", "formato", "aditiva")} for n, m in self.medidas.items()},
        }

    def valores(self, columna: str, contiene: str | None = None, limite: int = 50) -> tuple[str, list]:
        t, c = self._col(columna)
        sql = f"SELECT DISTINCT {t}.{c} AS valor\nFROM {t}"
        if contiene:
            sql += f"\nWHERE CAST({t}.{c} AS VARCHAR) ILIKE {_literal('%' + contiene + '%')}"
        sql += f"\nORDER BY 1\nLIMIT {max(1, min(int(limite), MAX_FILAS))}"
        _, filas = self._ejecutar(sql)
        return sql, [f["valor"] for f in filas]

    def consultar(self, medidas, agrupar_por=None, filtros=None, periodo=None, ordenar_por=None,
                  descendente=True, limite=50, usar_relacion=None) -> tuple[str, list[str], list[dict]]:
        if not medidas:
            raise ErrorDeModelo("Indicá al menos una medida.")
        agrupar_por, usar_relacion = list(agrupar_por or []), list(usar_relacion or [])
        tablas, selects, alias_dim = set(), [], []
        for ref in agrupar_por:
            t, c = self._col(ref)
            tablas.add(t)
            alias = c if c not in alias_dim and agrupar_por.count(ref) == 1 and sum(1 for x in agrupar_por if x.split(".")[1] == c) == 1 else f"{t}_{c}"
            alias_dim.append(alias)
            selects.append(f"{t}.{c} AS {alias}")
        for m in medidas:
            exp = self._medida(m)["expresion"]
            tablas |= self._tablas_de_expresion(exp)
            selects.append(f"{exp} AS {m}")
        condiciones, t_filtros = self._where(filtros, periodo)
        tablas |= t_filtros
        sql = "SELECT " + ",\n       ".join(selects) + f"\nFROM {self._from(tablas, usar_relacion)}"
        if condiciones:
            sql += "\nWHERE " + "\n  AND ".join(condiciones)
        if alias_dim:
            sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(alias_dim)))
        orden = ordenar_por or (medidas[0] if alias_dim else None)
        if orden:
            validos = alias_dim + list(medidas)
            orden = str(orden).strip(" \"'`")
            orden = orden.split(".")[-1] if orden not in validos else orden
            if orden not in validos:
                raise ErrorDeModelo(f"ordenar_por debe ser una de: {', '.join(validos)}.")
            sql += f"\nORDER BY {orden} {'DESC' if descendente else 'ASC'} NULLS LAST"
        sql += f"\nLIMIT {max(1, min(int(limite), MAX_FILAS))}"
        columnas, filas = self._ejecutar(sql)
        return sql, columnas, filas

    def comparar_periodos(self, medida, periodo_base, periodo_actual, agrupar_por=None, filtros=None,
                          limite=20, usar_relacion=None) -> tuple[str, list[str], list[dict], dict]:
        m = self._medida(medida)
        agrupar_por, usar_relacion = list(agrupar_por or []), list(usar_relacion or [])
        (bd, bh), (ad, ah) = rango_de_periodo(periodo_base), rango_de_periodo(periodo_actual)
        tablas = self._tablas_de_expresion(m["expresion"]) | {self._col(self.columna_fecha)[0]}
        dims = []
        for ref in agrupar_por:
            t, c = self._col(ref)
            tablas.add(t)
            dims.append((f"{t}.{c}", c if sum(1 for x in agrupar_por if x.split(".")[1] == c) == 1 else f"{t}_{c}"))
        condiciones, t_filtros = self._where(filtros, None)
        tablas |= t_filtros
        desde = self._from(tablas, usar_relacion).replace("\n", "\n  ")
        extra = "".join(f"\n    AND {c}" for c in condiciones)

        def sub(d, h, con_dims=True):
            cols = "".join(f"{ref} AS {a}, " for ref, a in dims) if con_dims else ""
            s = f"SELECT {cols}{m['expresion']} AS v\n  FROM {desde}\n  WHERE {self.columna_fecha} BETWEEN {_literal(d)} AND {_literal(h)}{extra}"
            if con_dims and dims:
                s += "\n  GROUP BY " + ", ".join(str(i + 1) for i in range(len(dims)))
            return s

        sql = (f"WITH base AS (\n  {sub(bd, bh)}\n), actual AS (\n  {sub(ad, ah)}\n), total AS (\n"
               f"  SELECT (\n  {sub(ad, ah, False)}\n  ) - (\n  {sub(bd, bh, False)}\n  ) AS variacion_total\n)\nSELECT ")
        sql += "".join(f"COALESCE(actual.{a}, base.{a}) AS {a},\n       " for _, a in dims)
        var = "COALESCE(actual.v, 0) - COALESCE(base.v, 0)"
        sql += (f"base.v AS valor_base,\n       actual.v AS valor_actual,\n       {var} AS variacion,\n"
                f"       ({var}) / NULLIF(base.v, 0) * 100 AS variacion_pct")
        if m["aditiva"] and dims:
            sql += f",\n       ({var}) / NULLIF((SELECT variacion_total FROM total), 0) * 100 AS contribucion_pct"
        if dims:
            sql += "\nFROM base FULL OUTER JOIN actual ON " + " AND ".join(f"base.{a} IS NOT DISTINCT FROM actual.{a}" for _, a in dims)
            sql += f"\nORDER BY variacion ASC\nLIMIT {max(1, min(int(limite), MAX_FILAS))}"
        else:
            sql += "\nFROM base CROSS JOIN actual"
        columnas, filas = self._ejecutar(sql)

        # totales del período (misma medida, mismos filtros, sin agrupar)
        _, tot = self._ejecutar(f"SELECT b.v AS valor_base, a.v AS valor_actual, a.v - b.v AS variacion, (a.v - b.v) / NULLIF(b.v, 0) * 100 AS variacion_pct\n"
                                f"FROM (\n  {sub(bd, bh, False)}\n) b CROSS JOIN (\n  {sub(ad, ah, False)}\n) a")
        total = tot[0]
        total["dias_base"], total["dias_actual"] = (bh - bd).days + 1, (ah - ad).days + 1
        if m["aditiva"] and total["valor_base"] is not None and total["valor_actual"] is not None:
            pb, pa = total["valor_base"] / total["dias_base"], total["valor_actual"] / total["dias_actual"]
            total["promedio_diario_base"], total["promedio_diario_actual"] = round(pb, 2), round(pa, 2)
            total["variacion_promedio_diario_pct"] = round((pa - pb) / pb * 100, 2) if pb else None
        return sql, columnas, filas, total
