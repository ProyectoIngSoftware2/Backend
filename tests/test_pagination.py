"""Sprint 6 pagination and filter tests.

Unit tests for the new pagination (limit/offset) and filter parameters
added to list endpoints. All tests run in-process with faked database
access (no network, no real database writes).
"""

from fastapi.testclient import TestClient

from services.catalogo.app import main as catalogo_main
from services.clientes.app import main as clientes_main
from services.notificaciones.app import main as notificaciones_main
from services.reservas.app import main as reservas_main

# ---------------------------------------------------------------------------
# Pagination: default, custom, max, invalid, offset
# ---------------------------------------------------------------------------


def test_pagination_default_limit_offset(patch_service_db, admin_headers):
    """Default pagination returns limit=50, offset=0."""
    patch_service_db(clientes_main, one_results=[{"total": 3}], all_results=[[{"id_cliente": 1}, {"id_cliente": 2}, {"id_cliente": 3}]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["data"]) == 3
    assert body["pagination"]["limit"] == 50
    assert body["pagination"]["offset"] == 0
    assert body["pagination"]["total"] == 3
    assert body["pagination"]["has_more"] is False


def test_pagination_custom_limit_offset(patch_service_db, admin_headers):
    """Custom limit/offset returns correct slice."""
    patch_service_db(clientes_main, one_results=[{"total": 10}], all_results=[[{"id_cliente": 3}, {"id_cliente": 4}]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=2&offset=2", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["data"]) == 2
    assert body["pagination"]["limit"] == 2
    assert body["pagination"]["offset"] == 2
    assert body["pagination"]["total"] == 10
    assert body["pagination"]["has_more"] is True


def test_pagination_max_limit(patch_service_db, admin_headers):
    """limit=200 is accepted."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=200", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["pagination"]["limit"] == 200


def test_pagination_limit_too_high(patch_service_db, admin_headers):
    """limit=201 returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=201", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_limit_zero(patch_service_db, admin_headers):
    """limit=0 returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=0", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_limit_negative(patch_service_db, admin_headers):
    """limit=-1 returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=-1", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_offset_negative(patch_service_db, admin_headers):
    """offset=-1 returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?offset=-1", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_limit_non_numeric(patch_service_db, admin_headers):
    """limit=abc returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=abc", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_offset_non_numeric(patch_service_db, admin_headers):
    """offset=abc returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?offset=abc", headers=admin_headers)
    assert response.status_code == 400


def test_pagination_empty_results(patch_service_db, admin_headers):
    """Empty table returns empty data with total=0."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == []
    assert body["pagination"]["total"] == 0
    assert body["pagination"]["has_more"] is False


def test_pagination_offset_beyond_total(patch_service_db, admin_headers):
    """Offset beyond total returns empty data."""
    patch_service_db(clientes_main, one_results=[{"total": 5}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=10&offset=100", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == []
    assert body["pagination"]["has_more"] is False


def test_pagination_has_more_calculation(patch_service_db, admin_headers):
    """has_more is True when more rows exist."""
    patch_service_db(clientes_main, one_results=[{"total": 10}], all_results=[[{"id_cliente": 1}]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=1&offset=0", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["data"]) == 1
    assert body["pagination"]["has_more"] is True


# ---------------------------------------------------------------------------
# Filters: valid and invalid
# ---------------------------------------------------------------------------


def test_filter_clientes_nombre(patch_service_db, admin_headers):
    """Filter by nombre returns matching customers."""
    patch_service_db(clientes_main, one_results=[{"total": 1}], all_results=[[{"id_cliente": 1, "nombre": "Juan"}]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?nombre=Juan", headers=admin_headers)
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


def test_filter_clientes_activo_invalid(patch_service_db, admin_headers):
    """Invalid activo value returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?activo=maybe", headers=admin_headers)
    assert response.status_code == 400


def test_filter_usuarios_rol_invalid(patch_service_db, admin_headers):
    """Invalid rol returns 400."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/usuarios?rol=superadmin", headers=admin_headers)
    assert response.status_code == 400


def test_filter_mesas_estado(patch_service_db):
    """Filter mesas by estado (public)."""
    patch_service_db(catalogo_main, one_results=[{"total": 1}], all_results=[[{"id_mesa": 1, "estado": "disponible"}]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/mesas?estado=disponible")
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


def test_filter_mesas_capacidad_min_invalid(patch_service_db):
    """Invalid capacidad_min returns 400."""
    patch_service_db(catalogo_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/mesas?capacidad_min=0")
    assert response.status_code == 400


def test_filter_platillos_precio_range(patch_service_db):
    """Filter platillos by price range (public)."""
    patch_service_db(catalogo_main, one_results=[{"total": 1}], all_results=[[{"id_platillo": 1, "precio": 100.0}]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/platillos?precio_min=50&precio_max=150")
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


def test_filter_horarios_dia_semana_invalid(patch_service_db):
    """Invalid dia_semana returns 400."""
    patch_service_db(catalogo_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/horarios?dia_semana=8")
    assert response.status_code == 400


def test_filter_bloqueos_fecha_invalid(patch_service_db):
    """Invalid fecha returns 400."""
    patch_service_db(catalogo_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/bloqueos?fecha_inicio=not-a-date")
    assert response.status_code == 400


def test_filter_reservas_estado_invalid(patch_service_db, admin_headers):
    """Invalid estado returns 400."""
    patch_service_db(reservas_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(reservas_main.app) as client:
        response = client.get("/api/v1/reservas?estado=invalid_state", headers=admin_headers)
    assert response.status_code == 400


def test_filter_reservas_combined(patch_service_db, admin_headers):
    """Combined filters + pagination."""
    patch_service_db(reservas_main, one_results=[{"total": 2}], all_results=[[{"id_reserva": 1}, {"id_reserva": 2}]])
    with TestClient(reservas_main.app) as client:
        response = client.get("/api/v1/reservas?estado=pendiente&limit=5&offset=0", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["data"]) == 2
    assert body["pagination"]["total"] == 2


# ---------------------------------------------------------------------------
# RBAC preservation
# ---------------------------------------------------------------------------


def test_pagination_rbac_clientes_admin_only(patch_service_db, client_headers):
    """Clientes list requires admin (403 for client)."""
    patch_service_db(clientes_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(clientes_main.app) as client:
        response = client.get("/api/v1/clientes?limit=10", headers=client_headers)
    assert response.status_code == 403


def test_pagination_rbac_reservas_admin_only(patch_service_db, client_headers):
    """Reservas list requires admin (403 for client)."""
    patch_service_db(reservas_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(reservas_main.app) as client:
        response = client.get("/api/v1/reservas?limit=10", headers=client_headers)
    assert response.status_code == 403


def test_pagination_public_endpoints_no_auth(patch_service_db):
    """Public endpoints work without auth."""
    patch_service_db(catalogo_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(catalogo_main.app) as client:
        response = client.get("/api/v1/catalogo/mesas?limit=10")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# Notifications ownership
# ---------------------------------------------------------------------------


def test_notifications_ownership_before_count(patch_service_db, client_headers):
    """Client notifications are filtered by ownership before COUNT."""
    patch_service_db(notificaciones_main, one_results=[{"total": 0}], all_results=[[]])
    with TestClient(notificaciones_main.app) as client:
        response = client.get("/api/v1/notificaciones", headers=client_headers)
    assert response.status_code == 200
    # Verify the SQL includes the ownership subquery
    executed = patch_service_db.last_connection.executed
    # First query is COUNT
    assert "id_cliente" in executed[0][0] or "reservas r" in executed[0][0]


# ---------------------------------------------------------------------------
# Report compatibility
# ---------------------------------------------------------------------------


def test_report_pagination_compatibility(patch_service_db, admin_headers):
    """Report still returns filtros, resumen, reservas + pagination."""
    rows = [{"id_reserva": 1, "codigo_reserva": "R1", "estado": "confirmada"}]
    counts = [{"estado": "confirmada", "total": 1}]
    patch_service_db(reservas_main, one_results=[{"total": 1}], all_results=[rows, counts])
    with TestClient(reservas_main.app) as client:
        response = client.get("/api/v1/reportes/reservas", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()["data"]
    assert "filtros" in body
    assert "resumen" in body
    assert "reservas" in body
    assert "pagination" in body
    assert body["pagination"]["limit"] == 50


def test_report_existing_filters_preserved(patch_service_db, admin_headers):
    """Report filters still work with pagination."""
    rows = []
    counts = []
    patch_service_db(reservas_main, one_results=[{"total": 0}], all_results=[rows, counts])
    with TestClient(reservas_main.app) as client:
        response = client.get("/api/v1/reportes/reservas?estado=pendiente", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["filtros"]["estado"] == "pendiente"