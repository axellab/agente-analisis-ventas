"""Genera los datos sintéticos de "Pampa Hogar" (empresa ficticia) y los guarda
dos veces, con exactamente las mismas ventas:

  datos/estrella.duckdb  -> modelo estrella  (1 tabla de hechos + 5 dimensiones)
  datos/copo.duckdb      -> modelo copo de nieve (dimensiones normalizadas, 16 tablas)

Es determinístico (semilla fija): siempre produce los mismos números.
Uso:  uv run python datos/generar_datos.py
"""
from __future__ import annotations

import datetime as dt
import math
import random
from pathlib import Path

import duckdb

AQUI = Path(__file__).resolve().parent
SEMILLA = 20260304
DESDE, HASTA = dt.date(2025, 1, 1), dt.date(2026, 6, 30)

# ---------------------------------------------------------------- geografía
REGIONES = ["AMBA", "Centro", "Cuyo", "NOA", "Patagonia", "Digital"]
PROVINCIAS = {  # provincia -> región
    "Ciudad Autónoma de Buenos Aires": "AMBA", "Buenos Aires": "AMBA",
    "Córdoba": "Centro", "Santa Fe": "Centro",
    "Mendoza": "Cuyo", "San Juan": "Cuyo",
    "Tucumán": "NOA", "Salta": "NOA",
    "Neuquén": "Patagonia", "Río Negro": "Patagonia",
    "(Digital)": "Digital",
}
CIUDADES = {  # ciudad -> (provincia, peso de clientes)
    "Buenos Aires": ("Ciudad Autónoma de Buenos Aires", 22), "Avellaneda": ("Buenos Aires", 7),
    "San Isidro": ("Buenos Aires", 7), "La Plata": ("Buenos Aires", 6),
    "Córdoba": ("Córdoba", 11), "Río Cuarto": ("Córdoba", 3),
    "Rosario": ("Santa Fe", 9), "Santa Fe": ("Santa Fe", 4),
    "Mendoza": ("Mendoza", 8), "San Rafael": ("Mendoza", 2), "San Juan": ("San Juan", 4),
    "San Miguel de Tucumán": ("Tucumán", 5), "Salta": ("Salta", 4),
    "Neuquén": ("Neuquén", 4), "San Carlos de Bariloche": ("Río Negro", 4),
    "(Digital)": ("(Digital)", 0),
}
SUCURSALES = [  # nombre, formato, ciudad, peso
    ("Palermo", "Local a la calle", "Buenos Aires", 10), ("Caballito", "Shopping", "Buenos Aires", 9),
    ("Avellaneda", "Outlet", "Avellaneda", 6), ("San Isidro", "Shopping", "San Isidro", 7),
    ("La Plata", "Local a la calle", "La Plata", 6),
    ("Córdoba Centro", "Local a la calle", "Córdoba", 8), ("Córdoba Shopping", "Shopping", "Córdoba", 6),
    ("Rosario Centro", "Local a la calle", "Rosario", 8), ("Santa Fe", "Local a la calle", "Santa Fe", 4),
    ("Mendoza Centro", "Local a la calle", "Mendoza", 7), ("Mendoza Shopping", "Shopping", "Mendoza", 4),
    ("San Juan", "Local a la calle", "San Juan", 4),
    ("Tucumán", "Local a la calle", "San Miguel de Tucumán", 5), ("Salta", "Shopping", "Salta", 4),
    ("Neuquén", "Local a la calle", "Neuquén", 4), ("Bariloche", "Local a la calle", "San Carlos de Bariloche", 4),
    ("Tienda Online", "Virtual", "(Digital)", 0), ("Marketplace", "Virtual", "(Digital)", 0),
]
CANALES = [("Tienda física", 0.62), ("Online", 0.28), ("Marketplace", 0.10)]
SEGMENTOS = [("Consumidor final", 0.82), ("Pyme", 0.14), ("Corporativo", 0.04)]

# ---------------------------------------------------------------- catálogo
PROVEEDORES = {  # marca -> proveedor
    "Nova": "Importadora del Plata", "Kiru": "Importadora del Plata",
    "Andes": "Andes Tech", "Yaguar": "Andes Tech",
    "Lumen": "Lumen Electrónica", "Quilla": "Lumen Electrónica",
    "Boreal": "Grupo Boreal", "Zonda": "Grupo Boreal",
    "Tero": "Distribuidora Tero", "Pampa Hogar": "Distribuidora Tero",
}
# categoría -> subcategoría -> (precio base, [(marca, peso de marca)], cantidad de modelos por marca)
CATALOGO = {
    "Celulares": {
        "Smartphones gama alta": (1_450_000, [("Nova", 6), ("Kiru", 2)], 3),
        "Smartphones gama media": (620_000, [("Nova", 5), ("Kiru", 4)], 3),
        "Accesorios para celular": (38_000, [("Nova", 3), ("Pampa Hogar", 3), ("Tero", 2)], 3),
    },
    "Computación": {
        "Notebooks": (1_250_000, [("Andes", 5), ("Yaguar", 3)], 3),
        "Monitores": (410_000, [("Andes", 4), ("Lumen", 2)], 2),
        "Periféricos": (62_000, [("Tero", 4), ("Yaguar", 3)], 3),
    },
    "TV y Audio": {
        "Smart TV": (980_000, [("Lumen", 5), ("Quilla", 4)], 3),
        "Parlantes y barras de sonido": (240_000, [("Lumen", 3), ("Quilla", 3)], 2),
        "Auriculares": (95_000, [("Nova", 3), ("Quilla", 3), ("Tero", 2)], 2),
    },
    "Electrodomésticos": {
        "Heladeras": (1_350_000, [("Boreal", 5), ("Zonda", 2)], 2),
        "Lavarropas": (990_000, [("Boreal", 4), ("Zonda", 2)], 2),
        "Pequeños electrodomésticos": (85_000, [("Tero", 4), ("Pampa Hogar", 4)], 3),
    },
    "Climatización": {
        "Aires acondicionados": (1_100_000, [("Boreal", 4), ("Zonda", 4)], 2),
        "Ventiladores": (78_000, [("Zonda", 3), ("Pampa Hogar", 3)], 2),
        "Calefactores": (120_000, [("Zonda", 4), ("Pampa Hogar", 2)], 2),
    },
}
PESO_SUBCATEGORIA = {
    "Smartphones gama alta": 7, "Smartphones gama media": 12, "Accesorios para celular": 14,
    "Notebooks": 7, "Monitores": 4, "Periféricos": 9, "Smart TV": 8, "Parlantes y barras de sonido": 4,
    "Auriculares": 8, "Heladeras": 4, "Lavarropas": 4, "Pequeños electrodomésticos": 11,
    "Aires acondicionados": 4, "Ventiladores": 4, "Calefactores": 4,
}
# estacionalidad por mes (1..12) de las subcategorías de clima
ESTACIONAL = {
    "Aires acondicionados": [2.2, 1.9, 1.0, 0.5, 0.3, 0.2, 0.2, 0.3, 0.6, 1.0, 1.7, 2.3],
    "Ventiladores": [2.3, 2.0, 1.0, 0.4, 0.2, 0.1, 0.1, 0.2, 0.5, 1.0, 1.8, 2.4],
    "Calefactores": [0.1, 0.1, 0.4, 1.0, 2.0, 2.6, 2.4, 1.6, 0.7, 0.3, 0.1, 0.1],
}
FACTOR_MES = [0.95, 0.93, 0.97, 0.97, 1.06, 1.00, 1.02, 0.98, 0.97, 1.00, 1.10, 1.32]  # demanda general
FACTOR_DIA = [0.90, 0.88, 0.92, 0.98, 1.12, 1.30, 0.95]  # lunes..domingo
TICKETS_POR_DIA = 172

# ------------------------------------------- lo que pasó en marzo de 2026 (la "historia" de la demo)
MARZO_26 = (dt.date(2026, 3, 1), dt.date(2026, 3, 31))
CAIDA_WEB = (dt.date(2026, 3, 9), dt.date(2026, 3, 15))       # el sitio propio casi no vendió
CIERRE_MENDOZA = (dt.date(2026, 3, 16), dt.date(2026, 3, 31))  # sucursal Mendoza Centro cerrada


def elegir(rng: random.Random, pares):
    r, acum = rng.random() * sum(p for _, p in pares), 0.0
    for valor, peso in pares:
        acum += peso
        if r <= acum:
            return valor
    return pares[-1][0]


def construir():
    rng = random.Random(SEMILLA)

    # --- productos
    productos = []  # (id, nombre, subcategoria, categoria, marca, proveedor, precio, costo, peso)
    for categoria, subs in CATALOGO.items():
        for sub, (precio_base, marcas, modelos) in subs.items():
            for marca, peso_marca in marcas:
                for m in range(1, modelos + 1):
                    precio = round(precio_base * rng.uniform(0.75, 1.3) / 1000) * 1000
                    costo = round(precio * rng.uniform(0.62, 0.8), 2)
                    peso = PESO_SUBCATEGORIA[sub] * peso_marca * rng.uniform(0.6, 1.4)
                    nombre = f"{marca} {sub.split()[0].rstrip('s')} {chr(64 + m)}{rng.randint(10, 99)}"
                    productos.append([len(productos) + 1, nombre, sub, categoria, marca, PROVEEDORES[marca], precio, costo, peso])

    # --- clientes
    ciudades_cli = [(c, p[1]) for c, p in CIUDADES.items() if p[1] > 0]
    clientes = []  # (id, nombre, segmento, ciudad)
    for i in range(1, 6001):
        clientes.append([i, f"Cliente {i:05d}", elegir(rng, SEGMENTOS), elegir(rng, ciudades_cli)])
    peso_cliente = {c[0]: (1.0 if c[2] == "Consumidor final" else 3.0 if c[2] == "Pyme" else 6.0) * rng.uniform(0.3, 1.7) for c in clientes}
    pares_clientes = [(c, peso_cliente[c[0]]) for c in clientes]
    acumulado, total = [], 0.0
    for _, p in pares_clientes:
        total += p
        acumulado.append(total)

    def cliente_al_azar():
        import bisect
        return clientes[bisect.bisect_left(acumulado, rng.random() * total)]

    suc_id = {s[0]: i + 1 for i, s in enumerate(SUCURSALES)}
    fisicas = [(s[0], s[3]) for s in SUCURSALES if s[1] != "Virtual"]
    por_ciudad, por_provincia = {}, {}
    for nombre, formato, ciudad, peso in SUCURSALES:
        if formato == "Virtual":
            continue
        por_ciudad.setdefault(ciudad, []).append((nombre, peso))
        por_provincia.setdefault(CIUDADES[ciudad][0], []).append((nombre, peso))
    canal_id = {c[0]: i + 1 for i, c in enumerate(CANALES)}

    # --- ventas
    ventas, detalle = [], []  # ventas: (venta_id, fecha, cliente_id, sucursal_id, canal_id)
    dia, n_dias = DESDE, (HASTA - DESDE).days
    while dia <= HASTA:
        tendencia = 1 + 0.05 * (dia - DESDE).days / 365
        esperado = TICKETS_POR_DIA * FACTOR_MES[dia.month - 1] * FACTOR_DIA[dia.weekday()] * tendencia
        n = max(0, round(rng.gauss(esperado, math.sqrt(esperado))))
        pesos_prod = []
        for p in productos:
            est = ESTACIONAL.get(p[2])
            pesos_prod.append((p, p[8] * (est[dia.month - 1] if est else 1.0)))
        for _ in range(n):
            canal = elegir(rng, CANALES)
            cli = cliente_al_azar()
            if canal == "Online":
                if CAIDA_WEB[0] <= dia <= CAIDA_WEB[1] and rng.random() > 0.22:
                    if rng.random() < 0.12:
                        canal = "Marketplace"  # algunos compraron por el marketplace
                    else:
                        continue
            if canal == "Online":
                sucursal = "Tienda Online"
            elif canal == "Marketplace":
                sucursal = "Marketplace"
            else:
                r = rng.random()
                if r < 0.80 and cli[3] in por_ciudad:
                    sucursal = elegir(rng, por_ciudad[cli[3]])
                elif r < 0.93 and CIUDADES[cli[3]][0] in por_provincia:
                    sucursal = elegir(rng, por_provincia[CIUDADES[cli[3]][0]])
                else:
                    sucursal = elegir(rng, fisicas)
                if sucursal == "Mendoza Centro" and CIERRE_MENDOZA[0] <= dia <= CIERRE_MENDOZA[1]:
                    if rng.random() < 0.3:
                        sucursal = "Mendoza Shopping"
                    else:
                        continue
            grande = cli[2] != "Consumidor final"
            lineas = []
            for _ in range(elegir(rng, [(1, 0.62), (2, 0.27), (3, 0.11)])):
                p = elegir(rng, pesos_prod)
                # faltante de celulares Nova durante todo marzo de 2026
                if p[4] == "Nova" and p[3] == "Celulares" and "Smartphones" in p[2] and MARZO_26[0] <= dia <= MARZO_26[1] and rng.random() < 0.62:
                    continue
                cantidad = elegir(rng, [(1, 0.5), (2, 0.25), (3, 0.15), (5, 0.1)]) if grande else elegir(rng, [(1, 0.9), (2, 0.1)])
                pct = elegir(rng, [(0, 0.55), (5, 0.2), (10, 0.15), (15, 0.07), (20, 0.03)])
                bruto = round(cantidad * p[6], 2)
                desc = round(bruto * pct / 100, 2)
                lineas.append([p[0], cantidad, p[6], bruto, desc, round(bruto - desc, 2), round(cantidad * p[7], 2)])
            if not lineas:
                continue
            vid = len(ventas) + 1
            ventas.append([vid, dia, cli[0], suc_id[sucursal], canal_id[canal]])
            for i, l in enumerate(lineas, 1):
                detalle.append([vid, i] + l)
        dia += dt.timedelta(days=1)
    return productos, clientes, ventas, detalle


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def calendario():
    filas, d = [], DESDE
    while d <= HASTA:
        filas.append([d, d.year, d.month, MESES[d.month - 1], f"{d.year}-{d.month:02d}", f"{d.year}-T{(d.month - 1) // 3 + 1}", DIAS[d.weekday()], d.weekday() >= 5])
        d += dt.timedelta(days=1)
    return filas


COLS_FECHA = "fecha DATE, anio INTEGER, mes INTEGER, nombre_mes VARCHAR, anio_mes VARCHAR, trimestre VARCHAR, dia_semana VARCHAR, es_fin_de_semana BOOLEAN"
COLS_MEDIDAS = "cantidad INTEGER, precio_unitario DECIMAL(14,2), importe_bruto DECIMAL(14,2), descuento DECIMAL(14,2), importe_neto DECIMAL(14,2), costo DECIMAL(14,2)"


def nueva_base(ruta: Path):
    if ruta.exists():
        ruta.unlink()
    return duckdb.connect(str(ruta))


def cargar(con, tabla, columnas, filas):
    con.execute(f"CREATE TABLE {tabla} ({columnas})")
    n = len(filas[0])
    con.executemany(f"INSERT INTO {tabla} VALUES ({','.join('?' * n)})", filas) if len(filas) < 5000 else _cargar_masivo(con, tabla, filas)


def _cargar_masivo(con, tabla, filas):
    import csv, tempfile, os
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(filas)
    try:
        con.execute(f"COPY {tabla} FROM '{f.name.replace(chr(92), '/')}' (FORMAT CSV, HEADER FALSE)")
    finally:
        os.unlink(f.name)


def escribir_estrella(ruta, productos, clientes, ventas, detalle):
    con = nueva_base(ruta)
    cargar(con, "dim_fecha", COLS_FECHA, calendario())
    cargar(con, "dim_producto", "producto_id INTEGER, producto VARCHAR, subcategoria VARCHAR, categoria VARCHAR, marca VARCHAR, proveedor VARCHAR, precio_lista DECIMAL(14,2)",
           [p[:7] for p in productos])
    cargar(con, "dim_cliente", "cliente_id INTEGER, cliente VARCHAR, segmento VARCHAR, ciudad_cliente VARCHAR, provincia_cliente VARCHAR, region_cliente VARCHAR",
           [[c[0], c[1], c[2], c[3], CIUDADES[c[3]][0], PROVINCIAS[CIUDADES[c[3]][0]]] for c in clientes])
    cargar(con, "dim_sucursal", "sucursal_id INTEGER, sucursal VARCHAR, formato VARCHAR, ciudad_sucursal VARCHAR, provincia_sucursal VARCHAR, region_sucursal VARCHAR",
           [[i + 1, s[0], s[1], s[2], CIUDADES[s[2]][0], PROVINCIAS[CIUDADES[s[2]][0]]] for i, s in enumerate(SUCURSALES)])
    cargar(con, "dim_canal", "canal_id INTEGER, canal VARCHAR", [[i + 1, c[0]] for i, c in enumerate(CANALES)])
    cab = {v[0]: v for v in ventas}
    cargar(con, "fct_ventas", f"venta_id INTEGER, linea INTEGER, fecha DATE, producto_id INTEGER, cliente_id INTEGER, sucursal_id INTEGER, canal_id INTEGER, {COLS_MEDIDAS}",
           [[d[0], d[1], cab[d[0]][1], d[2], cab[d[0]][2], cab[d[0]][3], cab[d[0]][4]] + d[3:] for d in detalle])
    con.close()


def escribir_copo(ruta, productos, clientes, ventas, detalle):
    con = nueva_base(ruta)
    ident = lambda valores: {v: i + 1 for i, v in enumerate(valores)}
    reg, prov, ciu = ident(REGIONES), ident(PROVINCIAS), ident(CIUDADES)
    seg, fmt = ident([s[0] for s in SEGMENTOS]), ident(sorted({s[1] for s in SUCURSALES}))
    cat = ident(CATALOGO)
    sub = ident([s for subs in CATALOGO.values() for s in subs])
    cat_de_sub = {s: c for c, subs in CATALOGO.items() for s in subs}
    provd, marca = ident(sorted(set(PROVEEDORES.values()))), ident(PROVEEDORES)
    cargar(con, "calendario", COLS_FECHA, calendario())
    cargar(con, "regiones", "region_id INTEGER, nombre VARCHAR", [[i, n] for n, i in reg.items()])
    cargar(con, "provincias", "provincia_id INTEGER, nombre VARCHAR, region_id INTEGER", [[i, n, reg[PROVINCIAS[n]]] for n, i in prov.items()])
    cargar(con, "ciudades", "ciudad_id INTEGER, nombre VARCHAR, provincia_id INTEGER", [[i, n, prov[CIUDADES[n][0]]] for n, i in ciu.items()])
    cargar(con, "segmentos", "segmento_id INTEGER, nombre VARCHAR", [[i, n] for n, i in seg.items()])
    cargar(con, "clientes", "cliente_id INTEGER, nombre VARCHAR, segmento_id INTEGER, ciudad_id INTEGER", [[c[0], c[1], seg[c[2]], ciu[c[3]]] for c in clientes])
    cargar(con, "formatos", "formato_id INTEGER, nombre VARCHAR", [[i, n] for n, i in fmt.items()])
    cargar(con, "sucursales", "sucursal_id INTEGER, nombre VARCHAR, formato_id INTEGER, ciudad_id INTEGER", [[i + 1, s[0], fmt[s[1]], ciu[s[2]]] for i, s in enumerate(SUCURSALES)])
    cargar(con, "canales", "canal_id INTEGER, nombre VARCHAR", [[i + 1, c[0]] for i, c in enumerate(CANALES)])
    cargar(con, "categorias", "categoria_id INTEGER, nombre VARCHAR", [[i, n] for n, i in cat.items()])
    cargar(con, "subcategorias", "subcategoria_id INTEGER, nombre VARCHAR, categoria_id INTEGER", [[i, n, cat[cat_de_sub[n]]] for n, i in sub.items()])
    cargar(con, "proveedores", "proveedor_id INTEGER, nombre VARCHAR", [[i, n] for n, i in provd.items()])
    cargar(con, "marcas", "marca_id INTEGER, nombre VARCHAR, proveedor_id INTEGER", [[i, n, provd[PROVEEDORES[n]]] for n, i in marca.items()])
    cargar(con, "productos", "producto_id INTEGER, nombre VARCHAR, subcategoria_id INTEGER, marca_id INTEGER, precio_lista DECIMAL(14,2)", [[p[0], p[1], sub[p[2]], marca[p[4]], p[6]] for p in productos])
    cargar(con, "ventas", "venta_id INTEGER, fecha DATE, cliente_id INTEGER, sucursal_id INTEGER, canal_id INTEGER", ventas)
    cargar(con, "ventas_detalle", f"venta_id INTEGER, linea INTEGER, producto_id INTEGER, {COLS_MEDIDAS}", detalle)
    con.close()


if __name__ == "__main__":
    productos, clientes, ventas, detalle = construir()
    escribir_estrella(AQUI / "estrella.duckdb", productos, clientes, ventas, detalle)
    escribir_copo(AQUI / "copo.duckdb", productos, clientes, ventas, detalle)
    print(f"Listo: {len(ventas):,} tickets, {len(detalle):,} líneas, {len(productos)} productos, {len(clientes):,} clientes.")
    print(f"  {AQUI / 'estrella.duckdb'}\n  {AQUI / 'copo.duckdb'}")
