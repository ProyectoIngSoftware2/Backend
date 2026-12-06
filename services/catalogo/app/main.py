"""Catalogo microservice.

Responsible for restaurant resources and menu information using the
`mesas` (restaurant tables) and `platillos` (menu items) tables of the
approved database design.

Sprint 2 (authentication and authorization):

* reads (``GET``) stay public so the menu and the tables can be
  browsed without a token (existing behaviour preserved);
* every write operation (``POST``/``PATCH``/``PUT``/``DELETE``) is
  restricted to the ``administrador`` role: clients receive 401
  without a token and 403 with a token of insufficient permissions;
* deletions are logical (``activa=false`` / ``disponible=false``) so
  reservations that reference the resource keep their foreign keys.
"""

import logging
import sys
from pathlib import Path

# Allow this service to run from its own folder while reusing the
# repository's shared/ package (works locally and inside the containers).
for _parent in Path(__file__).resolve().parents:
    if (_parent / "shared" / "database.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from psycopg.rows import dict_row

from shared.auth import ROLE_ADMIN, CurrentUser, require_roles
from shared.database import check_connection, get_connection
from shared.pagination import build_paginated_response, parse_pagination

from .schemas import (
    MesaActualizar,
    MesaCreate,
    PlatilloActualizar,
    PlatilloCreate,
)
from .schemas_horarios import BloqueoActualizar, BloqueoCreate, HorarioActualizar, HorarioCreate

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Catalogo Service",
    description=(
        "Restaurant resources and menu microservice for Punto y Sal "
        "(tables: mesas, platillos). Reads are public; writes require "
        "an administrator JWT."
    ),
    version="1.0.0",
)

# Columns returned by the API.
_MESA_COLUMNS = "id_mesa, numero_mesa, capacidad, ubicacion, estado, activa"
_PLATILLO_COLUMNS = (
    "id_platillo, nombre, descripcion, precio, disponible, fecha_creacion"
)

# Whitelists for partial updates: request field -> column (fixed in
# code, never taken from the request body).
_MESA_UPDATABLE = {
    "numero_mesa": "numero_mesa",
    "capacidad": "capacidad",
    "ubicacion": "ubicacion",
    "estado": "estado",
    "activa": "activa",
}
_PLATILLO_UPDATABLE = {
    "nombre": "nombre",
    "descripcion": "descripcion",
    "precio": "precio",
    "disponible": "disponible",
}


@app.get("/health")
def health():
    """Liveness/readiness probe: verifies the database connection."""
    if not check_connection():
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    return {
        "service": "catalogo",
        "status": "ok",
        "database": "connected",
    }


# ---------------------------------------------------------------------------
# Reads (public: preserved from Sprint 1)
# ---------------------------------------------------------------------------


@app.get("/api/v1/catalogo/mesas")
def list_tables(
    limit: str | None = None,
    offset: str | None = None,
    estado: str | None = None,
    capacidad_min: str | None = None,
    activa: str | None = None,
):
    """Return restaurant tables with their status (read-only, paginated)."""
    pag_limit, pag_offset = parse_pagination(limit, offset)

    conditions = []
    params = []
    if estado is not None and estado.strip():
        conditions.append("estado = %s")
        params.append(estado.strip())
    if capacidad_min is not None and capacidad_min.strip():
        try:
            cap = int(capacidad_min.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'capacidad_min' must be an integer")
        if cap < 1:
            raise HTTPException(status_code=400, detail="Query parameter 'capacidad_min' must be >= 1")
        conditions.append("capacidad >= %s")
        params.append(cap)
    if activa is not None and activa.strip():
        val = activa.strip().lower()
        if val not in ("true", "false"):
            raise HTTPException(status_code=400, detail="Query parameter 'activa' must be true or false")
        conditions.append("activa = %s")
        params.append(val == "true")

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS total FROM mesas{where}", tuple(params))
                total = cur.fetchone()["total"]
                cur.execute(
                    f"""
                    SELECT id_mesa, numero_mesa, capacidad, ubicacion,
                           estado, activa
                    FROM mesas{where}
                    ORDER BY numero_mesa
                    LIMIT %s OFFSET %s;
                    """,
                    tuple(params) + (pag_limit, pag_offset),
                )
                rows = cur.fetchall()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while listing tables")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while listing tables")
        raise HTTPException(status_code=500, detail="Internal server error")
    return build_paginated_response(rows, total, pag_limit, pag_offset)


@app.get("/api/v1/catalogo/mesas/{id_mesa}")
def get_table(id_mesa: int):
    """Return one restaurant table by identifier (read-only)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_mesa, numero_mesa, capacidad, ubicacion,
                           estado, activa
                    FROM mesas
                    WHERE id_mesa = %s;
                    """,
                    (id_mesa,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while getting table %s", id_mesa)
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while getting table %s", id_mesa)
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Table not found")
    return {"data": row}


@app.get("/api/v1/catalogo/platillos")
def list_dishes(
    limit: str | None = None,
    offset: str | None = None,
    disponible: str | None = None,
    nombre: str | None = None,
    precio_min: str | None = None,
    precio_max: str | None = None,
):
    """Return menu items with their availability (read-only, paginated)."""
    pag_limit, pag_offset = parse_pagination(limit, offset)

    conditions = []
    params = []
    if disponible is not None and disponible.strip():
        val = disponible.strip().lower()
        if val not in ("true", "false"):
            raise HTTPException(status_code=400, detail="Query parameter 'disponible' must be true or false")
        conditions.append("disponible = %s")
        params.append(val == "true")
    if nombre is not None and nombre.strip():
        conditions.append("nombre ILIKE %s")
        params.append(f"%{nombre.strip()}%")
    if precio_min is not None and precio_min.strip():
        try:
            pmin = float(precio_min.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'precio_min' must be a number")
        if pmin < 0:
            raise HTTPException(status_code=400, detail="Query parameter 'precio_min' must be >= 0")
        conditions.append("precio >= %s")
        params.append(pmin)
    if precio_max is not None and precio_max.strip():
        try:
            pmax = float(precio_max.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'precio_max' must be a number")
        if pmax < 0:
            raise HTTPException(status_code=400, detail="Query parameter 'precio_max' must be >= 0")
        conditions.append("precio <= %s")
        params.append(pmax)

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS total FROM platillos{where}", tuple(params))
                total = cur.fetchone()["total"]
                cur.execute(
                    f"""
                    SELECT id_platillo, nombre, descripcion, precio,
                           disponible, fecha_creacion
                    FROM platillos{where}
                    ORDER BY id_platillo
                    LIMIT %s OFFSET %s;
                    """,
                    tuple(params) + (pag_limit, pag_offset),
                )
                rows = cur.fetchall()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while listing dishes")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while listing dishes")
        raise HTTPException(status_code=500, detail="Internal server error")
    return build_paginated_response(rows, total, pag_limit, pag_offset)


@app.get("/api/v1/catalogo/platillos/{id_platillo}")
def get_dish(id_platillo: int):
    """Return one menu item by identifier (read-only)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_platillo, nombre, descripcion, precio,
                           disponible, fecha_creacion
                    FROM platillos
                    WHERE id_platillo = %s;
                    """,
                    (id_platillo,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception(
            "Database connection failed while getting dish %s", id_platillo
        )
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while getting dish %s", id_platillo)
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    return {"data": row}


# ---------------------------------------------------------------------------
# Writes (administrators only)
# ---------------------------------------------------------------------------


@app.post("/api/v1/catalogo/mesas", status_code=201)
def create_table(
    payload: MesaCreate,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Create a restaurant table (administrators only).

    ``numero_mesa`` is UNIQUE: a duplicate answers 409. The response
    contains no internal identifiers beyond the primary key.
    """
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO mesas
                        (numero_mesa, capacidad, ubicacion, estado, activa)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING {_MESA_COLUMNS};
                    """,
                    (
                        payload.numero_mesa,
                        payload.capacidad,
                        payload.ubicacion,
                        payload.estado,
                        payload.activa,
                    ),
                )
                row = cur.fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="Table number already registered",
        )
    except psycopg.OperationalError:
        logger.exception("Database connection failed while creating a table")
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while creating a table")
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    return {"data": row}


@app.patch("/api/v1/catalogo/mesas/{id_mesa}")
@app.put("/api/v1/catalogo/mesas/{id_mesa}")
def update_table(
    id_mesa: int,
    payload: MesaActualizar,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Update a restaurant table (administrators only).

    Only the keys present in the body are updated (whitelist above).
    """
    provided = payload.model_fields_set
    updates = {
        column: getattr(payload, field)
        for field, column in _MESA_UPDATABLE.items()
        if field in provided
    }
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                if not updates:
                    cur.execute(
                        f"""
                        SELECT {_MESA_COLUMNS}
                        FROM mesas
                        WHERE id_mesa = %s;
                        """,
                        (id_mesa,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        raise HTTPException(
                            status_code=404, detail="Table not found"
                        )
                    return {"data": row}

                # Column names come from the fixed whitelist above,
                # never from the request body.
                set_clause = ", ".join(
                    f"{column} = %s" for column in updates
                )
                cur.execute(
                    f"""
                    UPDATE mesas
                       SET {set_clause}
                     WHERE id_mesa = %s
                    RETURNING {_MESA_COLUMNS};
                    """,
                    (*updates.values(), id_mesa),
                )
                row = cur.fetchone()
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="Table number already registered",
        )
    except psycopg.OperationalError:
        logger.exception(
            "Database connection failed while updating table %s", id_mesa
        )
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while updating table %s", id_mesa)
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Table not found")
    return {"data": row}


@app.delete("/api/v1/catalogo/mesas/{id_mesa}")
def deactivate_table(
    id_mesa: int,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Logically deactivate a restaurant table (administrators only).

    Only ``activa=false`` is written: reservations that reference the
    table keep their foreign key (a physical DELETE would be rejected
    by the database once a reservation exists).
    """
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE mesas
                       SET activa = false
                     WHERE id_mesa = %s
                    RETURNING {_MESA_COLUMNS};
                    """,
                    (id_mesa,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception(
            "Database connection failed while deactivating table %s", id_mesa
        )
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception(
            "Unexpected error while deactivating table %s", id_mesa
        )
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Table not found")
    return {"data": row}


@app.post("/api/v1/catalogo/platillos", status_code=201)
def create_dish(
    payload: PlatilloCreate,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Create a menu item (administrators only).

    ``precio`` must be >= 0 (422 otherwise) and is stored exactly as
    provided; availability defaults to ``disponible=true``.
    """
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO platillos
                        (nombre, descripcion, precio, disponible)
                    VALUES (%s, %s, %s, %s)
                    RETURNING {_PLATILLO_COLUMNS};
                    """,
                    (
                        payload.nombre,
                        payload.descripcion,
                        payload.precio,
                        payload.disponible,
                    ),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while creating a dish")
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while creating a dish")
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    return {"data": row}


@app.patch("/api/v1/catalogo/platillos/{id_platillo}")
@app.put("/api/v1/catalogo/platillos/{id_platillo}")
def update_dish(
    id_platillo: int,
    payload: PlatilloActualizar,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Update a menu item (administrators only).

    Only the keys present in the body are updated (whitelist above).
    """
    provided = payload.model_fields_set
    updates = {
        column: getattr(payload, field)
        for field, column in _PLATILLO_UPDATABLE.items()
        if field in provided
    }
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                if not updates:
                    cur.execute(
                        f"""
                        SELECT {_PLATILLO_COLUMNS}
                        FROM platillos
                        WHERE id_platillo = %s;
                        """,
                        (id_platillo,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        raise HTTPException(
                            status_code=404, detail="Dish not found"
                        )
                    return {"data": row}

                set_clause = ", ".join(
                    f"{column} = %s" for column in updates
                )
                cur.execute(
                    f"""
                    UPDATE platillos
                       SET {set_clause}
                     WHERE id_platillo = %s
                    RETURNING {_PLATILLO_COLUMNS};
                    """,
                    (*updates.values(), id_platillo),
                )
                row = cur.fetchone()
    except HTTPException:
        raise
    except psycopg.OperationalError:
        logger.exception(
            "Database connection failed while updating dish %s", id_platillo
        )
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception("Unexpected error while updating dish %s", id_platillo)
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    return {"data": row}


# ---------------------------------------------------------------------------
# Schedules and blocked periods (Sprint 3).
#
# Complete CRUD for operating hours (horarios) and blocked periods
# (bloqueos_horario). Reads are public; writes require administrator.
# ---------------------------------------------------------------------------


@app.get("/api/v1/catalogo/horarios")
def list_horarios(
    limit: str | None = None,
    offset: str | None = None,
    dia_semana: str | None = None,
    activo: str | None = None,
):
    """Return operating hours (public read, paginated)."""
    pag_limit, pag_offset = parse_pagination(limit, offset)

    conditions = []
    params = []
    if dia_semana is not None and dia_semana.strip():
        try:
            ds = int(dia_semana.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'dia_semana' must be an integer")
        if ds < 1 or ds > 7:
            raise HTTPException(status_code=400, detail="Query parameter 'dia_semana' must be between 1 and 7")
        conditions.append("dia_semana = %s")
        params.append(ds)
    if activo is not None and activo.strip():
        val = activo.strip().lower()
        if val not in ("true", "false"):
            raise HTTPException(status_code=400, detail="Query parameter 'activo' must be true or false")
        conditions.append("activo = %s")
        params.append(val == "true")

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS total FROM horarios{where}", tuple(params))
                total = cur.fetchone()["total"]
                cur.execute(
                    f"""
                    SELECT id_horario, dia_semana, hora_apertura, hora_cierre,
                           intervalo_minutos, activo
                    FROM horarios{where}
                    ORDER BY dia_semana, hora_apertura
                    LIMIT %s OFFSET %s;
                    """,
                    tuple(params) + (pag_limit, pag_offset),
                )
                rows = cur.fetchall()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while listing horarios")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while listing horarios")
        raise HTTPException(status_code=500, detail="Internal server error")
    return build_paginated_response(rows, total, pag_limit, pag_offset)


@app.get("/api/v1/catalogo/horarios/{id_horario}")
def get_horario(id_horario: int):
    """Return one operating hour by ID (public read)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_horario, dia_semana, hora_apertura, hora_cierre,
                           intervalo_minutos, activo
                    FROM horarios
                    WHERE id_horario = %s;
                    """,
                    (id_horario,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while getting horario %s", id_horario)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while getting horario %s", id_horario)
        raise HTTPException(status_code=500, detail="Internal server error")
    if row is None:
        raise HTTPException(status_code=404, detail="Horario not found")
    return {"data": row}


@app.post("/api/v1/catalogo/horarios", status_code=201)
def create_horario(
    payload: HorarioCreate,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Create an operating hour (administrators only)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO horarios
                        (dia_semana, hora_apertura, hora_cierre,
                         intervalo_minutos, activo)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id_horario, dia_semana, hora_apertura,
                              hora_cierre, intervalo_minutos, activo;
                    """,
                    (
                        payload.dia_semana,
                        payload.hora_apertura,
                        payload.hora_cierre,
                        payload.intervalo_minutos,
                        payload.activo,
                    ),
                )
                row = cur.fetchone()
    except psycopg.errors.CheckViolation:
        raise HTTPException(
            status_code=400, detail="Invalid schedule: closing time must be after opening time"
        )
    except psycopg.OperationalError:
        logger.exception("Database connection failed while creating horario")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while creating horario")
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"data": row}


@app.patch("/api/v1/catalogo/horarios/{id_horario}")
@app.put("/api/v1/catalogo/horarios/{id_horario}")
def update_horario(
    id_horario: int,
    payload: HorarioActualizar,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Update an operating hour (administrators only)."""
    provided = payload.model_fields_set
    updates = {}
    for field in ("dia_semana", "hora_apertura", "hora_cierre", "intervalo_minutos", "activo"):
        if field in provided:
            updates[field] = getattr(payload, field)

    if not updates:
        return {"data": {"id_horario": id_horario, "message": "No changes"}}

    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_horario FROM horarios WHERE id_horario = %s;
                    """,
                    (id_horario,),
                )
                if cur.fetchone() is None:
                    raise HTTPException(status_code=404, detail="Horario not found")

                set_clause = ", ".join(f"{column} = %s" for column in updates)
                cur.execute(
                    f"""
                    UPDATE horarios
                       SET {set_clause}
                     WHERE id_horario = %s
                    RETURNING id_horario, dia_semana, hora_apertura,
                              hora_cierre, intervalo_minutos, activo;
                    """,
                    (*updates.values(), id_horario),
                )
                row = cur.fetchone()
    except HTTPException:
        raise
    except psycopg.errors.CheckViolation:
        raise HTTPException(
            status_code=400, detail="Invalid schedule: closing time must be after opening time"
        )
    except psycopg.OperationalError:
        logger.exception("Database connection failed while updating horario %s", id_horario)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while updating horario %s", id_horario)
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"data": row}


@app.delete("/api/v1/catalogo/horarios/{id_horario}")
def deactivate_horario(
    id_horario: int,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Logically deactivate an operating hour (administrators only)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE horarios
                       SET activo = false
                     WHERE id_horario = %s
                    RETURNING id_horario, dia_semana, hora_apertura,
                              hora_cierre, intervalo_minutos, activo;
                    """,
                    (id_horario,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while deactivating horario %s", id_horario)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while deactivating horario %s", id_horario)
        raise HTTPException(status_code=500, detail="Internal server error")
    if row is None:
        raise HTTPException(status_code=404, detail="Horario not found")
    return {"data": row}


@app.get("/api/v1/catalogo/bloqueos")
def list_bloqueos(
    limit: str | None = None,
    offset: str | None = None,
    id_mesa: str | None = None,
    fecha_inicio: str | None = None,
    fecha_fin: str | None = None,
):
    """Return blocked periods (public read, paginated)."""
    pag_limit, pag_offset = parse_pagination(limit, offset)

    conditions = []
    params = []
    if id_mesa is not None and id_mesa.strip():
        try:
            mid = int(id_mesa.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'id_mesa' must be an integer")
        if mid < 1:
            raise HTTPException(status_code=400, detail="Query parameter 'id_mesa' must be >= 1")
        conditions.append("id_mesa = %s")
        params.append(mid)
    if fecha_inicio is not None and fecha_inicio.strip():
        try:
            from datetime import date as _date
            fi = _date.fromisoformat(fecha_inicio.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'fecha_inicio' must be YYYY-MM-DD")
        conditions.append("inicio >= %s::date")
        params.append(fi.isoformat())
    if fecha_fin is not None and fecha_fin.strip():
        try:
            from datetime import date as _date
            ff = _date.fromisoformat(fecha_fin.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Query parameter 'fecha_fin' must be YYYY-MM-DD")
        conditions.append("fin < (%s::date + INTERVAL '1 day')")
        params.append(ff.isoformat())

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS total FROM bloqueos_horario{where}", tuple(params))
                total = cur.fetchone()["total"]
                cur.execute(
                    f"""
                    SELECT id_bloqueo, id_mesa, inicio, fin, motivo,
                           creado_por, fecha_creacion
                    FROM bloqueos_horario{where}
                    ORDER BY inicio
                    LIMIT %s OFFSET %s;
                    """,
                    tuple(params) + (pag_limit, pag_offset),
                )
                rows = cur.fetchall()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while listing bloqueos")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while listing bloqueos")
        raise HTTPException(status_code=500, detail="Internal server error")
    return build_paginated_response(rows, total, pag_limit, pag_offset)


@app.get("/api/v1/catalogo/bloqueos/{id_bloqueo}")
def get_bloqueo(id_bloqueo: int):
    """Return one blocked period by ID (public read)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_bloqueo, id_mesa, inicio, fin, motivo,
                           creado_por, fecha_creacion
                    FROM bloqueos_horario
                    WHERE id_bloqueo = %s;
                    """,
                    (id_bloqueo,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while getting bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while getting bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=500, detail="Internal server error")
    if row is None:
        raise HTTPException(status_code=404, detail="Bloqueo not found")
    return {"data": row}


@app.post("/api/v1/catalogo/bloqueos", status_code=201)
def create_bloqueo(
    payload: BloqueoCreate,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Create a blocked period (administrators only).

    ``id_mesa`` is optional: when omitted, the block applies to all
    tables (general block).
    """
    if payload.fin <= payload.inicio:
        raise HTTPException(status_code=400, detail="fin must be after inicio")
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO bloqueos_horario
                        (id_mesa, inicio, fin, motivo, creado_por)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id_bloqueo, id_mesa, inicio, fin, motivo,
                              creado_por, fecha_creacion;
                    """,
                    (
                        payload.id_mesa,
                        payload.inicio,
                        payload.fin,
                        payload.motivo,
                        user.id_usuario,
                    ),
                )
                row = cur.fetchone()
    except psycopg.errors.CheckViolation:
        raise HTTPException(
            status_code=400, detail="Invalid block: fin must be after inicio"
        )
    except psycopg.OperationalError:
        logger.exception("Database connection failed while creating bloqueo")
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while creating bloqueo")
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"data": row}


@app.patch("/api/v1/catalogo/bloqueos/{id_bloqueo}")
@app.put("/api/v1/catalogo/bloqueos/{id_bloqueo}")
def update_bloqueo(
    id_bloqueo: int,
    payload: BloqueoActualizar,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Update a blocked period (administrators only)."""
    provided = payload.model_fields_set
    updates = {}
    for field in ("id_mesa", "inicio", "fin", "motivo"):
        if field in provided:
            updates[field] = getattr(payload, field)

    if not updates:
        return {"data": {"id_bloqueo": id_bloqueo, "message": "No changes"}}

    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_bloqueo FROM bloqueos_horario WHERE id_bloqueo = %s;
                    """,
                    (id_bloqueo,),
                )
                if cur.fetchone() is None:
                    raise HTTPException(status_code=404, detail="Bloqueo not found")

                set_clause = ", ".join(f"{column} = %s" for column in updates)
                cur.execute(
                    f"""
                    UPDATE bloqueos_horario
                       SET {set_clause}
                     WHERE id_bloqueo = %s
                    RETURNING id_bloqueo, id_mesa, inicio, fin, motivo,
                              creado_por, fecha_creacion;
                    """,
                    (*updates.values(), id_bloqueo),
                )
                row = cur.fetchone()
    except HTTPException:
        raise
    except psycopg.errors.CheckViolation:
        raise HTTPException(
            status_code=400, detail="Invalid block: fin must be after inicio"
        )
    except psycopg.OperationalError:
        logger.exception("Database connection failed while updating bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while updating bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"data": row}


@app.delete("/api/v1/catalogo/bloqueos/{id_bloqueo}")
def deactivate_bloqueo(
    id_bloqueo: int,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Delete a blocked period (administrators only)."""
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM bloqueos_horario
                     WHERE id_bloqueo = %s
                    RETURNING id_bloqueo;
                    """,
                    (id_bloqueo,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception("Database connection failed while deleting bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=503, detail="Database connection failed")
    except Exception:
        logger.exception("Unexpected error while deleting bloqueo %s", id_bloqueo)
        raise HTTPException(status_code=500, detail="Internal server error")
    if row is None:
        raise HTTPException(status_code=404, detail="Bloqueo not found")
    return {"data": row}


@app.delete("/api/v1/catalogo/platillos/{id_platillo}")
def deactivate_dish(
    id_platillo: int,
    user: CurrentUser = Depends(require_roles(ROLE_ADMIN)),
):
    """Logically remove a menu item (administrators only).

    Only ``disponible=false`` is written so historical reservations
    keep their ``reserva_platillos`` rows intact.
    """
    try:
        with get_connection(row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE platillos
                       SET disponible = false
                     WHERE id_platillo = %s
                    RETURNING {_PLATILLO_COLUMNS};
                    """,
                    (id_platillo,),
                )
                row = cur.fetchone()
    except psycopg.OperationalError:
        logger.exception(
            "Database connection failed while deactivating dish %s", id_platillo
        )
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )
    except Exception:
        logger.exception(
            "Unexpected error while deactivating dish %s", id_platillo
        )
        raise HTTPException(
            status_code=500,
            detail="Internal server error",
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    return {"data": row}

