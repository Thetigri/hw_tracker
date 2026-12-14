# 🖥️ Radar de Precios de Hardware PC (Bot de Telegram + Web Scraping)

Sistema autónomo en Python para monitorizar precios y disponibilidad de componentes de ordenador (GPUs, SSDs, RAM, etc.) en tiendas españolas (**Coolmod**, **Neobyte** y **PcComponentes**). 

El proyecto combina extracción web resistente a bloqueos, persistencia histórica en SQLite, análisis estadístico con Pandas, visualización de tendencias con Matplotlib y control remoto mediante un Bot de Telegram con ejecución periódica en segundo plano.

---

## ✨ Características Principales

* **Scraping Multi-etapa y Anti-bloqueo:** Navegación *headless* con Playwright y `playwright-stealth`, bloqueo de recursos innecesarios (imágenes/fuentes) para mayor velocidad, soporte de proxy con *fallback* automático a conexión directa y extracción en 3 niveles (selectores CSS específicos $\rightarrow$ metadatos OpenGraph/Schema.org $\rightarrow$ datos estructurados JSON-LD).
* **Base de Datos Relacional (SQLite):** Registro persistente de productos vigilados (`watchlist`) e histórico temporal de precios y stock (`historial_precios`).
* **Analítica de Datos (Pandas):**
  * Cálculo automático de ratio **€/GB** para almacenamiento y memoria RAM.
  * Detección de mínimos históricos y bajadas significativas ($\ge 5\%$) respecto a la media.
* **Gráficas de Evolución (Matplotlib):** Generación bajo demanda de gráficos temporales con líneas de referencia para la media y el mínimo histórico.
* **Bot de Telegram y Autonomía (`JobQueue`):** Interfaz conversacional completa y rastreo programado cada 4 horas con alertas proactivas solo cuando se detectan ofertas.

---

## 📂 Estructura del Proyecto

```text
hw_manager/
├── scpaper.py          # Motor de scraping con Playwright, stealth y fallback de proxy
├── analytics.py        # Gestión de SQLite, cálculos estadísticos con Pandas y gráficas Matplotlib
├── telegram_bot.py     # Bot de Telegram, comandos de usuario y planificador autónomo
├── .env.example        # Plantilla de variables de entorno
├── .gitignore          # Exclusión de credenciales (.env), bases de datos (.db) e imágenes (.png)
└── README.md           # Documentación del proyecto
