"""Utilidades de fechas para filtros públicos."""
from calendar import monthrange
from datetime import date


def subtract_one_calendar_month(day: date) -> date:
    """Devuelve la misma fecha un mes calendario antes, ajustando el día si hace falta."""
    if day.month == 1:
        year, month = day.year - 1, 12
    else:
        year, month = day.year, day.month - 1
    last = monthrange(year, month)[1]
    return date(year, month, min(day.day, last))