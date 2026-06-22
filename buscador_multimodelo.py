"""
Agente buscador de propiedades CABA — Multi-modelo con fallback automático
Orden: Groq → Gemini → Mistral → Ollama (local, ilimitado)
"""

import json
import time
from router import ModelRouter
from scraper import scrape_argenprop, scrape_zonaprop

# ── Configuración ─────────────────────────────────────────────────────────────

BARRIOS_EXCLUIDOS = [
    "villa lugano", "villa soldati", "villa riachuelo",
    "liniers", "barracas", "la boca", "constitucion",
    "constitución", "flores", "floresta"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "es-AR,es;q=0.9",
}

# Tools en formato OpenAI (compatible con Groq, Mistral, Ollama)
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "buscar_en_argenprop",
            "description": "Busca departamentos en venta en CABA con 3 dormitorios, mínimo 80m² y máximo USD 80.000 usando navegador real",
            "parameters": {
                "type": "object",
                "properties": {
                    "pagina": {
                        "type": "integer",
                        "description": "Página de resultados (empieza en 1)",
                        "default": 1
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_en_zonaprop",
            "description": "Busca departamentos en venta en CABA con 3 dormitorios y máximo USD 80.000 en Zonaprop usando navegador real",
            "parameters": {
                "type": "object",
                "properties": {
                    "pagina": {
                        "type": "integer",
                        "description": "Página de resultados (empieza en 1)",
                        "default": 1
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "filtrar_propiedades",
            "description": "Filtra propiedades excluyendo barrios: Villa Lugano, Villa Soldati, Villa Riachuelo, Liniers, Barracas, La Boca, Constitución, Flores, Floresta",
            "parameters": {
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
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generar_reporte",
            "description": "Genera reporte final ordenado por precio",
            "parameters": {
                "type": "object",
                "properties": {
                    "propiedades": {
                        "type": "array",
                        "description": "Lista de propiedades aceptadas",
                        "items": {"type": "object"}
                    }
                },
                "required": ["propiedades"]
            }
        }
    }
]

# ── Implementación de tools ───────────────────────────────────────────────────

def buscar_en_argenprop(pagina: int = 1) -> dict:
    return scrape_argenprop(pagina)


def buscar_en_zonaprop(pagina: int = 1) -> dict:
    return scrape_zonaprop(pagina)


def filtrar_propiedades(propiedades: list) -> dict:
    aceptadas, rechazadas = [], []
    for prop in propiedades:
        barrio = prop.get("barrio", "").lower()
        if any(b in barrio for b in BARRIOS_EXCLUIDOS):
            rechazadas.append({**prop, "motivo": f"Barrio excluido: {barrio}"})
        else:
            aceptadas.append(prop)
    return {
        "aceptadas": len(aceptadas),
        "rechazadas": len(rechazadas),
        "propiedades_aceptadas": aceptadas
    }


def generar_reporte(propiedades: list) -> dict:
    if not propiedades:
        return {"reporte": "No se encontraron propiedades que cumplan los criterios."}

    def precio_num(p):
        try:
            return float(str(p.get("precio","999999")).replace(".","").replace(",","")
                         .replace("USD","").replace("$","").strip())
        except Exception:
            return 999999

    ordenadas = sorted(propiedades, key=precio_num)
    reporte = f"\n{'='*60}\n"
    reporte += f"📊 REPORTE — Departamentos CABA\n"
    reporte += f"Criterios: 3 dorm | +80m² | máx USD 80.000\n"
    reporte += f"Total encontradas: {len(ordenadas)}\n"
    reporte += f"{'='*60}\n\n"

    for i, p in enumerate(ordenadas[:15], 1):
        reporte += f"{i}. {p.get('titulo','Sin título')}\n"
        reporte += f"   💰 {p.get('precio','N/D')} {p.get('moneda','')}\n"
        reporte += f"   📍 {p.get('barrio','N/D')}\n"
        reporte += f"   📐 {p.get('superficie','N/D')}\n"
        reporte += f"   🔗 {p.get('url','N/D')}\n\n"

    return {"reporte": reporte, "total": len(ordenadas)}


def ejecutar_tool(nombre: str, args: dict) -> str:
    print(f"   🔧 {nombre}({list(args.keys())})")
    if nombre == "buscar_en_argenprop":
        resultado = buscar_en_argenprop(**args)
    elif nombre == "buscar_en_zonaprop":
        resultado = buscar_en_zonaprop(**args)
    elif nombre == "filtrar_propiedades":
        resultado = filtrar_propiedades(**args)
    elif nombre == "generar_reporte":
        resultado = generar_reporte(**args)
    else:
        resultado = {"error": f"Tool desconocida: {nombre}"}
    return json.dumps(resultado, ensure_ascii=False)


# ── Agente principal ──────────────────────────────────────────────────────────

def ejecutar_agente():
    print("\n🏠 AGENTE BUSCADOR — CABA (Multi-modelo)")
    print("=" * 60)

    router = ModelRouter()

    mensajes = [
        {
            "role": "system",
            "content": (
                "Eres un agente buscador de propiedades inmobiliarias. "
                "Usa las tools disponibles para buscar, filtrar y reportar resultados. "
                "Responde siempre en español."
            )
        },
        {
            "role": "user",
            "content": (
                "Busca departamentos en venta en CABA con estos criterios:\n"
                "- 3 dormitorios\n"
                "- Superficie mayor a 80 m²\n"
                "- Precio máximo USD 80.000\n"
                "- Excluir: Villa Lugano, Villa Soldati, Villa Riachuelo, "
                "Liniers, Barracas, La Boca, Constitución, Flores, Floresta\n\n"
                "Pasos:\n"
                "1. Busca páginas 1 y 2 en Argenprop\n"
                "2. Busca páginas 1 y 2 en Zonaprop\n"
                "3. Combina todos los resultados\n"
                "4. Filtra los barrios excluidos\n"
                "5. Genera el reporte ordenado por precio de menor a mayor"
            )
        }
    ]

    # Loop agentico
    max_iteraciones = 10
    for iteracion in range(max_iteraciones):
        print(f"\n[{iteracion+1}] {router.estado()}")

        respuesta = router.completar(mensajes, tools=TOOLS)
        contenido  = respuesta["contenido"]
        tool_calls = respuesta["tool_calls"]
        stop       = respuesta["stop_reason"]

        # Agregar respuesta al historial
        if tool_calls:
            mensajes.append({
                "role": "assistant",
                "content": contenido or "",
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["nombre"],
                            "arguments": json.dumps(tc["argumentos"])
                        }
                    }
                    for tc in tool_calls
                ]
            })
        else:
            mensajes.append({"role": "assistant", "content": contenido})

        # Si terminó — mostrar resultado
        if not tool_calls or stop in ["stop", "end_turn"]:
            if contenido:
                print("\n" + contenido)
            break

        # Ejecutar tools y devolver resultados
        for tc in tool_calls:
            resultado = ejecutar_tool(tc["nombre"], tc["argumentos"])
            mensajes.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": resultado
            })

        time.sleep(0.5)

    print(f"\n✅ Búsqueda completada | {router.estado()}")


if __name__ == "__main__":
    ejecutar_agente()
