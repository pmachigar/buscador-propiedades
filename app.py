"""
Servicio web — Buscador de Propiedades CABA
Corre con:  python app.py
Acceder en: http://localhost:8000
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from typing import List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from parametros import (
    BARRIOS_CABA,
    BARRIOS_EXCLUIDOS_DEFAULT,
    TIPOS_PROPIEDAD,
    ParametrosBusqueda,
)
from buscador_multimodelo import ejecutar_busqueda

# ── FastAPI setup ─────────────────────────────────────────────────────────────

app = FastAPI(title="Buscador de Propiedades CABA")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
_executor = ThreadPoolExecutor(max_workers=2)


# ── Pydantic model para el request ───────────────────────────────────────────

class BusquedaRequest(BaseModel):
    dormitorios_min:  int       = 3
    superficie_min:   int       = 80
    precio_max_usd:   int       = 80000
    tipo_propiedad:   str       = "departamento"
    barrios_excluidos: List[str] = BARRIOS_EXCLUIDOS_DEFAULT
    paginas:          int       = 2
    fuentes:          List[str] = ["argenprop", "zonaprop"]


# ── HTML ──────────────────────────────────────────────────────────────────────

_BARRIOS_OPTIONS = "\n".join(
    f'<label class="barrio-label"><input type="checkbox" value="{b.lower()}" '
    f'{"checked" if b.lower() in BARRIOS_EXCLUIDOS_DEFAULT else ""}> {b}</label>'
    for b in BARRIOS_CABA
)

HTML = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Buscador de Propiedades CABA</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
          background: #0f172a; color: #e2e8f0; min-height: 100vh; }}

  header {{ background: #1e293b; padding: 18px 28px; border-bottom: 1px solid #334155;
            display: flex; align-items: center; gap: 12px; }}
  header h1 {{ font-size: 1.3rem; font-weight: 700; color: #f1f5f9; }}
  header span {{ font-size: .85rem; color: #94a3b8; }}

  .layout {{ display: grid; grid-template-columns: 320px 1fr; gap: 0; height: calc(100vh - 61px); }}

  /* Sidebar */
  .sidebar {{ background: #1e293b; border-right: 1px solid #334155;
              overflow-y: auto; padding: 20px; display: flex; flex-direction: column; gap: 16px; }}
  .field-group {{ display: flex; flex-direction: column; gap: 6px; }}
  label {{ font-size: .78rem; color: #94a3b8; font-weight: 600; text-transform: uppercase;
           letter-spacing: .05em; }}
  input[type=number], select {{
    background: #0f172a; border: 1px solid #334155; color: #f1f5f9;
    padding: 8px 10px; border-radius: 6px; font-size: .9rem; width: 100%;
    outline: none; transition: border-color .2s;
  }}
  input[type=number]:focus, select:focus {{ border-color: #3b82f6; }}

  .fuentes {{ display: flex; gap: 10px; }}
  .fuentes label {{ display: flex; align-items: center; gap: 6px;
                   font-size: .85rem; text-transform: none; letter-spacing: 0;
                   color: #cbd5e1; cursor: pointer; font-weight: 400; }}

  .barrios-box {{ background: #0f172a; border: 1px solid #334155; border-radius: 6px;
                  padding: 10px; max-height: 220px; overflow-y: auto; }}
  .barrio-label {{ display: flex; align-items: center; gap: 6px; font-size: .8rem;
                   color: #cbd5e1; padding: 3px 0; cursor: pointer;
                   text-transform: none; letter-spacing: 0; font-weight: 400; }}
  .barrio-label input {{ width: auto; margin: 0; }}
  .barrios-actions {{ display: flex; gap: 8px; margin-top: 6px; }}
  .link-btn {{ font-size: .75rem; color: #60a5fa; cursor: pointer; background: none;
               border: none; padding: 0; text-decoration: underline; }}

  .btn-buscar {{ background: #3b82f6; color: white; border: none; padding: 12px;
                 border-radius: 8px; font-size: 1rem; font-weight: 600; cursor: pointer;
                 width: 100%; transition: background .2s; margin-top: 4px; }}
  .btn-buscar:hover {{ background: #2563eb; }}
  .btn-buscar:disabled {{ background: #1d4ed8; opacity: .6; cursor: not-allowed; }}

  /* Main content */
  .main {{ overflow-y: auto; padding: 24px; display: flex; flex-direction: column; gap: 16px; }}

  .log-box {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px;
              padding: 14px 16px; font-family: 'Courier New', monospace; font-size: .8rem;
              color: #94a3b8; min-height: 80px; white-space: pre-wrap; display: none; }}

  .summary {{ font-size: .9rem; color: #64748b; }}
  .summary strong {{ color: #3b82f6; font-size: 1.1rem; }}

  .cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }}

  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px;
           padding: 16px; display: flex; flex-direction: column; gap: 10px;
           transition: border-color .2s; }}
  .card:hover {{ border-color: #3b82f6; }}

  .card-precio {{ font-size: 1.25rem; font-weight: 700; color: #34d399; }}
  .card-barrio {{ font-size: .85rem; color: #94a3b8; }}
  .card-tags {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .tag {{ background: #0f172a; border: 1px solid #334155; border-radius: 4px;
          padding: 3px 8px; font-size: .75rem; color: #cbd5e1; }}
  .tag.fuente {{ border-color: #1d4ed8; color: #60a5fa; }}
  .card-titulo {{ font-size: .8rem; color: #94a3b8; line-height: 1.35;
                  display: -webkit-box; -webkit-line-clamp: 2;
                  -webkit-box-orient: vertical; overflow: hidden; }}
  .btn-aviso {{ display: inline-block; margin-top: 4px; padding: 5px 12px;
                background: #1e40af; color: #93c5fd; border-radius: 20px;
                font-size: .75rem; font-weight: 600; text-decoration: none;
                transition: background .15s; }}
  .btn-aviso:hover {{ background: #1d4ed8; color: #bfdbfe; }}

  .empty {{ color: #475569; text-align: center; padding: 40px; font-size: 1rem; }}
  .error-msg {{ color: #f87171; background: #1e293b; border: 1px solid #ef4444;
                border-radius: 8px; padding: 14px; font-size: .9rem; }}

  ::-webkit-scrollbar {{ width: 6px; }}
  ::-webkit-scrollbar-track {{ background: #0f172a; }}
  ::-webkit-scrollbar-thumb {{ background: #334155; border-radius: 3px; }}
</style>
</head>
<body>

<header>
  <h1>Buscador de Propiedades CABA</h1>
  <span>Argenprop · Zonaprop · Multi-modelo IA</span>
</header>

<div class="layout">

  <!-- ── Sidebar ── -->
  <aside class="sidebar">

    <div class="field-group">
      <label>Tipo de propiedad</label>
      <select id="tipo">
        {"".join(f'<option value="{t}">{t.title()}</option>' for t in TIPOS_PROPIEDAD)}
      </select>
    </div>

    <div class="field-group">
      <label>Dormitorios mínimos</label>
      <input type="number" id="dormitorios" value="3" min="1" max="10">
    </div>

    <div class="field-group">
      <label>Superficie mínima (m²)</label>
      <input type="number" id="superficie" value="80" min="10" max="500">
    </div>

    <div class="field-group">
      <label>Precio máximo (USD)</label>
      <input type="number" id="precio" value="80000" min="10000" step="5000">
    </div>

    <div class="field-group">
      <label>Páginas por sitio</label>
      <input type="number" id="paginas" value="2" min="1" max="10">
    </div>

    <div class="field-group">
      <label>Fuentes</label>
      <div class="fuentes">
        <label><input type="checkbox" id="f-argenprop" checked> Argenprop</label>
        <label><input type="checkbox" id="f-zonaprop"  checked> Zonaprop</label>
      </div>
    </div>

    <div class="field-group">
      <label>Barrios excluidos</label>
      <div class="barrios-box" id="barrios-box">
        {_BARRIOS_OPTIONS}
      </div>
      <div class="barrios-actions">
        <button class="link-btn" onclick="toggleBarrios(true)">Marcar todos</button>
        <button class="link-btn" onclick="toggleBarrios(false)">Desmarcar todos</button>
      </div>
    </div>

    <button class="btn-buscar" id="btn-buscar" onclick="iniciarBusqueda()">
      Buscar propiedades
    </button>

  </aside>

  <!-- ── Contenido principal ── -->
  <main class="main" id="main">
    <div class="empty" id="placeholder">
      Configure los filtros y presione <strong>Buscar propiedades</strong>
    </div>
    <div class="log-box"  id="log-box"></div>
    <div class="summary"  id="summary" style="display:none"></div>
    <div class="cards"    id="cards"></div>
  </main>

</div>

<script>
function toggleBarrios(check) {{
  document.querySelectorAll('#barrios-box input[type=checkbox]').forEach(cb => cb.checked = check);
}}

function getParams() {{
  const barrios = [];
  document.querySelectorAll('#barrios-box input:checked').forEach(cb => barrios.push(cb.value));
  const fuentes = [];
  if (document.getElementById('f-argenprop').checked) fuentes.push('argenprop');
  if (document.getElementById('f-zonaprop').checked)  fuentes.push('zonaprop');
  return {{
    dormitorios_min:   parseInt(document.getElementById('dormitorios').value),
    superficie_min:    parseInt(document.getElementById('superficie').value),
    precio_max_usd:    parseInt(document.getElementById('precio').value),
    tipo_propiedad:    document.getElementById('tipo').value,
    paginas:           parseInt(document.getElementById('paginas').value),
    barrios_excluidos: barrios,
    fuentes:           fuentes,
  }};
}}

function formatPrecio(p) {{
  return p.precio || 'N/D';
}}

function renderCard(p) {{
  return `
    <div class="card">
      <div class="card-precio">${{formatPrecio(p)}}</div>
      <div class="card-barrio">${{p.barrio || 'N/D'}}</div>
      ${{p.titulo && p.titulo !== 'Sin título' ? `<div class="card-titulo">${{p.titulo}}</div>` : ''}}
      <div class="card-tags">
        ${{p.dormitorios && p.dormitorios !== 'N/D' ? `<span class="tag">${{p.dormitorios}} dorm.</span>` : ''}}
        ${{p.superficie  && p.superficie  !== 'N/D' ? `<span class="tag">${{p.superficie}}</span>` : ''}}
        <span class="tag fuente">${{p.fuente}}</span>
      </div>
      ${{p.url ? `<a class="btn-aviso" href="${{p.url}}" target="_blank" rel="noopener">Ver aviso →</a>` : ''}}
    </div>`;
}}

async function iniciarBusqueda() {{
  const btn    = document.getElementById('btn-buscar');
  const logBox = document.getElementById('log-box');
  const cards  = document.getElementById('cards');
  const summary= document.getElementById('summary');
  const ph     = document.getElementById('placeholder');

  btn.disabled   = true;
  btn.textContent = 'Buscando…';
  logBox.style.display = 'block';
  logBox.textContent   = '';
  cards.innerHTML      = '';
  summary.style.display= 'none';
  ph.style.display     = 'none';

  const params = getParams();

  try {{
    const resp = await fetch('/api/buscar', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify(params),
    }});

    if (!resp.ok) {{
      logBox.textContent += `\\nError HTTP ${{resp.status}}`;
      return;
    }}

    const reader  = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer    = '';
    let propiedades = [];

    while (true) {{
      const {{done, value}} = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, {{stream: true}});

      const lines = buffer.split('\\n');
      buffer = lines.pop();

      for (const line of lines) {{
        if (!line.startsWith('data: ')) continue;
        try {{
          const ev = JSON.parse(line.slice(6));
          if (ev.tipo === 'log') {{
            logBox.textContent += ev.msg + '\\n';
            logBox.scrollTop = logBox.scrollHeight;
          }} else if (ev.tipo === 'resultado') {{
            propiedades = ev.propiedades || [];
          }} else if (ev.tipo === 'error') {{
            cards.innerHTML = `<div class="error-msg">Error: ${{ev.msg}}</div>`;
          }}
        }} catch (_) {{}}
      }}
    }}

    // Renderizar resultados
    if (propiedades.length === 0) {{
      cards.innerHTML = '<div class="empty">No se encontraron propiedades con los criterios seleccionados.</div>';
    }} else {{
      summary.style.display = 'block';
      summary.innerHTML = `<strong>${{propiedades.length}}</strong> propiedades encontradas`;
      cards.innerHTML = propiedades.map(renderCard).join('');
    }}

  }} catch (e) {{
    logBox.textContent += '\\nError de red: ' + e.message;
  }} finally {{
    btn.disabled    = false;
    btn.textContent = 'Buscar propiedades';
  }}
}}
</script>

</body>
</html>"""


# ── Rutas ─────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    return HTML


@app.post("/api/buscar")
async def buscar(req: BusquedaRequest):
    loop  = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    params = ParametrosBusqueda(
        dormitorios_min   = req.dormitorios_min,
        superficie_min    = req.superficie_min,
        precio_max_usd    = req.precio_max_usd,
        tipo_propiedad    = req.tipo_propiedad,
        barrios_excluidos = req.barrios_excluidos,
        paginas           = req.paginas,
        fuentes           = req.fuentes,
    )

    def log(msg: str):
        loop.call_soon_threadsafe(queue.put_nowait, {"tipo": "log", "msg": msg})

    def run():
        try:
            propiedades = ejecutar_busqueda(params, log_fn=log)
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"tipo": "resultado", "propiedades": propiedades, "total": len(propiedades)},
            )
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, {"tipo": "error", "msg": str(exc)})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    loop.run_in_executor(_executor, run)

    async def generate():
        while True:
            event = await queue.get()
            if event is None:
                yield 'data: {"tipo":"fin"}\n\n'
                break
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
