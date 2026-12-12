import os
import sys
import sqlite3
from datetime import datetime, timedelta
import random
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # Necesario para generar gráficas en segundo plano sin ventana gráfica
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# Blindaje de rutas: todo se lee y guarda en la misma carpeta donde está este archivo .py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

DB_NAME = os.path.join(BASE_DIR, "hardware.db")
DEFAULT_CHART_PATH = os.path.join(BASE_DIR, "evolucion.png")

from scpaper import detectar_selectores


def init_db():
    """Crea las tablas SQLite si no existen."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Tabla 1: Lista de productos que el usuario quiere vigilar
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS watchlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            categoria TEXT NOT NULL,
            capacidad_gb REAL DEFAULT 0,
            url TEXT NOT NULL UNIQUE,
            tienda TEXT NOT NULL
        )
    """)

    # Tabla 2: Histórico temporal de precios
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS historial_precios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            producto_id INTEGER NOT NULL,
            fecha TEXT NOT NULL,
            precio REAL NOT NULL,
            precio_gb REAL,
            en_stock INTEGER NOT NULL,
            FOREIGN KEY (producto_id) REFERENCES watchlist(id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    conn.close()


# --- GESTIÓN DE PRODUCTOS (WATCHLIST) ---

def agregar_producto(nombre: str, categoria: str, capacidad_gb: float, url: str) -> tuple[bool, str]:
    tienda, _ = detectar_selectores(url)
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO watchlist (nombre, categoria, capacidad_gb, url, tienda) VALUES (?, ?, ?, ?, ?)",
            (nombre.strip(), categoria.upper().strip(), capacidad_gb, url.strip(), tienda)
        )
        conn.commit()
        prod_id = cursor.lastrowid
        return True, f"✅ Producto #{prod_id} añadido ({nombre} en {tienda})."
    except sqlite3.IntegrityError:
        return False, "⚠️ Esa URL ya está registrada en tu lista de seguimiento."
    finally:
        conn.close()


def listar_productos() -> list[dict]:
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM watchlist ORDER BY id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def borrar_producto(prod_id: int) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM watchlist WHERE id = ?", (prod_id,))
    cambios = cursor.rowcount
    conn.commit()
    conn.close()
    return cambios > 0


# --- REGISTRO Y ANÁLISIS DE DATOS (PANDAS) ---

def guardar_lectura(producto_id: int, precio: float, en_stock: bool, capacidad_gb: float = 0, fecha_custom: str = None) -> dict:
    """Guarda el precio en SQLite y analiza si es una oferta respecto al histórico."""
    fecha = fecha_custom or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    precio_gb = round(precio / capacidad_gb, 3) if capacidad_gb and capacidad_gb > 0 else None

    conn = sqlite3.connect(DB_NAME)
    df_hist = pd.read_sql_query(
        "SELECT precio FROM historial_precios WHERE producto_id = ?",
        conn, params=(producto_id,)
    )

    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO historial_precios (producto_id, fecha, precio, precio_gb, en_stock) VALUES (?, ?, ?, ?, ?)",
        (producto_id, fecha, precio, precio_gb, int(en_stock))
    )
    conn.commit()
    conn.close()

    analisis = {
        "precio_actual": precio,
        "precio_gb": precio_gb,
        "es_chollo": False,
        "mensaje_alerta": ""
    }

    if not df_hist.empty:
        media = df_hist["precio"].mean()
        minimo = df_hist["precio"].min()
        variacion_pct = ((precio - media) / media) * 100

        analisis["media"] = round(media, 2)
        analisis["minimo"] = round(minimo, 2)
        analisis["variacion_pct"] = round(variacion_pct, 1)

        if precio < minimo:
            analisis["es_chollo"] = True
            analisis["mensaje_alerta"] = f"🔥 ¡MÍNIMO HISTÓRICO! ({precio}€ vs anterior mín. {minimo:.2f}€)"
        elif variacion_pct <= -5.0:
            analisis["es_chollo"] = True
            analisis["mensaje_alerta"] = f"📉 ¡BAJADA DEL {abs(variacion_pct):.1f}% respecto a la media ({media:.2f}€)!"

    return analisis


def generar_grafica(producto_id: int, ruta_salida: str = DEFAULT_CHART_PATH) -> tuple[bool, str]:
    """Genera una gráfica de evolución de precios con Pandas y Matplotlib."""
    conn = sqlite3.connect(DB_NAME)
    prod = conn.execute("SELECT * FROM watchlist WHERE id = ?", (producto_id,)).fetchone()
    if not prod:
        conn.close()
        return False, "❌ No existe ningún producto con ese ID."

    nombre_prod, tienda = prod[1], prod[5]
    df = pd.read_sql_query(
        "SELECT fecha, precio FROM historial_precios WHERE producto_id = ? ORDER BY fecha ASC",
        conn, params=(producto_id,)
    )
    conn.close()

    if len(df) < 2:
        return False, "⚠️ Hacen falta al menos 2 registros históricos para dibujar una gráfica. Ejecuta /scan varias veces o usa /demo."

    df["fecha"] = pd.to_datetime(df["fecha"])
    media = df["precio"].mean()
    minimo = df["precio"].min()

    plt.figure(figsize=(9, 4.5))
    plt.plot(df["fecha"], df["precio"], marker="o", linewidth=2.2, color="#2563eb", label="Precio (€)")
    plt.axhline(media, color="#f59e0b", linestyle="--", linewidth=1.5, label=f"Media histórica ({media:.2f} €)")
    plt.axhline(minimo, color="#10b981", linestyle=":", linewidth=1.5, label=f"Mínimo ({minimo:.2f} €)")

    plt.title(f"Evolución de Precio: {nombre_prod} ({tienda})", fontsize=12, fontweight="bold")
    plt.ylabel("Precio (€)")
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.legend()
    plt.gca().xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %H:%M"))
    plt.xticks(rotation=25)
    plt.tight_layout()
    plt.savefig(ruta_salida, dpi=150)
    plt.close()

    return True, ruta_salida


def simular_historico_demo(producto_id: int, precio_base: float, capacidad_gb: float = 0, dias: int = 10):
    """Rellena datos históricos simulados de los últimos días para poder probar gráficas y medias hoy mismo."""
    ahora = datetime.now()
    for i in range(dias, 0, -1):
        fecha_sim = (ahora - timedelta(days=i)).strftime("%Y-%m-%d %H:%M:%S")
        factor = random.uniform(0.96, 1.07)
        precio_sim = round(precio_base * factor, 2)
        guardar_lectura(producto_id, precio_sim, True, capacidad_gb, fecha_custom=fecha_sim)


# --- BLOQUE DE PRUEBA DE LA FASE 2 ---
if __name__ == "__main__":
    init_db()
    agregar_producto("MSI RTX 5060 Ti Ventus 2X", "GPU", 0, "https://www.coolmod.com/msi-geforce-rtx-5060-ti-ventus-2x-oc-plus-8gb-gddr7-dlss4/")
    agregar_producto("PNY RTX 5060 Ti OC Dual", "GPU", 0, "https://www.neobyte.es/pny-geforce-rtx-5060-ti-oc-dual-fan-8gb-gddr7-dlss4-tarjeta-grafica-28567.html")
    agregar_producto("Inno3D RTX 5060 Ti Twin X2", "GPU", 0, "https://www.pccomponentes.com/tarjeta-grafica-inno3d-geforce-rtx-5060-ti-twin-x2-oc-8gb-gddr7-reflex-2-rtx-ai-dlss4")

    simular_historico_demo(3, precio_base=625.0, dias=10)
    resultado_analisis = guardar_lectura(3, precio=599.99, en_stock=True)
    print("📊 Resultado del análisis Pandas:", resultado_analisis)

    ok, ruta = generar_grafica(3)
    print("📈 Gráfica generada:", ok, "en ->", ruta)
