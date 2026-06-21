# Buscador de Propiedades CABA — Agente IA

Agente inteligente que busca departamentos en venta en la Ciudad Autónoma de Buenos Aires usando Claude AI.

## Criterios de búsqueda

- 3 dormitorios
- Superficie mayor a 80 m²
- Precio máximo USD 80.000
- Excluye: Villa Lugano, Villa Soldati, Villa Riachuelo, Liniers, Barracas, La Boca, Constitución, Flores, Floresta

## Fuentes consultadas

- Argenprop
- (Extensible a Zonaprop, MercadoLibre, Properati)

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuración

```bash
cp .env.example .env
# Editar .env con tu API key de Anthropic
```

## Uso

```bash
source .venv/bin/activate
export ANTHROPIC_API_KEY=tu-api-key
python buscador.py
```

## Arquitectura

```
Agente (Claude)
    ├── Tool: buscar_en_argenprop()   → Scraping con filtros
    ├── Tool: filtrar_propiedades()   → Excluye barrios no deseados
    └── Tool: generar_reporte()       → Reporte ordenado por precio
```
