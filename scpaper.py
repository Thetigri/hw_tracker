import re
from playwright.sync_api import sync_playwright

# Compatibilidad con versiones nuevas (v2.0+) y antiguas de playwright-stealth
try:
    from playwright_stealth import Stealth
    USAR_NUEVO_STEALTH = True
except ImportError:
    from playwright_stealth import stealth_sync
    USAR_NUEVO_STEALTH = False

# Lista de proxies de prueba (si fallan, hace fallback automático a tu IP directa)
PROXIES_PRUEBA = [
    "http://185.199.229.156:7492",
]

def limpiar_precio(texto_precio: str) -> float:
    """Convierte '1.249,90 €' o '599.99' en un float limpio."""
    if not texto_precio:
        return 0.0
    texto_precio = str(texto_precio).strip()
    # Si tiene coma y punto (ej. 1.249,90), quitamos punto de miles y cambiamos coma
    if "," in texto_precio and "." in texto_precio:
        limpio = texto_precio.replace(".", "").replace(",", ".")
    elif "," in texto_precio:
        limpio = texto_precio.replace(",", ".")
    else:
        limpio = texto_precio

    match = re.search(r"\d+(\.\d+)?", limpio)
    return float(match.group()) if match else 0.0

def detectar_selectores(url: str):
    """Devuelve el nombre de la tienda y sus selectores CSS de precio."""
    url_lower = url.lower()
    if "coolmod.com" in url_lower:
        return "Coolmod", [
            ".price-box .price",
            "[data-price-type='finalPrice']",
            ".product-info-price .price",
            ".final-price",
            "#normal-price",
            "[itemprop='price']"
        ]
    elif "neobyte.es" in url_lower:
        return "Neobyte", [
            ".current-price-value",
            ".product-price",
            "[itemprop='price']"
        ]
    elif "pccomponentes.com" in url_lower:
        return "PcComponentes", [
            "#pdp-price-current-integer",
            "[data-e2e='price-current']",
            ".precioMain"
        ]
    else:
        return "Otra Tienda", ["[itemprop='price']", ".price"]

def extraer_producto(url: str, usar_proxy: bool = True) -> dict:
    tienda, selectores = detectar_selectores(url)
    print(f"\n🔍 Analizando [{tienda}]: {url}")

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

                if USAR_NUEVO_STEALTH:
                    Stealth().apply_stealth_sync(page)
                else:
                    stealth_sync(page)

                # Bloqueamos imágenes y fuentes para acelerar la carga
                page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2}", lambda route: route.abort())

                timeout_ms = 8000 if proxy_actual else 20000
                page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                page.wait_for_timeout(2500)

                # 1. Intento principal: Selectores CSS específicos de la tienda
                precio_num = 0.0
                for selector in selectores:
                    elemento = page.locator(selector).first
                    if elemento.count() > 0:
                        texto = elemento.inner_text()
                        precio_num = limpiar_precio(texto)
                        if precio_num > 0:
                            break

                # 2. Plan B: Meta tags de OpenGraph / Schema.org
                if precio_num == 0.0:
                    meta_precio = page.locator("meta[property='product:price:amount'], meta[itemprop='price']").first
                    if meta_precio.count() > 0:
                        precio_num = limpiar_precio(meta_precio.get_attribute("content") or "")

                # 3. Plan C: Datos estructurados JSON-LD embebidos para Google Shopping
                if precio_num == 0.0:
                    match_json = re.search(r'"price"\s*:\s*"?(\d+(?:\.\d+)?)"?', page.content())
                    if match_json:
                        precio_num = float(match_json.group(1))

                # Comprobación precisa de stock buscando el botón principal de compra
                boton_compra = page.locator(
                    "button:has-text('Añadir'), button:has-text('Comprar'), #add-to-cart, .add-to-cart"
                ).first
                en_stock = boton_compra.count() > 0

                browser.close()

                if precio_num > 0:
                    return {
                        "exito": True,
                        "tienda": tienda,
                        "precio": precio_num,
                        "en_stock": en_stock,
                        "metodo": modo
                    }
                else:
                    print(f"   ⚠️ Página cargada pero no se encontró el precio.")

            except Exception as e:
                print(f"   ❌ Fallo en {modo}: {str(e).splitlines()[0]}")
                if browser:
                    browser.close()

    return {"exito": False, "tienda": tienda, "precio": 0.0, "en_stock": False, "metodo": "Fallido"}

# --- BLOQUE DE PRUEBA ---
if __name__ == "__main__":
    urls_test = [
        "https://www.coolmod.com/msi-geforce-rtx-5060-ti-ventus-2x-oc-plus-8gb-gddr7-dlss4/",
        "https://www.neobyte.es/pny-geforce-rtx-5060-ti-oc-dual-fan-8gb-gddr7-dlss4-tarjeta-grafica-28567.html",
        "https://www.pccomponentes.com/tarjeta-grafica-inno3d-geforce-rtx-5060-ti-twin-x2-oc-8gb-gddr7-reflex-2-rtx-ai-dlss4"
    ]

    # Ponemos usar_proxy=False para esta verificación rápida de selectores
    for link in urls_test:
        resultado = extraer_producto(link, usar_proxy=False)
        print(f"   ✅ RESULTADO: {resultado}")