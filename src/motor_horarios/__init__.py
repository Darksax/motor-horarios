"""Motor de horarios escolares para la jornada chilena."""
from .jornada import DIAS, EJEMPLO, Jornada
from .revision import MOTIVOS, revisar
from .solver import resolver

__all__ = ["DIAS", "EJEMPLO", "MOTIVOS", "Jornada", "resolver", "revisar"]
__version__ = "0.1.0"
