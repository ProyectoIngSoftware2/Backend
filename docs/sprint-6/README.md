# Sprint 6 — Paginación y filtros

## Implementación

- Paginación (limit/offset) en 9 endpoints de listado
- Filtros validados en todos los list endpoints
- Helper compartido: `shared/pagination.py`
- Respuesta extendida: `{"data": [...], "pagination": {"limit", "offset", "total", "has_more"}}`

## Endpoints modificados

| Servicio | Endpoint | Filtros |
|----------|----------|---------|
| clientes | GET /api/v1/clientes | nombre, telefono, activo |
| clientes | GET /api/v1/usuarios | rol, activo, correo |
| clientes | GET /api/v1/roles | activo |
| catalogo | GET /api/v1/catalogo/mesas | estado, capacidad_min, activa |
| catalogo | GET /api/v1/catalogo/platillos | disponible, nombre, precio_min, precio_max |
| catalogo | GET /api/v1/catalogo/horarios | dia_semana, activo |
| catalogo | GET /api/v1/catalogo/bloqueos | id_mesa, fecha_inicio, fecha_fin |
| reservas | GET /api/v1/reservas | estado, id_cliente, id_mesa, fecha_inicio, fecha_fin |
| reservas | GET /api/v1/reportes/reservas | (existentes) + limit, offset |
| notificaciones | GET /api/v1/notificaciones | tipo, leida, fecha_desde |

## Parámetros comunes

- `limit`: default 50, max 200, min 1
- `offset`: default 0, min 0
- Inválidos → HTTP 400

## Tests

- 275 passed, 17 skipped, 0 failed
