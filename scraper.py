"""
Scraper con Playwright para sitios inmobiliarios CABA.
Simula navegador real para evitar bloqueos.
"""

import time
import re
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from parametros import ParametrosBusqueda


_TIPO_URL_ARGENPROP = {
    "departamento": "departamento",
    "casa":         "casa",
    "ph":           "ph",
}
_TIPO_URL_ZONAPROP = {
    "departamento": "departamentos",
    "casa":         "casas",
    "ph":           "ph",
}


def _barrio_excluido(texto: str, barrios: list) -> bool:
    t = texto.lower()
    return any(b in t for b in barrios)


def scrape_argenprop(pagina: int = 1, params: ParametrosBusqueda = None) -> dict:
    """Scrape Argenprop con navegador real."""
    if params is None:
        params = ParametrosBusqueda()

    tipo = _TIPO_URL_ARGENPROP.get(params.tipo_propiedad, "departamento")
    url = (
        f"https://www.argenprop.com/{tipo}-venta-capital-federal"
        f"?dormitorios={params.dormitorios_min}"
        f"&preciomax={params.precio_max_usd}&moneda=dolares"
        f"&superficietotalmin={params.superficie_min}&pagina={pagina}"
    )

    propiedades = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-AR",
            viewport={"width": 1280, "height": 800}
        )
        page = ctx.new_page()

        try:
            print(f"   Cargando Argenprop p{pagina}...")
            page.goto(url, wait_until="networkidle", timeout=30000)
            time.sleep(2)

            page.wait_for_selector(".listing__item", timeout=15000)
            cards = page.query_selector_all(".listing__item")
            print(f"   Cards: {len(cards)}")

            for card in cards:
                try:
                    titulo_el = card.query_selector("h2, h3, [class*='title']")
                    titulo = titulo_el.inner_text().strip() if titulo_el else "Sin título"

                    precio_el = card.query_selector("[class*='price'], [class*='precio'], [class*='valor']")
                    precio_raw = precio_el.inner_text().strip() if precio_el else "N/D"

                    nums = re.findall(r'[\d]+', precio_raw.replace(".", "").replace(",", ""))
                    precio_num = int(nums[0]) if nums else 0
                    moneda = "USD" if any(x in precio_raw for x in ("USD", "U$S", "u$s")) else "$"

                    barrio_el = card.query_selector(
                        "[class*='location'], [class*='barrio'], [class*='address'], [class*='ubicacion']"
                    )
                    barrio = barrio_el.inner_text().strip() if barrio_el else "N/D"

                    spans = card.query_selector_all(".card__main-features li span")
                    feats = [s.inner_text().strip() for s in spans]

                    superficie  = "N/D"
                    dormitorios = -1
                    for ft in feats:
                        ft_l = ft.lower()
                        if any(k in ft_l for k in ("m²", "m2", "cubie", "tot.")):
                            superficie = ft
                        if "monoam" in ft_l:
                            dormitorios = 0
                        m = re.search(r'(\d+)\s*dorm', ft_l)
                        if m:
                            dormitorios = int(m.group(1))
                        if dormitorios < 0:
                            m = re.search(r'(\d+)\s*amb', ft_l)
                            if m:
                                dormitorios = max(0, int(m.group(1)) - 1)

                    link_el = card.query_selector("a[href]")
                    href = link_el.get_attribute("href") if link_el else ""
                    url_prop = ("https://www.argenprop.com" + href) if href and href.startswith("/") else href

                    if precio_num == 0:
                        continue
                    if moneda == "USD" and precio_num > params.precio_max_usd:
                        continue
                    if _barrio_excluido(barrio, params.barrios_excluidos) or _barrio_excluido(titulo, params.barrios_excluidos):
                        continue
                    if dormitorios >= 0 and dormitorios < params.dormitorios_min:
                        continue
                    m_sup = re.search(r'(\d+)', superficie) if superficie != "N/D" else None
                    if m_sup and int(m_sup.group(1)) < params.superficie_min:
                        continue

                    propiedades.append({
                        "titulo":      titulo,
                        "precio":      precio_raw,
                        "precio_num":  precio_num,
                        "moneda":      moneda,
                        "barrio":      barrio,
                        "superficie":  superficie,
                        "dormitorios": str(dormitorios) if dormitorios >= 0 else "N/D",
                        "url":         url_prop,
                        "fuente":      "Argenprop",
                    })

                except Exception:
                    continue

        except PlaywrightTimeout:
            print(f"   Timeout Argenprop p{pagina}")
        except Exception as e:
            print(f"   Error Argenprop: {e}")
        finally:
            browser.close()

    return {"fuente": "Argenprop", "pagina": pagina, "total": len(propiedades), "propiedades": propiedades}


def scrape_zonaprop(pagina: int = 1, params: ParametrosBusqueda = None) -> dict:
    """Scrape Zonaprop con navegador real."""
    if params is None:
        params = ParametrosBusqueda()

    tipo = _TIPO_URL_ZONAPROP.get(params.tipo_propiedad, "departamentos")
    sufijo = f"-pagina-{pagina}" if pagina > 1 else ""
    # El filtro de dormitorios en la URL de Zonaprop no funciona en su servidor.
    # Solo usamos el filtro de precio en la URL; el resto se filtra en el cliente.
    url = (
        f"https://www.zonaprop.com.ar/{tipo}-venta-capital-federal"
        f"-menos-{params.precio_max_usd}-dolares{sufijo}.html"
    )

    propiedades = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-AR",
            viewport={"width": 1280, "height": 800}
        )
        page = ctx.new_page()

        try:
            print(f"   Cargando Zonaprop p{pagina}...")
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            time.sleep(2)

            cards = page.query_selector_all(".postingCardLayout-module__posting-card-layout")
            print(f"   Cards: {len(cards)}")

            for card in cards:
                try:
                    titulo_el = card.query_selector("[class*='posting-title'], [class*='postingTitle'], h2, h3")
                    titulo = titulo_el.inner_text().strip() if titulo_el else "Sin título"

                    precio_el = card.query_selector(".postingPrices-module__price, [class*='price-container']")
                    precio_raw = precio_el.inner_text().strip() if precio_el else "N/D"

                    nums = re.findall(r'\d+', precio_raw.replace(".", "").replace(",", ""))
                    precio_num = int(nums[0]) if nums else 0
                    moneda = "USD" if any(x in precio_raw for x in ("USD", "U$S")) else "$"

                    barrio_el = card.query_selector(
                        ".postingLocations-module__location-text, "
                        "[class*='location-text'], [class*='location-block']"
                    )
                    barrio = barrio_el.inner_text().strip() if barrio_el else "N/D"

                    spans = card.query_selector_all("span[class*='posting-main-features-span']")
                    feats = [s.inner_text().strip() for s in spans if s.inner_text().strip()]

                    superficie  = "N/D"
                    dormitorios = 0
                    for ft in feats:
                        ft_l = ft.lower()
                        if any(k in ft_l for k in ("m²", "m2")):
                            superficie = ft
                        m = re.search(r'(\d+)\s*dorm', ft_l)
                        if m:
                            dormitorios = int(m.group(1))
                        if dormitorios == 0:
                            m = re.search(r'(\d+)\s*amb', ft_l)
                            if m:
                                dormitorios = max(0, int(m.group(1)) - 1)

                    link_el = card.query_selector("a[href]")
                    href = link_el.get_attribute("href") if link_el else ""
                    url_p = ("https://www.zonaprop.com.ar" + href) if href and href.startswith("/") else href or ""

                    if precio_num == 0:
                        continue
                    if _barrio_excluido(barrio, params.barrios_excluidos) or _barrio_excluido(titulo, params.barrios_excluidos):
                        continue
                    if moneda == "USD" and precio_num > params.precio_max_usd:
                        continue
                    if dormitorios > 0 and dormitorios < params.dormitorios_min:
                        continue
                    m_sup = re.search(r'(\d+)', superficie) if superficie != "N/D" else None
                    if m_sup and int(m_sup.group(1)) < params.superficie_min:
                        continue

                    propiedades.append({
                        "titulo":      titulo,
                        "precio":      precio_raw,
                        "precio_num":  precio_num,
                        "moneda":      moneda,
                        "barrio":      barrio,
                        "superficie":  superficie,
                        "dormitorios": str(dormitorios) if dormitorios > 0 else "N/D",
                        "url":         url_p,
                        "fuente":      "Zonaprop",
                    })

                except Exception:
                    continue

        except PlaywrightTimeout:
            print(f"   Timeout Zonaprop p{pagina}")
        except Exception as e:
            print(f"   Error Zonaprop: {e}")
        finally:
            browser.close()

    return {"fuente": "Zonaprop", "pagina": pagina, "total": len(propiedades), "propiedades": propiedades}
