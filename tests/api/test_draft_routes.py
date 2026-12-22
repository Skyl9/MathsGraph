import pytest
from httpx import AsyncClient
from fastapi import status

from tests.utils import auth_headers_for_user


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_create_and_get_draft(async_client: AsyncClient, setup_user_token_admin, setup_test_concept):
    token = setup_user_token_admin["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create draft
    draft_payload = {
        "concept_id": setup_test_concept["id"],
        "draft_data": {"enonce": "Nouvel énoncé", "nom": "Concept test"},
    }

    response = await async_client.post("/drafts/", json=draft_payload, headers=headers)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["success"] is True
    draft_id = data["data"]["id"]

    # Get draft
    response = await async_client.get(f"/drafts/{draft_id}", headers=headers)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["data"]["draft_data"]["enonce"] == "Nouvel énoncé"


@pytest.mark.asyncio
async def test_update_draft(async_client: AsyncClient, setup_user_token_admin, setup_test_concept):
    token = setup_user_token_admin["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create draft
    draft_payload = {"concept_id": setup_test_concept["id"], "draft_data": {"enonce": "Nouvel énoncé"}}
    create_resp = await async_client.post("/drafts/", json=draft_payload, headers=headers)
    draft_id = create_resp.json()["data"]["id"]

    # Update draft
    update_payload = {"draft_data": {"enonce": "Enoncé modifié"}}
    response = await async_client.patch(f"/drafts/{draft_id}", json=update_payload, headers=headers)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["data"]["draft_data"]["enonce"] == "Enoncé modifié"


@pytest.mark.asyncio
async def test_publish_draft(async_client: AsyncClient, setup_user_token_admin, setup_test_concept):
    token = setup_user_token_admin["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    draft_payload = {"concept_id": setup_test_concept["id"], "draft_data": {"enonce": "Enoncé publié via brouillon"}}
    create_resp = await async_client.post("/drafts/", json=draft_payload, headers=headers)
    draft_id = create_resp.json()["data"]["id"]

    response = await async_client.post(f"/drafts/{draft_id}/publish", headers=headers)
    assert response.status_code == status.HTTP_200_OK

    # Verify draft is kept for audit with status='approved'
    get_resp = await async_client.get(f"/drafts/{draft_id}", headers=headers)
    assert get_resp.status_code == status.HTTP_200_OK
    draft_data = get_resp.json()["data"]
    assert draft_data["status"] == "approved"
    assert draft_data["reviewed_by"] is not None
    assert draft_data["reviewed_at"] is not None


@pytest.mark.asyncio
async def test_publish_draft_optimistic_conflict(async_client: AsyncClient, setup_user_token_admin, setup_test_concept):
    token = setup_user_token_admin["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    draft_payload = {
        "concept_id": setup_test_concept["id"],
        "draft_data": {"enonce": "Enoncé en conflit"},
        "base_global_version": 999,
    }
    create_resp = await async_client.post("/drafts/", json=draft_payload, headers=headers)
    assert create_resp.status_code == status.HTTP_200_OK
    draft_id = create_resp.json()["data"]["id"]

    response = await async_client.post(f"/drafts/{draft_id}/publish", headers=headers)
    assert response.status_code == status.HTTP_409_CONFLICT


@pytest.mark.asyncio
async def test_delete_draft(async_client: AsyncClient, setup_user_token_admin, setup_test_concept):
    token = setup_user_token_admin["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    draft_payload = {"concept_id": setup_test_concept["id"], "draft_data": {"enonce": "A supprimer"}}
    create_resp = await async_client.post("/drafts/", json=draft_payload, headers=headers)
    draft_id = create_resp.json()["data"]["id"]

    response = await async_client.delete(f"/drafts/{draft_id}", headers=headers)
    assert response.status_code == status.HTTP_200_OK

    get_resp = await async_client.get(f"/drafts/{draft_id}", headers=headers)
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.asyncio
async def test_draft_isolation_between_two_users_and_anonymous(
    async_client: AsyncClient, user_factory, concept_factory
):
    owner = await user_factory(role="user")
    other = await user_factory(role="user")
    concept = await concept_factory()

    owner_headers = auth_headers_for_user(owner)
    other_headers = auth_headers_for_user(other)

    create_resp = await async_client.post(
        "/drafts/",
        json={"concept_id": concept.id, "draft_data": {"enonce": "Brouillon privé"}},
        headers=owner_headers,
    )
    assert create_resp.status_code == status.HTTP_200_OK
    draft_id = create_resp.json()["data"]["id"]

    # Anonyme refusé
    assert (await async_client.get(f"/drafts/{draft_id}")).status_code == status.HTTP_401_UNAUTHORIZED

    # Tiers refusé sur toutes les opérations sans effet persisté
    assert (
        await async_client.get(f"/drafts/{draft_id}", headers=other_headers)
    ).status_code == status.HTTP_403_FORBIDDEN
    assert (
        await async_client.patch(
            f"/drafts/{draft_id}",
            json={"draft_data": {"enonce": "Altéré"}},
            headers=other_headers,
        )
    ).status_code == status.HTTP_403_FORBIDDEN
    assert (
        await async_client.post(f"/drafts/{draft_id}/publish", headers=other_headers)
    ).status_code == status.HTTP_403_FORBIDDEN
    assert (
        await async_client.delete(f"/drafts/{draft_id}", headers=other_headers)
    ).status_code == status.HTTP_403_FORBIDDEN

    # Le propriétaire conserve son brouillon intact
    owner_get = await async_client.get(f"/drafts/{draft_id}", headers=owner_headers)
    assert owner_get.status_code == status.HTTP_200_OK
    assert owner_get.json()["data"]["draft_data"]["enonce"] == "Brouillon privé"
    assert owner_get.json()["data"]["status"] == "draft"
