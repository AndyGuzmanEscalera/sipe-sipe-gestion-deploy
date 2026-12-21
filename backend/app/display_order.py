"""Reordenamiento atómico por lista de IDs."""
from __future__ import annotations

import uuid
from typing import Any, Type

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session


class ReorderIdsPayload(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)


class EditorialReorderPayload(ReorderIdsPayload):
    section: str = Field(min_length=1, max_length=40)


def reorder_by_ids(
    db: Session,
    model: Type[Any],
    ids: list[uuid.UUID],
    *,
    scope,
    order_attr: str = 'display_order',
) -> None:
    """Asigna orden 0..n-1 según el orden de ids dentro del scope."""
    rows = list(db.scalars(scope).all())
    by_id = {row.id: row for row in rows}
    if set(ids) != set(by_id.keys()):
        raise HTTPException(400, 'La lista de identificadores no coincide con los registros del ámbito')
    for index, row_id in enumerate(ids):
        setattr(by_id[row_id], order_attr, index)
    db.commit()


def next_display_order(db: Session, model: Type[Any], scope, *, order_attr: str = 'display_order') -> int:
    rows = db.scalars(scope).all()
    if not rows:
        return 0
    return max(int(getattr(r, order_attr, 0) or 0) for r in rows) + 1


def assert_display_order_available(
    db: Session,
    model: Type[Any],
    *,
    order_attr: str,
    order_value: int,
    scope,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Impide posiciones duplicadas dentro del ámbito antes de persistir."""
    for row in db.scalars(scope).all():
        if exclude_id is not None and row.id == exclude_id:
            continue
        if int(getattr(row, order_attr, 0) or 0) == order_value:
            raise HTTPException(
                409,
                'Ya existe otro registro con la misma posición en este listado. Use las flechas para reordenar.',
            )