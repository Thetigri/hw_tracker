import re
from playwright.sync_api import sync_playwright
from playwright_stealth import stealth_sync

# Lista de proxies de prueba (puedes poner un proxy HTTP gratuito real aquí si quieres probarlo,
# si falla o está caído, el sistema hará fallback automático a tu IP directa)
PROXIES_PRUEBA = [
    "http://185.199.229.156:7492",  # Proxy de ejemplo (probablemente caído -> probará el fallback)
]

def limpiar_precio(texto_precio: str) -> float:
    """Convierte '1.249,90 €' o '159,95€' en un número float limpio (1249.90)."""
    if not texto_precio:
        return 0.0
    # Quitamos puntos de miles y cambiamos la coma decimal por punto
    limpio = texto_precio.replace(".", "").replace(",", ".")
    # Buscamos el primer número decimal con regex
    match = re.search(r"\d+(\.\d+)?", limpio)
    return float(match.group()) if match else 0.0

def detectar_selectores(url: str):
    """Devuelve la tienda y los selectores CSS de precio según la URL."""
    url_lower = url.lower()
    if "coolmod.com" in url_lower:
        return "Coolmod", ["#normal-price", ".product-price", "[itemprop='price']"]
    elif "neobyte.es" in url_lower:
        return "Neobyte", [".current-price-value", ".product-price", "[itemprop='price']"]
    elif "pccomponentes.com" in url_lower:
        return "PcComponentes", ["#pdp-price-current-integer", "[data-e2e='price-current']", ".precioMain"]
    else:
        return "Desconocida", ["[itemprop='price']", ".price"]

def extraer_producto(url: str, usar_proxy: bool = True) -> dict:
    tienda, selectores = detectar_selectores(url)
    print(f"\n🔍 Analizando [{tienda}]: {url}")

    # Configuramos los intentos: primero con proxy (si está activo), luego directo (None)
    intentos = (PROXIES_PRUEBA + [None]) if usar_proxy else [None]

    with sync_playwright() as p:
        for proxy_actual in intentos:
            config_proxy = {"server": proxy_actual} if proxy_actual else None
            modo = f"Proxy ({proxy_actual})" if proxy_actual else "Conexión Directa (Fallback)"
            print(f"   -> Intentando vía: {modo}...")

            browser = None
            try:
                browser = p.chromium.launch(headless=True, proxy=config_proxy)
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    viewport={"width": 1366, "height": 768},
                    locale="es-ES"
                )
                page = context.new_page()
                
                # Aplicamos modo Stealth para evadir detección antibot (clave para PcComponentes)
                stealth_sync(page)

                # Optimizamos velocidad bloqueando imágenes y fuentes innecesarias
                page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2}", lambda route: route.abort())

                # Timeout corto (8s) si usamos proxy para no perder tiempo si está muerto
                timeout_ms = 8000 if proxy_actual else 20000
                page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                page.wait_for_timeout(2500)  # Pequeña pausa para que cargue el JS del precio

                # Probamos los selectores de esa tienda hasta encontrar el precio
                precio_num = 0.0
                for selector in selectores:
                    elemento = page.locator(selector).first
                    if elemento.count() > 0:
                        texto = elemento.inner_text()
                        precio_num = limpiar_precio(texto)
                        if precio_num > 0:
                            break

                # Comprobamos si hay botón de compra o texto de stock
                contenido_html = page.content().lower()
                sin_stock = any(palabra in contenido_html for palabra in ["sin stock", "agotado", "no disponible"])

                browser.close()

                if precio_num > 0:
                    return {
                        "exito": True,
                        "tienda": tienda,
                        "precio": precio_num,
                        "en_stock": not sin_stock,
                        "metodo": modo
                    }
                else:
                    print(f"   ⚠️ Página cargada pero no se encontró el selector de precio (posible bloqueo/captcha).")

            except Exception as e:
                print(f"   ❌ Fallo en {modo}: {str(e).splitlines()[0]}")
                if browser:
                    browser.close()

    return {"exito": False, "tienda": tienda, "precio": 0.0, "en_stock": False, "metodo": "Fallido"}

# --- BLOQUE DE PRUEBA ---
if __name__ == "__main__":
    # Pega aquí 3 URLs reales de productos (1 de Coolmod, 1 de Neobyte y 1 de PcComponentes)
    urls_test = [
        "https://www.coolmod.com/samsung-990-pro-2tb-nvme-pcie-4-0-disco-duro-m-2/",
        "https://www.neobyte.es/disco-duro-ssd-samsung-990-pro-2tb-nvme-m2-15195.html",
        "https://www.pccomponentes.com/samsung-990-pro-2tb-ssd-pcie-40-nvme-m2"
    ]

    for link in urls_test:
        resultado = extraer_producto(link, usar_proxy=True)
        print(f"   ✅ RESULTADO: {resultado}")
