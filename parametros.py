from dataclasses import dataclass, field
from typing import List

BARRIOS_CABA = [
    "Agronomía", "Almagro", "Balvanera", "Barracas", "Belgrano",
    "Boedo", "Caballito", "Chacarita", "Coghlan", "Colegiales",
    "Constitución", "Flores", "Floresta", "La Boca", "La Paternal",
    "Liniers", "Mataderos", "Monte Castro", "Monserrat", "Nueva Pompeya",
    "Núñez", "Palermo", "Parque Avellaneda", "Parque Chacabuco",
    "Parque Chas", "Parque Patricios", "Puerto Madero",
    "Recoleta", "Retiro", "Saavedra", "San Cristóbal", "San Nicolás",
    "San Telmo", "Vélez Sársfield", "Versalles", "Villa Crespo",
    "Villa del Parque", "Villa Devoto", "Villa General Mitre",
    "Villa Lugano", "Villa Luro", "Villa Ortúzar", "Villa Pueyrredón",
    "Villa Real", "Villa Riachuelo", "Villa Santa Rita", "Villa Soldati",
    "Villa Urquiza",
]

BARRIOS_EXCLUIDOS_DEFAULT = [
    "villa lugano", "villa soldati", "villa riachuelo",
    "liniers", "barracas", "la boca", "constitución", "flores", "floresta",
]

TIPOS_PROPIEDAD = ["departamento", "casa", "ph"]


@dataclass
class ParametrosBusqueda:
    dormitorios_min: int = 3
    superficie_min: int = 80
    precio_max_usd: int = 80000
    tipo_propiedad: str = "departamento"
    barrios_excluidos: List[str] = field(
        default_factory=lambda: list(BARRIOS_EXCLUIDOS_DEFAULT)
    )
    paginas: int = 2
    fuentes: List[str] = field(default_factory=lambda: ["argenprop", "zonaprop"])
