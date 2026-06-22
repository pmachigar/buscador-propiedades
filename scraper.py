"""
Scraper con Playwright para sitios inmobiliarios CABA.
Simula navegador real para evitar bloqueos.
"""

import json
import time
import re
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


BARRIOS_EXCLUIDOS = [
    "villa lugano", "villa soldati", "villa riachuelo",
    "liniers", "barracas", "la boca", "constitucion",
    "constitución", "flores", "floresta"
]


def _barrio_excluido(texto: str) -> bool:
    t = texto.lower()
    return any(b in t for b in BARRIOS_EXCLUIDOS)


def scrape_argenprop(pagina: int = 1) -> dict:
    """Scrape Argenprop con navegador real."""
    url = (
        f"https://www.argenprop.com/departamento-venta-capital-federal"
        f"?dormitorios=3&preciomax=80000&moneda=dolares"
        f"&superficietotalmin=80&pagina={pagina}"
    )

    propiedades = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-AR",
            viewport={"width": 1280, "height": 800}
        )
        page = context.new_page()

        try:
            print(f"   🌐 Cargando Argenprop página {pagina}...")
            page.goto(url, wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Esperar que carguen las cards
            page.wait_for_selector(
                ".listing__item, [class*='listing-card'], .card-container",
                timeout=15000
            )

            # Extraer todas las propiedades visibles
            cards = page.query_selector_all(
                ".listing__item, [class*='listing-card'], .card-container"
            )

            print(f"   📦 Cards encontradas: {len(cards)}")

            for card in cards:
                try:
                    # Título
                    titulo_el = card.query_selector(
                        "h2, h3, [class*='title'], [class*='nombre']"
                    )
                    titulo = titulo_el.inner_text().strip() if titulo_el else "Sin título"

                    # Precio
                    precio_el = card.query_selector(
                        "[class*='price'], [class*='precio'], [class*='valor']"
                    )
                    precio_raw = precio_el.inner_text().strip() if precio_el else "N/D"

                    # Extraer número del precio
                    nums = re.findall(r'[\d.,]+', precio_raw.replace(".", "").replace(",", ""))
                    precio_num = int(nums[0]) if nums else 0
                    moneda = "USD" if "USD" in precio_raw or "U$S" in precio_raw or "u$s" in precio_raw.lower() else "$"

                    # Barrio / ubicación
                    barrio_el = card.query_selector(
                        "[class*='location'], [class*='barrio'], [class*='address'], "
                        "[class*='ubicacion'], [class*='zona']"
                    )
                    barrio = barrio_el.inner_text().strip() if barrio_el else "N/D"

                    # Superficie
                    sup_el = card.query_selector(
                        "[class*='surface'], [class*='superficie'], [class*='m2'], "
                        "[class*='metros']"
                    )
                    superficie = sup_el.inner_text().strip() if sup_el else "N/D"

                    # Dormitorios
                    dorm_el = card.query_selector(
                        "[class*='room'], [class*='dormitorio'], [class*='ambiente']"
                    )
                    dormitorios = dorm_el.inner_text().strip() if dorm_el else "N/D"

                    # URL
                    link_el = card.query_selector("a[href]")
                    href = link_el.get_attribute("href") if link_el else ""
                    url_prop = (
                        "https://www.argenprop.com" + href
                        if href and href.startswith("/")
                        else href
                    )

                    # Filtros básicos
                    if precio_num > 0 and precio_num > 80000 and moneda == "USD":
                        continue
                    if _barrio_excluido(barrio) or _barrio_excluido(titulo):
                        continue

                    propiedades.append({
                        "titulo":      titulo,
                        "precio":      precio_raw,
                        "precio_num":  precio_num,
                        "moneda":      moneda,
                        "barrio":      barrio,
                        "superficie":  superficie,
                        "dormitorios": dormitorios,
                        "url":         url_prop,
                        "fuente":      "Argenprop"
                    })

                except Exception:
                    continue

        except PlaywrightTimeout:
            print(f"   ⏱️  Timeout en página {pagina}")
        except Exception as e:
            print(f"   ❌ Error: {e}")
        finally:
            browser.close()

    return {
        "fuente":      "Argenprop",
        "pagina":      pagina,
        "total":       len(propiedades),
        "propiedades": propiedades
    }


def scrape_zonaprop(pagina: int = 1) -> dict:
    """Scrape Zonaprop con navegador real."""
    sufijo = f"-pagina-{pagina}" if pagina > 1 else ""
    url = (
        f"https://www.zonaprop.com.ar/departamentos-venta-capital-federal"
        f"-3-dormitorios-menos-80000-dolar{sufijo}.html"
    )

    propiedades = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-AR",
            viewport={"width": 1280, "height": 800}
        )
        page = context.new_page()

        try:
            print(f"   🌐 Cargando Zonaprop página {pagina}...")
            # domcontentloaded evita el timeout por analytics infinitos
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            time.sleep(2)

            cards = page.query_selector_all(
                ".postingCardLayout-module__posting-card-layout, "
                ".postingsList-module__card-container"
            )
            print(f"   📦 Cards Zonaprop: {len(cards)}")

            for card in cards:
                try:
                    # Título
                    titulo_el = card.query_selector(
                        "[class*='posting-title'], [class*='postingTitle'], h2, h3"
                    )
                    titulo = titulo_el.inner_text().strip() if titulo_el else "Sin título"

                    # Precio
                    precio_el = card.query_selector(
                        ".postingPrices-module__price, [class*='price-container']"
                    )
                    precio_raw = precio_el.inner_text().strip() if precio_el else "N/D"

                    # Extraer número del precio
                    nums = re.findall(r'\d+', precio_raw.replace(".", "").replace(",", ""))
                    precio_num = int(nums[0]) if nums else 0
                    moneda = "USD" if "USD" in precio_raw or "U$S" in precio_raw else "$"

                    # Barrio
                    barrio_el = card.query_selector(
                        ".postingLocations-module__location-text, "
                        "[class*='location-text'], [class*='location-block']"
                    )
                    barrio = barrio_el.inner_text().strip() if barrio_el else "N/D"

                    # Superficie y ambientes
                    features = card.query_selector_all("[class*='mainFeatures'], [class*='feature']")
                    superficie = "N/D"
                    for f in features:
                        texto = f.inner_text().strip()
                        if "m²" in texto or "m2" in texto:
                            superficie = texto
                            break

                    # URL
                    link_el = card.query_selector("a[href]")
                    href    = link_el.get_attribute("href") if link_el else ""
                    url_p   = (
                        "https://www.zonaprop.com.ar" + href
                        if href and href.startswith("/")
                        else href or ""
                    )

                    # Filtrar barrios excluidos
                    if _barrio_excluido(barrio) or _barrio_excluido(titulo):
                        continue

                    # Filtrar por precio si es USD
                    if moneda == "USD" and 0 < precio_num > 80000:
                        continue

                    propiedades.append({
                        "titulo":      titulo,
                        "precio":      precio_raw,
                        "precio_num":  precio_num,
                        "moneda":      moneda,
                        "barrio":      barrio,
                        "superficie":  superficie,
                        "dormitorios": "3",
                        "url":         url_p,
                        "fuente":      "Zonaprop"
                    })

                except Exception:
                    continue

        except PlaywrightTimeout:
            print(f"   ⏱️  Timeout Zonaprop página {pagina}")
        except Exception as e:
            print(f"   ❌ Error Zonaprop: {e}")
        finally:
            browser.close()

    return {
        "fuente":      "Zonaprop",
        "pagina":      pagina,
        "total":       len(propiedades),
        "propiedades": propiedades
    }
