import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ConceptView
from tests.utils import create_headers_token


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_stats(async_client: AsyncClient, setup_test_concept):
    concept_id = setup_test_concept["id"]
    response = await async_client.get("/statistics/concepts/" + str(concept_id))
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True

    assert "data" in data
    data = data["data"]
    assert data["total_views"] == 0
    assert data["unique_viewers"] == 0


@pytest.mark.asyncio
async def test_add_and_get_concept_views_aggregated(
    async_client: AsyncClient,
    db_session: AsyncSession,
    setup_test_concept,
    setup_user_token_admin,
):
    concept_id = setup_test_concept["id"]

    # 1. Vue anonyme
    res_anon = await async_client.post(f"/statistics/concepts/{concept_id}")
    assert res_anon.status_code == 201

    # 2. Vue authentifiée
    headers = create_headers_token(setup_user_token_admin)
    res_auth = await async_client.post(f"/statistics/concepts/{concept_id}", headers=headers)
    assert res_auth.status_code == 201

    # Vérifier la lecture agrégée
    res_get = await async_client.get(f"/statistics/concepts/{concept_id}")
    assert res_get.status_code == 200
    stats = res_get.json()["data"]
    assert stats["total_views"] == 2
    assert stats["unique_viewers"] == 1

    # Vérifier qu'une seule ligne journalière existe en BDD
    rows = (await db_session.execute(select(ConceptView).where(ConceptView.concept_id == concept_id))).scalars().all()
    assert len(rows) == 1
    assert rows[0].view_count == 2
    assert rows[0].auth_view_count == 1


@pytest.mark.asyncio
async def test_get_stats_not_found(async_client: AsyncClient):
    false_concept_id = 99999
    response = await async_client.get("/statistics/concepts/" + str(false_concept_id))
    assert response.status_code == 404
    data = response.json()
    assert data["success"] is False
    assert "Concept not found" in data["error"]
