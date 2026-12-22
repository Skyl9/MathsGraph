import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Type
from tests.utils import auth_headers_for_user, create_headers_token


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_stats(
    async_client: AsyncClient,
    setup_test_user,
    setup_test_concept,
    setup_test_categorie,
    setup_test_mathematicien,
    setup_user_token_admin,
):
    """
    Test la route /admin/stats pour s'assurer qu'elle retourne les statistiques correctes.
    """
    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.get("/admin/stats", headers=headers)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    stats = data["data"]

    # Vérifie les clés attendues retournées par admin_service.py's get_stats
    expected_keys = ["users", "favorites", "concepts", "categories", "mathematicien"]
    for key in expected_keys:
        assert key in stats, f"La clé '{key}' n'a pas été trouvée dans la réponse des statistiques."

    # Vérifie les décomptes (au moins 1 pour les fixtures de configuration)
    assert stats["users"] >= 1
    assert stats["concepts"] >= 1
    assert stats["categories"] >= 1
    assert stats["mathematicien"] >= 1


@pytest.mark.asyncio
async def test_get_users_admin_route(async_client: AsyncClient, setup_test_user, setup_user_token_admin):
    """
    Test la route /admin/users pour s'assurer qu'elle retourne une liste d'utilisateurs.
    """
    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.get("/admin/users", headers=headers)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    users = data["data"]

    assert isinstance(users, list)
    assert len(users) >= 1

    # Vérifie si l'utilisateur de test est présent dans la liste retournée
    found_user = False
    for user in users:
        if user.get("email") == setup_test_user["email"]:
            found_user = True
            assert user.get("username") == setup_test_user["username"]
            assert user.get("role") == setup_test_user["role"]
            assert user.get("is_active") == setup_test_user["is_active"]
            break
    assert found_user, "L'utilisateur de test n'a pas été trouvé dans la réponse de /admin/users."


@pytest.mark.asyncio
async def test_get_concepts_admin_route(
    db_session: AsyncSession, async_client: AsyncClient, setup_test_concept, setup_user_token_admin
):
    """
    Test la route /admin/contents pour s'assurer qu'elle retourne une liste de concepts avec des détails d'administration.
    """
    headers = create_headers_token(setup_user_token_admin)

    response = await async_client.get("/admin/contents", headers=headers)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    concepts = data["data"]

    assert isinstance(concepts, list)
    assert len(concepts) >= 1

    # Vérifie si le concept de test est présent dans la liste retournée
    found_concept = False
    for concept in concepts:
        if concept.get("nom") == setup_test_concept["nom"]:
            found_concept = True
            # On vérifie le type via SQLAlchemy
            query = select(Type).where(Type.name == concept.get("type"))
            result = await db_session.execute(query)
            type_obj = result.scalars().first()
            assert type_obj is not None
            assert type_obj.id == setup_test_concept["type_id"]
            break
    assert found_concept, "Le concept de test n'a pas été trouvé dans la réponse de /admin/contents."


@pytest.mark.asyncio
async def test_recalculate_graph_layout(
    db_session: AsyncSession, async_client: AsyncClient, setup_test_concept, setup_user_token_admin
):
    """
    Test la route POST /admin/recalculate-graph pour s'assurer qu'elle calcule
    et sauvegarde bien les 3 dispositions physique, arbre et timeline (sans grille).
    """
    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.post("/admin/recalculate-graph", headers=headers)
    assert response.status_code == 201

    data = response.json()
    assert data["success"] is True
    assert data["data"] == "Graphe recalculé avec succès"

    # On vérifie en base que les positions ont bien été générées pour le concept
    from app.db.models import Position

    stmt = select(Position).where(Position.concept_id == setup_test_concept["id"])
    result = await db_session.execute(stmt)
    positions = result.scalars().all()

    # Il doit y avoir les 3 vues calculées : physique, arbre, timeline (grille est calculée côté client)
    vues = [pos.vue for pos in positions]
    assert "grille" not in vues
    assert "physique" in vues
    assert "arbre" in vues
    assert "timeline" in vues


@pytest.mark.asyncio
async def test_get_analytics_success(async_client: AsyncClient, db_session: AsyncSession, setup_user_token_admin):
    """
    Teste la récupération des statistiques API de l'admin depuis api_metrics_daily.
    """
    from datetime import datetime, timezone
    from app.db.models import ApiMetricDaily

    today = datetime.now(timezone.utc).date()
    db_session.add_all(
        [
            ApiMetricDaily(
                metric_date=today,
                method="GET",
                endpoint="/concepts",
                hits=10,
                error_count=1,
                total_duration_ms=250.0,
            ),
            ApiMetricDaily(
                metric_date=today,
                method="POST",
                endpoint="/concepts",
                hits=5,
                error_count=0,
                total_duration_ms=100.0,
            ),
        ]
    )
    await db_session.flush()

    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.get("/admin/analytics", headers=headers)
    assert response.status_code == 200

    data = response.json()
    assert data["success"] is True
    analytics = data["data"]
    assert analytics["daily_hits"] >= 15
    assert isinstance(analytics["top_routes"], list)
    assert any(
        r["method"] == "GET" and r["endpoint"] == "/concepts" and r["total_hits"] >= 10 and r["avg_duration"] == 25.0
        for r in analytics["top_routes"]
    )
    assert any(w["date"] == str(today) and w["hits"] >= 15 for w in analytics["weekly_hits"])


@pytest.mark.asyncio
async def test_middleware_metrics_route_template_and_exclusions(
    async_client: AsyncClient, setup_test_concept, setup_user_token_admin
):
    """Vérifie que le middleware agrège sur le template de route et exclut sondes/OPTIONS/polling."""
    from unittest.mock import AsyncMock, patch

    with patch("app.main.upsert_api_metric_daily", new_callable=AsyncMock) as mock_upsert:
        await async_client.get("/health")
        await async_client.get("/db-health")
        await async_client.options("/concepts")
        headers = create_headers_token(setup_user_token_admin)
        await async_client.get("/admin/analytics", headers=headers)
        await async_client.get("/notifications", headers=headers)
        assert mock_upsert.call_count == 0

        concept_id = setup_test_concept["id"]
        await async_client.get(f"/concepts/{concept_id}")
        mock_upsert.assert_called_once()
        assert mock_upsert.call_args.kwargs["endpoint"] == "/concepts/{concept_id}"
        assert mock_upsert.call_args.kwargs["method"] == "GET"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/admin/stats"),
        ("GET", "/admin/users"),
        ("GET", "/admin/contents"),
        ("GET", "/admin/analytics"),
        ("POST", "/admin/recalculate-graph"),
    ],
)
@pytest.mark.parametrize("actor,expected_status", [("anonymous", 401), ("user", 403)])
async def test_admin_routes_reject_anonymous_and_standard_user(
    async_client: AsyncClient,
    user_factory,
    method: str,
    path: str,
    actor: str,
    expected_status: int,
):
    headers = {}
    if actor == "user":
        user = await user_factory(role="user")
        headers = auth_headers_for_user(user)

    response = await async_client.request(method, path, headers=headers)
    assert response.status_code == expected_status
