"""
Agente buscador de propiedades CABA — Multi-modelo con fallback automático
Orden: Groq → Gemini → Mistral → Ollama (local, ilimitado)

Arquitectura de contexto reducido:
  - Los resultados de scraping se almacenan en Python (acumulado)
  - Al LLM solo se le pasa un resumen compacto (total + 2 ejemplos)
  - Esto mantiene el contexto bajo el límite de 6000 TPM de Groq
"""

import json
import time
from urllib.parse import urlsplit
from typing import Callable, Optional
from router import ModelRouter
from scraper import scrape_argenprop, scrape_zonaprop
from parametros import ParametrosBusqueda

# ── Configuración ─────────────────────────────────────────────────────────────

BARRIOS_EXCLUIDOS = [
    "villa lugano", "villa soldati", "villa riachuelo",
    "liniers", "barracas", "la boca", "constitucion",
    "constitución", "flores", "floresta"
]

# Tools en formato OpenAI (compatible con Groq, Mistral, Ollama)
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "buscar_en_argenprop",
            "description": "Busca departamentos en venta en CABA (3 dorm, mín 80m², máx USD 80.000) en Argenprop",
            "parameters": {
                "type": "object",
                "properties": {
                    "pagina": {"type": "integer", "description": "Página (empieza en 1)", "default": 1}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_en_zonaprop",
            "description": "Busca departamentos en venta en CABA (3 dorm, máx USD 80.000) en Zonaprop",
            "parameters": {
                "type": "object",
                "properties": {
                    "pagina": {"type": "integer", "description": "Página (empieza en 1)", "default": 1}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "filtrar_propiedades",
            "description": (
                "Filtra las propiedades recolectadas excluyendo: "
                "Villa Lugano, Villa Soldati, Villa Riachuelo, Liniers, Barracas, "
                "La Boca, Constitución, Flores, Floresta"
            ),
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generar_reporte",
            "description": "Genera el reporte final con las propiedades aceptadas, ordenadas por precio",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }
]

# ── Implementación de tools ───────────────────────────────────────────────────

def _url_base(url: str) -> str:
    """Strips query params so the same listing on different pages deduplicates."""
    try:
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}{parts.path}"
    except Exception:
        return url


def _barrio_excluido(texto: str) -> bool:
    t = texto.lower()
    return any(b in t for b in BARRIOS_EXCLUIDOS)


def filtrar_propiedades(propiedades: list) -> dict:
    aceptadas, rechazadas = [], []
    for prop in propiedades:
        barrio = prop.get("barrio", "").lower()
        titulo = prop.get("titulo", "").lower()
        if _barrio_excluido(barrio) or _barrio_excluido(titulo):
            rechazadas.append(prop)
        else:
            aceptadas.append(prop)
    return {"aceptadas": len(aceptadas), "rechazadas": len(rechazadas), "propiedades": aceptadas}


def generar_reporte(propiedades: list) -> str:
    if not propiedades:
        return "No se encontraron propiedades que cumplan los criterios."

    def precio_num(p):
        try:
            s = str(p.get("precio", "999999")).replace(".", "").replace(",", "")
            s = s.replace("USD", "").replace("U$S", "").replace("$", "").strip()
            nums = [c for c in s if c.isdigit()]
            return int("".join(nums)) if nums else 999999
        except Exception:
            return 999999

    ordenadas = sorted(propiedades, key=precio_num)
    lineas = [
        f"\n{'='*60}",
        f"REPORTE — Departamentos CABA",
        f"Criterios: 3 dorm | +80m2 | max USD 80.000",
        f"Total encontradas: {len(ordenadas)}",
        f"{'='*60}\n",
    ]
    for i, p in enumerate(ordenadas[:20], 1):
        lineas.append(f"{i}. {p.get('titulo', 'Sin titulo')}")
        lineas.append(f"   Precio: {p.get('precio', 'N/D')}")
        lineas.append(f"   Barrio: {p.get('barrio', 'N/D')}")
        lineas.append(f"   Superficie: {p.get('superficie', 'N/D')}")
        lineas.append(f"   URL: {p.get('url', 'N/D')}\n")
    return "\n".join(lineas)


def _dedup_por_url(propiedades: list) -> list:
    """Remove duplicates within a list (handles CSS double-match on Zonaprop)."""
    seen, out = set(), []
    for p in propiedades:
        key = _url_base(p.get("url", ""))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _muestra_compacta(propiedades: list, n: int = 2) -> list:
    """Devuelve n propiedades con solo campos esenciales (para el contexto del LLM)."""
    return [
        {
            "titulo":  p.get("titulo", "")[:60],
            "precio":  p.get("precio", "N/D"),
            "barrio":  p.get("barrio", "N/D")[:40],
            "fuente":  p.get("fuente", ""),
        }
        for p in propiedades[:n]
    ]


# ── Agente principal ──────────────────────────────────────────────────────────

def ejecutar_agente():
    print("\n AGENTE BUSCADOR — CABA (Multi-modelo)")
    print("=" * 60)

    router = ModelRouter()

    # Cache Python-side: el LLM solo ve resúmenes, los datos reales viven aquí
    acumulado: list = []
    filtradas: list = []

    sistema = (
        "Eres un agente buscador de propiedades inmobiliarias en CABA. "
        "Usa las tools disponibles. Los datos reales se almacenan internamente; "
        "tú recibes resúmenes compactos de cada búsqueda. "
        "Responde siempre en español."
    )

    tarea = (
        "Busca departamentos en venta en CABA:\n"
        "- 3 dormitorios, +80m², máx USD 80.000\n"
        "- Excluir: Villa Lugano, Villa Soldati, Villa Riachuelo, "
        "Liniers, Barracas, La Boca, Constitución, Flores, Floresta\n\n"
        "Pasos: busca página 1 y 2 en Argenprop, luego página 1 y 2 en Zonaprop, "
        "luego filtra los barrios excluidos, luego genera el reporte final."
    )

    mensajes = [
        {"role": "system", "content": sistema},
        {"role": "user",   "content": tarea}
    ]

    max_iteraciones = 20
    for iteracion in range(max_iteraciones):
        print(f"\n[{iteracion+1}] {router.estado()}")

        respuesta  = router.completar(mensajes, tools=TOOLS)
        contenido  = respuesta["contenido"]
        tool_calls = respuesta["tool_calls"]
        stop       = respuesta["stop_reason"]

        if not tool_calls or stop in ["stop", "end_turn"]:
            if contenido:
                print("\n" + contenido)
            break

        # Añadir mensaje del asistente al historial
        tc_historial = [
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
        mensajes.append({
            "role": "assistant",
            "content": contenido or "",
            "tool_calls": tc_historial
        })

        # Ejecutar tools y añadir resultados COMPACTOS al historial
        for tc in tool_calls:
            nombre = tc["nombre"]
            args   = tc["argumentos"]
            print(f"   {nombre}({args})")

            if nombre == "buscar_en_argenprop":
                pagina = args.get("pagina", 1) if args else 1
                raw    = scrape_argenprop(pagina)
                props  = _dedup_por_url(raw.get("propiedades", []))
                urls_vistas = {_url_base(p.get("url", "")) for p in acumulado}
                nuevas = [p for p in props if _url_base(p.get("url", "")) not in urls_vistas]
                acumulado.extend(nuevas)
                resultado_compacto = {
                    "total_pagina":    raw["total"],
                    "nuevas":          len(nuevas),
                    "acumulado_total": len(acumulado),
                    "ejemplos":        _muestra_compacta(nuevas),
                    "mensaje":         f"Argenprop p{pagina}: {len(nuevas)} nuevas. Total acumulado: {len(acumulado)}."
                }

            elif nombre == "buscar_en_zonaprop":
                pagina = args.get("pagina", 1) if args else 1
                raw    = scrape_zonaprop(pagina)
                props  = _dedup_por_url(raw.get("propiedades", []))
                urls_vistas = {_url_base(p.get("url", "")) for p in acumulado}
                nuevas = [p for p in props if _url_base(p.get("url", "")) not in urls_vistas]
                acumulado.extend(nuevas)
                resultado_compacto = {
                    "total_pagina":    raw["total"],
                    "nuevas":          len(nuevas),
                    "acumulado_total": len(acumulado),
                    "ejemplos":        _muestra_compacta(nuevas),
                    "mensaje":         f"Zonaprop p{pagina}: {len(nuevas)} nuevas. Total acumulado: {len(acumulado)}."
                }

            elif nombre == "filtrar_propiedades":
                filtradas.clear()
                resultado = filtrar_propiedades(acumulado)
                filtradas.extend(resultado["propiedades"])
                resultado_compacto = {
                    "aceptadas":  resultado["aceptadas"],
                    "rechazadas": resultado["rechazadas"],
                    "ejemplos":   _muestra_compacta(filtradas),
                    "mensaje":    (
                        f"Filtrado: {resultado['aceptadas']} aceptadas, "
                        f"{resultado['rechazadas']} rechazadas por barrio excluido."
                    )
                }

            elif nombre == "generar_reporte":
                reporte = generar_reporte(filtradas if filtradas else acumulado)
                print(reporte)
                resultado_compacto = {"mensaje": "Reporte generado y mostrado al usuario."}

            else:
                resultado_compacto = {"error": f"Tool desconocida: {nombre}"}

            salida = json.dumps(resultado_compacto, ensure_ascii=False)
            print(f"   -> {resultado_compacto.get('mensaje', '')} ({len(salida)} chars)")

            mensajes.append({
                "role":         "tool",
                "tool_call_id": tc["id"],
                "content":      salida
            })

        # Poda de seguridad: si el historial sigue creciendo demasiado
        tokens_est = sum(len(json.dumps(m, ensure_ascii=False)) for m in mensajes) // 3
        if tokens_est > 3000:
            print(f"   [poda] {tokens_est} tokens est. -> reiniciando historial")
            resumen = (
                f"Hasta ahora: {len(acumulado)} propiedades recolectadas, "
                f"{len(filtradas)} aceptadas tras filtro. "
                "Continúa con los pasos pendientes."
            )
            mensajes = [
                {"role": "system", "content": sistema},
                {"role": "user",   "content": tarea},
                {"role": "user",   "content": resumen},
            ]

        time.sleep(0.3)

    print(f"\n Búsqueda completada | {router.estado()}")
    print(f"   Total recolectadas: {len(acumulado)} | Aceptadas: {len(filtradas)}")


# ── Modo servicio (sin orquestación LLM) ─────────────────────────────────────

def ejecutar_busqueda(
    params: ParametrosBusqueda,
    log_fn: Callable[[str], None] = print,
) -> list:
    """
    Búsqueda directa sin agente LLM.
    Raspa, deduplica, filtra y devuelve la lista ordenada por precio.
    Usada por el servicio web (app.py).
    """
    acumulado: list = []

    for fuente in params.fuentes:
        for pagina in range(1, params.paginas + 1):
            log_fn(f"Buscando {fuente.title()} página {pagina}…")
            if fuente == "argenprop":
                raw = scrape_argenprop(pagina, params)
            else:
                raw = scrape_zonaprop(pagina, params)

            props    = _dedup_por_url(raw.get("propiedades", []))
            vistas   = {_url_base(p.get("url", "")) for p in acumulado}
            nuevas   = [p for p in props if _url_base(p.get("url", "")) not in vistas]
            acumulado.extend(nuevas)
            log_fn(f"  {len(nuevas)} nuevas — acumulado: {len(acumulado)}")

    log_fn("Filtrando barrios excluidos…")
    filtro    = filtrar_propiedades(acumulado)
    filtradas = filtro["propiedades"]
    log_fn(f"  {filtro['aceptadas']} aceptadas | {filtro['rechazadas']} rechazadas")

    def _precio_ord(p):
        try:
            return int(p.get("precio_num", 999999))
        except Exception:
            return 999999

    return sorted(filtradas, key=_precio_ord)


if __name__ == "__main__":
    ejecutar_agente()
