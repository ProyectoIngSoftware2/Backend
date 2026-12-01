# Sprint 6 — Paginación y filtros

## Resumen

Se implementó paginación (`limit`/`offset`) y filtros validados en **10 endpoints de listado** del backend. Se agregó un helper compartido (`shared/pagination.py`) y se extendió la respuesta con metadatos de paginación. RBAC, ownership checks, SQL ordering, y lógica de negocio se preservaron sin cambios.

## Endpoints modificados (10 paginados)

| # | Servicio | Endpoint | Auth | Filtros |
|---|----------|----------|------|---------|
| 1 | clientes | GET /api/v1/clientes | Admin | nombre, telefono, activo |
| 2 | clientes | GET /api/v1/usuarios | Admin | rol, activo, correo |
| 3 | clientes | GET /api/v1/roles | Público | activo |
| 4 | catalogo | GET /api/v1/catalogo/mesas | Público | estado, capacidad_min, activa |
| 5 | catalogo | GET /api/v1/catalogo/platillos | Público | disponible, nombre, precio_min, precio_max |
| 6 | catalogo | GET /api/v1/catalogo/horarios | Público | dia_semana, activo |
| 7 | catalogo | GET /api/v1/catalogo/bloqueos | Público | id_mesa, fecha_inicio, fecha_fin |
| 8 | reservas | GET /api/v1/reservas | Admin | estado, id_cliente, id_mesa, fecha_inicio, fecha_fin |
| 9 | reservas | GET /api/v1/reportes/reservas | Admin | (existentes: fecha_inicio, fecha_fin, estado, id_cliente, id_mesa) + limit, offset |
| 10 | notificaciones | GET /api/v1/notificaciones | Auth (admin/client) | tipo, leida, fecha_desde |

**Nota:** `GET /api/v1/reservas/{codigo}/platillos` no tiene paginación ni filtros (cantidad típicamente 1-10 items por reserva).

## Conteo de APIs (aclaración)

El diseño original menciona "8 APIs" y "11 APIs" en diferentes contextos. La implementación real tiene **11 recursos lógicos**: Clientes, Reservas, Mesas, Platillos, Usuarios/Roles, Horarios/Bloqueos, Detalle platillos, Disponibilidad, Reportes, Notificaciones, Auth. Todos están implementados. La discrepancia es de documentación, no de implementación.

## Parámetros de paginación

| Parámetro | Tipo | Default | Min | Max | Inválido |
|-----------|------|---------|-----|-----|----------|
| `limit` | int | 50 | 1 | 200 | HTTP 400 |
| `offset` | int | 0 | 0 | — | HTTP 400 (negativo o no numérico) |

Valores vacíos se tratan como ausentes (default). Valores no numéricos → HTTP 400.

## Formato de respuesta paginada

```json
{
  "data": [...],
  "pagination": {
    "limit": 50,
    "offset": 0,
    "total": 123,
    "has_more": true
  }
}
```

- `data`: lista de resultados (sin cambios vs. versión anterior).
- `pagination.limit`: límite aplicado.
- `pagination.offset`: offset aplicado.
- `pagination.total`: conteo total con los mismos filtros aplicados.
- `pagination.has_more`: `true` si existen más resultados después del offset actual.

**Compatibilidad:** `data` se mantiene idéntico. `pagination` es aditivo. Consumidores que solo lean `data` no se rompen.

## Filtros por endpoint

### Clientes (Admin only)
- `nombre` (string): búsqueda case-insensitive en nombre/apellido (ILIKE)
- `telefono` (string): búsqueda parcial (ILIKE)
- `activo` (bool): true/false

### Usuarios (Admin only)
- `rol` (string): administrador o cliente
- `activo` (bool): true/false
- `correo` (string): búsqueda parcial (ILIKE)

### Roles (Público)
- `activo` (bool): true/false

### Mesas (Público)
- `estado` (string): disponible, ocupada, mantenimiento
- `capacidad_min` (int): ≥ 1
- `activa` (bool): true/false

### Platillos (Público)
- `disponible` (bool): true/false
- `nombre` (string): búsqueda parcial (ILIKE)
- `precio_min` (decimal): ≥ 0
- `precio_max` (decimal): ≥ 0

### Horarios (Público)
- `dia_semana` (int): 1-7 (isoweekday)
- `activo` (bool): true/false

### Bloqueos (Público)
- `id_mesa` (int): ≥ 1
- `fecha_inicio` (date): YYYY-MM-DD, inclusive
- `fecha_fin` (date): YYYY-MM-DD, exclusive (fin < fecha_fin + 1 día)

### Reservas (Admin only)
- `estado` (string): pendiente, aprobada, confirmada, rechazada, cancelada, completada
- `id_cliente` (int): ≥ 1
- `id_mesa` (int): ≥ 1
- `fecha_inicio` (date): YYYY-MM-DD, inclusive
- `fecha_fin` (date): YYYY-MM-DD, inclusive start / exclusive end

### Notificaciones (Auth: admin/client)
- `tipo` (string): reserva_recibida, reserva_confirmada, reserva_cancelada, reserva_modificada
- `leida` (bool): true/false
- `fecha_desde` (date): YYYY-MM-DD

**Ownership (notificaciones):** Para clientes, el filtro de ownership (`id_reserva IN (SELECT r.id_reserva FROM reservas r WHERE r.id_cliente = %s)`) se aplica ANTES de los filtros de query, COUNT y paginación. Admin ve todas.

### Reportes (Admin only)
- Filtros existentes preservados: fecha_inicio, fecha_fin, estado, id_cliente, id_mesa
- Nuevos: limit, offset (paginación sobre la lista de reservas)
- Respuesta: `{"data": {"filtros", "resumen", "reservas", "pagination"}, ...}`
- `resumen.total_reservas` refleja el total filtrado (sin paginación)

## Date boundaries

Todos los filtros de fecha usan límites consistentes:
- **Inclusive start:** `fecha >= fecha_inicio` (o `fecha_hora_inicio >= fecha_inicio::date`)
- **Exclusive end:** `fecha < fecha_fin + 1 día` (cubre todo el día de fecha_fin)

## Seguridad SQL

- Todas las condiciones WHERE son fragmentos estáticos (no interpolación de input del usuario).
- Valores de usuario viajan exclusivamente como parámetros `%s` (patrón F-07).
- COUNT(*) usa exactamente las mismas condiciones WHERE que el SELECT paginado.

## Preservación de RBAC

| Endpoint | Auth (sin cambios) |
|----------|-------------------|
| Clientes, Usuarios | Admin only |
| Roles | Público (preservado) |
| Mesas, Platillos, Horarios, Bloqueos | Público (preservado) |
| Reservas, Reportes | Admin only |
| Notificaciones | Auth (admin/client, ownership preservado) |

## Tests

- **303 passed**, 17 skipped, 0 failed
- 28 tests nuevos en `tests/test_pagination.py`
- Cobertura: default/custom/max/invalid pagination, filtros válidos/inválidos, combinados, empty, offset beyond total, ownership, RBAC, report compatibility

## Limitaciones conocidas

- No hay tests de paginación contra NeonDB real (solo unit tests con mocks).
- `docs/api-integration.md` puede requerir más detalle en futuras iteraciones.