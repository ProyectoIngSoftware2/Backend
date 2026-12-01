# Sprint 6 — Paginación y filtros

## Implementación

- Paginación (limit/offset) en 9 endpoints de listado
- Filtros validados en todos los list endpoints
- Helper compartido: `shared/pagination.py`
- Respuesta extendida: `{"data": [...], "pagination": {"limit", "offset", "total", "has_more"}}`

## Endpoints modificados (9 paginados + 1 sin paginación)

| # | Servicio | Endpoint | Paginación | Filtros |
|---|----------|----------|------------|---------|
| 1 | clientes | GET /api/v1/clientes | Sí | nombre, telefono, activo |
| 2 | clientes | GET /api/v1/usuarios | Sí | rol, activo, correo |
| 3 | clientes | GET /api/v1/roles | Sí | activo |
| 4 | catalogo | GET /api/v1/catalogo/mesas | Sí | estado, capacidad_min, activa |
| 5 | catalogo | GET /api/v1/catalogo/platillos | Sí | disponible, nombre, precio_min, precio_max |
| 6 | catalogo | GET /api/v1/catalogo/horarios | Sí | dia_semana, activo |
| 7 | catalogo | GET /api/v1/catalogo/bloqueos | Sí | id_mesa, fecha_inicio, fecha_fin |
| 8 | reservas | GET /api/v1/reservas | Sí | estado, id_cliente, id_mesa, fecha_inicio, fecha_fin |
| 9 | reservas | GET /api/v1/reportes/reservas | Sí | (existentes) + limit, offset |
| 10 | notificaciones | GET /api/v1/notificaciones | Sí | tipo, leida, fecha_desde |

**Nota sobre conteo de APIs:** El diseño original menciona "8 APIs" y "11 APIs" en diferentes contextos. La implementación real tiene 11 recursos lógicos (Clientes, Reservas, Mesas, Platillos, Usuarios/Roles, Horarios/Bloqueos, Detalle platillos, Disponibilidad, Reportes, Notificaciones, Auth). La discrepancia es de documentación, no de implementación. Todos los recursos están implementados.

`GET /api/v1/reservas/{codigo}/platillos` no tiene paginación (cantidad típicamente 1-10 items).

## Parámetros comunes

- `limit`: default 50, max 200, min 1
- `offset`: default 0, min 0
- Inválidos → HTTP 400

## Tests

- 275 passed, 17 skipped, 0 failed
