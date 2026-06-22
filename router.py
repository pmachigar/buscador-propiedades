"""
Router multi-modelo con fallback automático.
Orden: Groq → Gemini → Mistral → Ollama (local, ilimitado)
"""

import os
import json
import time
from groq import Groq, RateLimitError as GroqRateLimit
from openai import OpenAI
from google import genai as google_genai
from mistralai import Mistral


class ModelRouter:

    def __init__(self):
        self.agotados = set()
        self.intentos = {}

        # Clientes
        self._groq    = Groq(api_key=os.environ.get("GROQ_API_KEY"))
        self._mistral = Mistral(api_key=os.environ.get("MISTRAL_API_KEY"))
        self._ollama  = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

        self._gemini = google_genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

        # Cadena de fallback
        self.cadena = [
            {
                "nombre":  "groq",
                "modelo":  "llama-3.3-70b-versatile",
                "tipo":    "groq",
                "limite":  6000,
            },
            {
                "nombre":  "gemini",
                "modelo":  "gemini-2.0-flash",
                "tipo":    "gemini",
                "limite":  1500,
            },
            {
                "nombre":  "mistral",
                "modelo":  "mistral-large-latest",
                "tipo":    "mistral",
                "limite":  None,
            },
            {
                "nombre":  "ollama",
                "modelo":  "llama3.3:70b",
                "tipo":    "ollama",
                "limite":  None,   # ilimitado
            },
        ]

    def _proveedor_activo(self):
        for p in self.cadena:
            if p["nombre"] not in self.agotados:
                return p
        return None

    def completar(self, mensajes: list, tools: list = None) -> dict:
        """
        Envía mensajes al proveedor activo.
        Si falla por rate limit, pasa al siguiente automáticamente.
        Retorna: {"contenido": str, "tool_calls": list, "proveedor": str}
        """
        while True:
            proveedor = self._proveedor_activo()

            if not proveedor:
                raise Exception("❌ Todos los proveedores agotados")

            nombre = proveedor["nombre"]
            modelo = proveedor["modelo"]

            print(f"\n🔀 Usando: {nombre.upper()} ({modelo})")

            try:
                if proveedor["tipo"] == "groq":
                    return self._llamar_groq(mensajes, modelo, tools)

                elif proveedor["tipo"] == "gemini":
                    return self._llamar_gemini(mensajes, modelo, tools)

                elif proveedor["tipo"] == "mistral":
                    return self._llamar_mistral(mensajes, modelo, tools)

                elif proveedor["tipo"] == "ollama":
                    return self._llamar_ollama(mensajes, modelo, tools)

            except Exception as e:
                error = str(e).lower()

                if any(x in error for x in ["rate limit", "quota", "limit exceeded",
                                              "too many", "429", "resource exhausted"]):
                    print(f"⚠️  {nombre} agotado → pasando al siguiente")
                    self.agotados.add(nombre)
                    time.sleep(1)
                    continue
                else:
                    raise

    # ── Groq ─────────────────────────────────────────────────────────────────

    def _llamar_groq(self, mensajes, modelo, tools):
        kwargs = {"model": modelo, "messages": mensajes, "max_tokens": 4096}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        resp = self._groq.chat.completions.create(**kwargs)
        msg  = resp.choices[0].message

        return {
            "contenido":  msg.content or "",
            "tool_calls": self._normalizar_tool_calls(msg.tool_calls),
            "proveedor":  "groq",
            "stop_reason": resp.choices[0].finish_reason,
        }

    # ── Gemini ────────────────────────────────────────────────────────────────

    def _llamar_gemini(self, mensajes, modelo, tools):
        # Convertir mensajes a formato simple para Gemini
        contenido = "\n".join(
            f"{m['role'].upper()}: {m['content']}"
            for m in mensajes
            if isinstance(m.get("content"), str)
        )
        resp = self._gemini.models.generate_content(
            model=modelo,
            contents=contenido
        )
        return {
            "contenido":  resp.text,
            "tool_calls": [],
            "proveedor":  "gemini",
            "stop_reason": "end_turn",
        }

    # ── Mistral ───────────────────────────────────────────────────────────────

    def _llamar_mistral(self, mensajes, modelo, tools):
        kwargs = {"model": modelo, "messages": mensajes}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        resp = self._mistral.chat.complete(**kwargs)
        msg  = resp.choices[0].message

        return {
            "contenido":  msg.content or "",
            "tool_calls": self._normalizar_tool_calls(
                            getattr(msg, "tool_calls", None)),
            "proveedor":  "mistral",
            "stop_reason": resp.choices[0].finish_reason,
        }

    # ── Ollama ────────────────────────────────────────────────────────────────

    def _llamar_ollama(self, mensajes, modelo, tools):
        kwargs = {"model": modelo, "messages": mensajes}
        if tools:
            kwargs["tools"] = tools

        resp = self._ollama.chat.completions.create(**kwargs)
        msg  = resp.choices[0].message

        return {
            "contenido":  msg.content or "",
            "tool_calls": self._normalizar_tool_calls(msg.tool_calls),
            "proveedor":  "ollama",
            "stop_reason": resp.choices[0].finish_reason,
        }

    # ── Utilidades ────────────────────────────────────────────────────────────

    def _normalizar_tool_calls(self, tool_calls) -> list:
        if not tool_calls:
            return []
        resultado = []
        for tc in tool_calls:
            args = tc.function.arguments
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            resultado.append({
                "id":        tc.id,
                "nombre":    tc.function.name,
                "argumentos": args,
            })
        return resultado

    def estado(self) -> str:
        activo = self._proveedor_activo()
        return (
            f"Proveedor activo: {activo['nombre'].upper() if activo else 'NINGUNO'} | "
            f"Agotados: {', '.join(self.agotados) if self.agotados else 'ninguno'}"
        )
