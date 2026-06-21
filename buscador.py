"""
Agente buscador de propiedades en CABA
Criterios:
  - 3 dormitorios
  - >= 80 m²
  - <= USD 80.000
  - Excluye barrios problemáticos
  - Fuentes: Argenprop, Zonaprop (vía scraping)
"""

import os
import json
import time
import requests
import anthropic
from bs4 import BeautifulSoup

# ── Configuración ─────────────────────────────────────────────────────────────

BARRIOS_EXCLUIDOS = [
    "villa lugano", "villa soldati", "villa riachuelo",
    "liniers", "barracas", "la boca", "constitucion",
    "flores", "floresta"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

# ── Tools (funciones que el agente puede usar) ────────────────────────────────

def buscar_en_argenprop(pagina: int = 1) -> dict:
    """Busca departamentos en Argenprop con los filtros requeridos."""
    url = (
        f"https://www.argenprop.com/departamento-venta-capital-federal"
        f"?dormitorios=3&preciomax=80000&moneda=dolares"
        f"&superficietotalmin=80&pagina={pagina}"
    )
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        propiedades = []
        cards = soup.select(".listing__item, .card, [class*='listing-card']")

        # Intentar extracción de datos JSON embebido
        scripts = soup.find_all("script", type="application/ld+json")
        for script in scripts:
            try:
                data = json.loads(script.string)
                if isinstance(data, list):
                    for item in data:
                        if item.get("@type") in ["Residence", "Apartment", "RealEstateListing"]:
                            propiedades.append({
                                "titulo": item.get("name", "Sin título"),
                                "precio": item.get("offers", {}).get("price", "N/D"),
                                "moneda": item.get("offers", {}).get("priceCurrency", "USD"),
                                "direccion": item.get("address", {}).get("streetAddress", "N/D"),
                                "barrio": item.get("address", {}).get("addressLocality", "N/D"),
                                "superficie": "N/D",
                                "url": item.get("url", ""),
                                "fuente": "Argenprop"
                            })
            except Exception:
                continue

        # Si no hay JSON-LD, parsear HTML
        if not propiedades:
            for card in cards[:20]:
                try:
                    titulo = card.select_one("[class*='title'], h2, h3")
                    precio = card.select_one("[class*='price'], [class*='precio']")
                    barrio = card.select_one("[class*='location'], [class*='barrio'], [class*='address']")
                    superficie = card.select_one("[class*='surface'], [class*='superficie']")
                    link = card.select_one("a[href]")

                    propiedades.append({
                        "titulo": titulo.get_text(strip=True) if titulo else "Sin título",
                        "precio": precio.get_text(strip=True) if precio else "N/D",
                        "moneda": "USD",
                        "barrio": barrio.get_text(strip=True) if barrio else "N/D",
                        "superficie": superficie.get_text(strip=True) if superficie else "N/D",
                        "url": "https://www.argenprop.com" + link["href"] if link else "",
                        "fuente": "Argenprop"
                    })
                except Exception:
                    continue

        return {
            "fuente": "Argenprop",
            "pagina": pagina,
            "total_encontradas": len(propiedades),
            "propiedades": propiedades
        }

    except Exception as e:
        return {"error": str(e), "fuente": "Argenprop", "propiedades": []}


def filtrar_propiedades(propiedades: list) -> dict:
    """Filtra propiedades excluyendo barrios no deseados."""
    aceptadas = []
    rechazadas = []

    for prop in propiedades:
        barrio = prop.get("barrio", "").lower()
        excluida = any(b in barrio for b in BARRIOS_EXCLUIDOS)

        if excluida:
            rechazadas.append({**prop, "motivo_rechazo": f"Barrio excluido: {barrio}"})
        else:
            aceptadas.append(prop)

    return {
        "total_aceptadas": len(aceptadas),
        "total_rechazadas": len(rechazadas),
        "propiedades_aceptadas": aceptadas,
        "propiedades_rechazadas": rechazadas
    }


def generar_reporte(propiedades: list) -> dict:
    """Genera un reporte final ordenado por precio."""
    if not propiedades:
        return {"reporte": "No se encontraron propiedades que cumplan todos los criterios."}

    # Ordenar por precio si es posible
    def extraer_precio(p):
        precio = str(p.get("precio", "999999")).replace(".", "").replace(",", "").replace("USD", "").replace("$", "").strip()
        try:
            return int(float(precio))
        except Exception:
            return 999999

    ordenadas = sorted(propiedades, key=extraer_precio)

    reporte = f"📊 REPORTE DE BÚSQUEDA — CABA\n"
    reporte += f"{'='*60}\n"
    reporte += f"Criterios: 3 dorm | +80m² | máx USD 80.000\n"
    reporte += f"Total propiedades encontradas: {len(ordenadas)}\n\n"

    for i, prop in enumerate(ordenadas[:15], 1):
        reporte += f"{i}. {prop.get('titulo', 'Sin título')}\n"
        reporte += f"   💰 {prop.get('precio', 'N/D')} {prop.get('moneda', '')}\n"
        reporte += f"   📍 {prop.get('barrio', 'N/D')}\n"
        reporte += f"   📐 {prop.get('superficie', 'N/D')}\n"
        reporte += f"   🔗 {prop.get('url', 'N/D')}\n"
        reporte += f"   🏢 Fuente: {prop.get('fuente', 'N/D')}\n\n"

    return {"reporte": reporte, "total": len(ordenadas)}


# ── Definición de tools para Claude ──────────────────────────────────────────

TOOLS = [
    {
        "name": "buscar_en_argenprop",
        "description": "Busca departamentos en venta en CABA en Argenprop con filtros de 3 dormitorios, mínimo 80m² y máximo USD 80.000",
        "input_schema": {
            "type": "object",
            "properties": {
                "pagina": {
                    "type": "integer",
                    "description": "Número de página de resultados (empieza en 1)",
                    "default": 1
                }
            },
            "required": []
        }
    },
    {
        "name": "filtrar_propiedades",
        "description": "Filtra una lista de propiedades excluyendo los barrios no deseados: Villa Lugano, Villa Soldati, Villa Riachuelo, Liniers, Barracas, La Boca, Constitución, Flores, Floresta",
        "input_schema": {
            "type": "object",
            "properties": {
                "propiedades": {
                    "type": "array",
                    "description": "Lista de propiedades a filtrar",
                    "items": {"type": "object"}
                }
            },
            "required": ["propiedades"]
        }
    },
    {
        "name": "generar_reporte",
        "description": "Genera un reporte final ordenado por precio con las propiedades que cumplen todos los criterios",
        "input_schema": {
            "type": "object",
            "properties": {
                "propiedades": {
                    "type": "array",
                    "description": "Lista final de propiedades aceptadas",
                    "items": {"type": "object"}
                }
            },
            "required": ["propiedades"]
        }
    }
]

# ── Ejecutor de tools ─────────────────────────────────────────────────────────

def ejecutar_tool(nombre: str, argumentos: dict) -> str:
    print(f"\n🔧 Ejecutando tool: {nombre}")
    print(f"   Args: {json.dumps(argumentos, ensure_ascii=False)[:100]}")

    if nombre == "buscar_en_argenprop":
        resultado = buscar_en_argenprop(**argumentos)
    elif nombre == "filtrar_propiedades":
        resultado = filtrar_propiedades(**argumentos)
    elif nombre == "generar_reporte":
        resultado = generar_reporte(**argumentos)
    else:
        resultado = {"error": f"Tool desconocida: {nombre}"}

    print(f"   ✓ Resultado: {str(resultado)[:150]}...")
    return json.dumps(resultado, ensure_ascii=False)


# ── Agente principal ──────────────────────────────────────────────────────────

def ejecutar_agente():
    print("\n🏠 AGENTE BUSCADOR DE PROPIEDADES — CABA")
    print("=" * 60)

    mensajes = [
        {
            "role": "user",
            "content": """Busca departamentos en venta en la Ciudad Autónoma de Buenos Aires con estos criterios:

1. 3 dormitorios
2. Superficie mayor a 80 metros cuadrados
3. Precio máximo USD 80.000
4. Excluir barrios: Villa Lugano, Villa Soldati, Villa Riachuelo, Liniers, Barracas, La Boca, Constitución, Flores, Floresta

Por favor:
1. Busca en Argenprop (páginas 1 y 2)
2. Filtra los resultados excluyendo los barrios no deseados
3. Genera un reporte final ordenado por precio de menor a mayor"""
        }
    ]

    # Loop agentico
    while True:
        print("\n🤖 Consultando a Claude...")
        respuesta = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            tools=TOOLS,
            messages=mensajes
        )

        print(f"   Stop reason: {respuesta.stop_reason}")

        # Agregar respuesta del asistente al historial
        mensajes.append({"role": "assistant", "content": respuesta.content})

        # Si Claude terminó — mostrar resultado final
        if respuesta.stop_reason == "end_turn":
            for bloque in respuesta.content:
                if hasattr(bloque, "text"):
                    print("\n" + "=" * 60)
                    print(bloque.text)
            break

        # Si Claude quiere usar tools
        if respuesta.stop_reason == "tool_use":
            resultados_tools = []

            for bloque in respuesta.content:
                if bloque.type == "tool_use":
                    resultado = ejecutar_tool(bloque.name, bloque.input)
                    resultados_tools.append({
                        "type": "tool_result",
                        "tool_use_id": bloque.id,
                        "content": resultado
                    })

            # Devolver resultados de tools a Claude
            mensajes.append({"role": "user", "content": resultados_tools})
            time.sleep(1)  # Pequeña pausa entre requests

        else:
            break

    print("\n✅ Búsqueda completada")


if __name__ == "__main__":
    ejecutar_agente()
