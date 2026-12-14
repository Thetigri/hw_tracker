import os
import sys
import asyncio
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Ruta exacta de la carpeta donde está este archivo
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

# Carga el .env desde la misma carpeta del script y limpia espacios o comillas accidentales
ENV_PATH = os.path.join(BASE_DIR, ".env")
load_dotenv(dotenv_path=ENV_PATH, override=True)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip().strip('"').strip("'")
if not TELEGRAM_TOKEN or ":" not in TELEGRAM_TOKEN:
    raise ValueError(
        f"Token inválido o no encontrado en {ENV_PATH}. "
        "Asegúrate de que el archivo se llama exactamente '.env' y contiene: TELEGRAM_TOKEN=tu_token"
    )

# Importación de tus módulos locales (verifica que coincidan con el nombre real de tus archivos .py)
from scpaper import extraer_producto
from analytics import (
    init_db,
    agregar_producto,
    listar_productos,
    borrar_producto,
    guardar_lectura,
    generar_grafica,
    simular_historico_demo
)

# Rastreo autónomo cada 4 horas (14400 segundos)
INTERVALO_AUTO_SEGUNDOS = 14400


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    mensaje = (
        "🤖 *Radar de Hardware PC Activo*\n\n"
        "Comandos disponibles:\n"
        "➕ `/add Nombre | Categoria | GB | URL`\n"
        "   _Ej. SSD:_ `/add Samsung 990 2TB | SSD | 2000 | https://...`\n"
        "   _Ej. GPU:_ `/add RTX 5060 Ti | GPU | 0 | https://...`\n"
        "📋 `/lista` — Ver productos vigilados\n"
        "🗑️ `/borrar ID` — Eliminar un producto\n"
        "🔍 `/scan` — Escanear precios ahora mismo\n"
        "📈 `/grafica ID` — Ver evolución histórica de precios\n"
        "🧪 `/demo ID` — Simular 10 días de histórico"
    )
    await update.message.reply_text(mensaje, parse_mode="Markdown")


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    texto_completo = " ".join(context.args)

    if "|" not in texto_completo:
        await update.message.reply_text(
            "⚠️ Formato incorrecto. Separa los campos con `|`:\n"
            "`/add Nombre | Categoria | GB | URL`",
            parse_mode="Markdown"
        )
        return

    partes = [p.strip() for p in texto_completo.split("|")]
    if len(partes) != 4:
        await update.message.reply_text("⚠️ Debes indicar 4 datos: `Nombre | Categoria | GB | URL`", parse_mode="Markdown")
        return

    nombre, categoria, gb_str, url = partes
    try:
        capacidad_gb = float(gb_str)
    except ValueError:
        await update.message.reply_text("⚠️ El campo `GB` debe ser un número (pon `0` si es una gráfica).")
        return

    ok, msg = agregar_producto(nombre, categoria, capacidad_gb, url)
    await update.message.reply_text(msg)


async def cmd_lista(update: Update, context: ContextTypes.DEFAULT_TYPE):
    productos = listar_productos()
    if not productos:
        await update.message.reply_text("📭 Tu lista está vacía. Usa `/add` para añadir un producto.", parse_mode="Markdown")
        return

    lineas = ["📋 *Productos en seguimiento:*\n"]
    for p in productos:
        gb_info = f" ({int(p['capacidad_gb'])} GB)" if p["capacidad_gb"] > 0 else ""
        lineas.append(f"• *ID #{p['id']}* — {p['nombre']}{gb_info} [{p['tienda']}]")

    await update.message.reply_text("\n".join(lineas), parse_mode="Markdown")


async def cmd_borrar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("⚠️ Indica el ID a borrar. Ejemplo: `/borrar 1`", parse_mode="Markdown")
        return
    try:
        prod_id = int(context.args[0])
        if borrar_producto(prod_id):
            await update.message.reply_text(f"🗑️ Producto #{prod_id} eliminado.")
        else:
            await update.message.reply_text("❌ No encontré ningún producto con ese ID.")
    except ValueError:
        await update.message.reply_text("⚠️ El ID debe ser un número entero.")


async def ejecutar_escaneo_completo(solo_alertas: bool = False) -> str:
    productos = listar_productos()
    if not productos:
        return "📭 No hay productos registrados para escanear."

    resumen = ["📊 *Informe de Precios Actualizado:*\n"]
    alertas_encontradas = []

    for p in productos:
        datos = await asyncio.to_thread(extraer_producto, p["url"], True)

        if datos["exito"]:
            analisis = guardar_lectura(
                producto_id=p["id"],
                precio=datos["precio"],
                en_stock=datos["en_stock"],
                capacidad_gb=p["capacidad_gb"]
            )
            estado_stock = "✅ En stock" if datos["en_stock"] else "❌ Agotado"
            ratio_str = f" | `{analisis['precio_gb']} €/GB`" if analisis["precio_gb"] else ""

            linea = (
                f"🔹 *#{p['id']} {p['nombre']}* ({p['tienda']})\n"
                f"   💶 *{datos['precio']:.2f} €*{ratio_str} — {estado_stock}\n"
            )
            if analisis["es_chollo"]:
                linea += f"   🚨 {analisis['mensaje_alerta']}\n"
                alertas_encontradas.append(linea)

            resumen.append(linea)
        else:
            resumen.append(f"⚠️ *#{p['id']} {p['nombre']}* ({p['tienda']}): Error al extraer precio.\n")

    if solo_alertas:
        if alertas_encontradas:
            return "🚨 *¡ALERTA AUTÓNOMA DE CHOLLOS DETECTADA!* 🚨\n\n" + "\n".join(alertas_encontradas)
        return ""

    return "\n".join(resumen)


async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    await update.message.reply_text("⏳ Iniciando navegador headless y analizando tiendas... (tardará unos segundos)")
    informe = await ejecutar_escaneo_completo(solo_alertas=False)
    await update.message.reply_text(informe, parse_mode="Markdown")


async def cmd_grafica(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("⚠️ Indica el ID del producto. Ejemplo: `/grafica 1`", parse_mode="Markdown")
        return
    try:
        prod_id = int(context.args[0])
        ok, resultado = generar_grafica(prod_id)
        if ok:
            with open(resultado, "rb") as foto:
                await update.message.reply_photo(photo=foto, caption=f"📈 Evolución histórica del producto #{prod_id}")
        else:
            await update.message.reply_text(resultado)
    except ValueError:
        await update.message.reply_text("⚠️ El ID debe ser un número entero.")


async def cmd_demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("⚠️ Indica el ID del producto. Ejemplo: `/demo 1`", parse_mode="Markdown")
        return
    try:
        prod_id = int(context.args[0])
        productos = [p for p in listar_productos() if p["id"] == prod_id]
        if not productos:
            await update.message.reply_text("❌ No existe ese ID.")
            return
        p = productos[0]
        simular_historico_demo(prod_id, precio_base=610.0, capacidad_gb=p["capacidad_gb"], dias=10)
        await update.message.reply_text(
            f"🧪 Se han generado 10 días de histórico simulado para *#{prod_id} {p['nombre']}*. Prueba ahora `/grafica {prod_id}`.",
            parse_mode="Markdown"
        )
    except ValueError:
        await update.message.reply_text("⚠️ El ID debe ser un número.")


async def tarea_autonoma_periodica(context: ContextTypes.DEFAULT_TYPE):
    chat_id = context.application.bot_data.get("chat_id")
    if not chat_id:
        return

    print("🤖 Ejecutando rastreo autónomo programado...")
    mensaje_alerta = await ejecutar_escaneo_completo(solo_alertas=True)
    if mensaje_alerta:
        await context.bot.send_message(chat_id=chat_id, text=mensaje_alerta, parse_mode="Markdown")


def main():
    init_db()
    print("🚀 Arrancando Bot de Telegram y Planificador Autónomo...")

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("lista", cmd_lista))
    app.add_handler(CommandHandler("borrar", cmd_borrar))
    app.add_handler(CommandHandler("scan", cmd_scan))
    app.add_handler(CommandHandler("grafica", cmd_grafica))
    app.add_handler(CommandHandler("demo", cmd_demo))

    app.job_queue.run_repeating(tarea_autonoma_periodica, interval=INTERVALO_AUTO_SEGUNDOS, first=60)

    print("✅ Bot conectado. Abre Telegram y envíale /start")
    app.run_polling()


if __name__ == "__main__":
    main()
    