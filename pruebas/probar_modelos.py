"""Comprueba que los dos modelos (estrella y copo) calculan exactamente lo mismo, y que el set de
evaluación se puede responder con las herramientas del servidor. No usa el LLM.

    uv run python pruebas/probar_modelos.py
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servidor_mcp"))
from motor import ErrorDeModelo, Modelo  # noqa: E402

e = Modelo(RAIZ / "modelo" / "estrella.yaml", RAIZ / "datos" / "estrella.duckdb")
c = Modelo(RAIZ / "modelo" / "copo.yaml", RAIZ / "datos" / "copo.duckdb")
medidas = list(e.medidas)
assert medidas == list(c.medidas), "los dos modelos deben tener las mismas medidas"

PARES = [  # (dimensión en estrella, dimensión en copo, relación inactiva a usar en copo)
    (None, None, []),
    ("dim_fecha.anio_mes", "calendario.anio_mes", []),
    ("dim_producto.categoria", "categorias.nombre", []),
    ("dim_producto.subcategoria", "subcategorias.nombre", []),
    ("dim_producto.marca", "marcas.nombre", []),
    ("dim_producto.proveedor", "proveedores.nombre", []),
    ("dim_canal.canal", "canales.nombre", []),
    ("dim_cliente.segmento", "segmentos.nombre", []),
    ("dim_sucursal.sucursal", "sucursales.nombre", []),
    ("dim_sucursal.formato", "formatos.nombre", []),
    ("dim_sucursal.region_sucursal", "regiones.nombre", []),
    ("dim_sucursal.provincia_sucursal", "provincias.nombre", []),
    ("dim_cliente.region_cliente", "regiones.nombre", ["clientes.ciudad_id"]),
    ("dim_cliente.provincia_cliente", "provincias.nombre", ["clientes.ciudad_id"]),
    ("dim_cliente.ciudad_cliente", "ciudades.nombre", ["clientes.ciudad_id"]),
]
n = 0
for de, dc, rel in PARES:
    for periodo in (None, "2026-03", "2025"):
        fe = e.consultar(medidas, [de] if de else [], periodo=periodo, limite=200)[2]
        fc = c.consultar(medidas, [dc] if dc else [], periodo=periodo, limite=200, usar_relacion=rel)[2]
        clave = lambda filas: sorted(tuple(f.values()) for f in filas)
        assert clave(fe) == clave(fc), f"difieren: {de} vs {dc} ({periodo})"
        n += len(fe)
    if de:
        te = e.comparar_periodos("ventas_netas", "2026-02", "2026-03", [de], limite=200)
        tc = c.comparar_periodos("ventas_netas", "2026-02", "2026-03", [dc], limite=200, usar_relacion=rel)
        assert sorted(tuple(f.values()) for f in te[2]) == sorted(tuple(f.values()) for f in tc[2]) and te[3] == tc[3], f"difiere la comparación: {de}"
print(f"Estrella y copo coinciden: {len(PARES)} dimensiones x {len(medidas)} medidas x 3 períodos ({n} filas comparadas).")

# el modelo rechaza lo que no existe, en lugar de adivinar
for malo in (dict(medidas=["ventas"]), dict(medidas=["ventas_netas"], agrupar_por=["dim_producto.color"]),
             dict(medidas=["ventas_netas"], filtros=[{"columna": "dim_canal.canal", "op": "parecido", "valor": "x"}]),
             dict(medidas=["ventas_netas"], filtros=[{"columna": "dim_canal.canal", "operador": "!=", "valor": "Online"}])):
    try:
        e.consultar(**malo)
        raise AssertionError(f"debió rechazar {malo}")
    except ErrorDeModelo:
        pass
# la base está abierta en solo lectura
try:
    e.con.execute("DELETE FROM fct_ventas")
    raise AssertionError("la base aceptó una escritura")
except Exception as ex:
    assert "read-only" in str(ex).lower(), ex
print("El modelo rechaza medidas, columnas y operadores inexistentes, y la base no acepta escrituras.")
