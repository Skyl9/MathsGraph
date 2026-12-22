import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from tests.utils import create_headers_token


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_comments_empty(async_client: AsyncClient, setup_test_concept):
    """
    Teste la récupération des commentaires pour un concept sans commentaires.
    """
    concept_id = setup_test_concept["id"]
    response = await async_client.get(f"/comments/{concept_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"] == []


@pytest.mark.asyncio
async def test_get_comments_with_data(
    async_client: AsyncClient, db_session: AsyncSession, setup_test_comment, setup_test_concept
):
    """
    Teste la récupération des commentaires pour un concept avec des données.
    """
    concept_id = setup_test_concept["id"]
    response = await async_client.get(f"/comments/{concept_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["data"]) >= 1
    assert data["data"][0]["content"] == setup_test_comment["content"]

    query = select(User.username).where(User.id == setup_test_comment["user_id"])
    result = await db_session.execute(query)
    username = result.scalar_one_or_none()
    assert username is not None
    assert data["data"][0]["username"] == username


# Tests pour la route POST /comments/add/{concept_id}
@pytest.mark.asyncio
async def test_post_comment_success(async_client: AsyncClient, setup_test_concept, setup_user_token_admin):
    """
    Teste l'ajout réussi d'un commentaire.
    """
    headers = create_headers_token(setup_user_token_admin)
    concept_id = setup_test_concept["id"]
    comment_data = {
        "content": "This is a new comment via API.",
        "username": "admin",
        "parent_id": None,
        "field": "general",
    }
    response = await async_client.post(f"/comments/{concept_id}", json=comment_data, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["success"] is True

    # Vérifier que le commentaire est bien là en le récupérant
    get_response = await async_client.get(f"/comments/{concept_id}")
    get_data = get_response.json()
    assert any(c["content"] == comment_data["content"] and c["username"] == "admin" for c in get_data["data"])


@pytest.mark.asyncio
async def test_post_comment_invalid_concept_id(async_client: AsyncClient, setup_user_token_admin):
    """
    Teste l'ajout d'un commentaire avec un concept_id inexistant.
    """
    headers = create_headers_token(setup_user_token_admin)
    invalid_concept_id = 99999
    comment_data = {
        "content": "Comment for non-existent concept.",
        "username": "admin",
        "parent_id": None,
        "field": "demonstration",
    }
    response = await async_client.post(f"/comments/{invalid_concept_id}", json=comment_data, headers=headers)
    assert response.status_code == 404
    data = response.json()
    assert data["success"] is False
    assert "error" in data


@pytest.mark.asyncio
async def test_post_comment_unauthorized(async_client: AsyncClient, setup_test_concept):
    """
    Teste l'ajout d'un commentaire sans authentification.
    """
    concept_id = setup_test_concept["id"]
    comment_data = {
        "content": "Unauthorized comment.",
        "username": "someuser",
        "parent_id": None,
        "field": "enonce",
    }
    response = await async_client.post(f"/comments/{concept_id}", json=comment_data)
    assert response.status_code == 401


# Tests pour la route PATCH /comments/update/{comment_id}
@pytest.mark.asyncio
async def test_patch_comment_success(async_client: AsyncClient, setup_test_comment, setup_user_token_admin):
    """
    Teste la mise à jour réussie d'un commentaire.
    """
    headers = create_headers_token(setup_user_token_admin)
    comment_id = setup_test_comment["id"]
    updated_content = "Updated content from API."
    update_data = {"content": updated_content}
    response = await async_client.patch(f"/comments/{comment_id}", json=update_data, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"] is None

    # Vérifier que le commentaire a été mis à jour
    get_response = await async_client.get(f"/comments/{setup_test_comment['concept_id']}")
    get_data = get_response.json()
    assert any(c["id"] == comment_id and c["content"] == updated_content for c in get_data["data"])


@pytest.mark.asyncio
async def test_patch_comment_unauthorized(async_client: AsyncClient, setup_test_comment):
    """
    Teste la mise à jour d'un commentaire sans authentification.
    """
    comment_id = setup_test_comment["id"]
    response = await async_client.patch(f"/comments/{comment_id}", json={"content": "Unauthorized update"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_patch_comment_not_found(async_client: AsyncClient, setup_user_token_admin):
    """
    Teste la mise à jour d'un commentaire inexistant.
    """
    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.patch("/comments/99999", json={"content": "Non existent"}, headers=headers)
    assert response.status_code == 404
    data = response.json()
    assert data["success"] is False
    assert "Commentaire introuvable ou supprimé" in data["error"]


# Tests pour la route DELETE /comments/delete/{comment_id}
@pytest.mark.asyncio
async def test_delete_comment_success(async_client: AsyncClient, setup_test_comment, setup_user_token_admin):
    """
    Teste la suppression réussie d'un commentaire.
    """
    headers = create_headers_token(setup_user_token_admin)
    comment_id = setup_test_comment["id"]
    concept_id = setup_test_comment["concept_id"]

    response = await async_client.delete(f"/comments/{comment_id}", headers=headers)
    assert response.status_code == 204
    # Vérifier que le commentaire est maintenant marqué comme supprimé (et donc non visible via get)
    get_response = await async_client.get(f"/comments/{concept_id}")
    get_data = get_response.json()
    assert not any(c["id"] == comment_id for c in get_data["data"])


@pytest.mark.asyncio
async def test_delete_comment_unauthorized(async_client: AsyncClient, setup_test_comment):
    """
    Teste la suppression d'un commentaire sans authentification.
    """
    comment_id = setup_test_comment["id"]
    response = await async_client.delete(f"/comments/{comment_id}")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_delete_comment_not_found(async_client: AsyncClient, setup_user_token_admin):
    """
    Teste la suppression d'un commentaire inexistant.
    """
    headers = create_headers_token(setup_user_token_admin)
    response = await async_client.delete("/comments/99999", headers=headers)
    assert response.status_code == 404
    data = response.json()
    assert data["success"] is False
    assert "Commentaire introuvable" in data["error"]


@pytest.mark.asyncio
async def test_delete_comment_already_deleted(async_client: AsyncClient, setup_test_comment, setup_user_token_admin):
    """
    Teste la suppression d'un commentaire déjà supprimé.
    """
    headers = create_headers_token(setup_user_token_admin)
    comment_id = setup_test_comment["id"]
    # Supprimer une première fois
    await async_client.delete(f"/comments/{comment_id}", headers=headers)

    # Tenter de supprimer une deuxième fois
    second_delete_response = await async_client.delete(f"/comments/{comment_id}", headers=headers)
    assert second_delete_response.status_code == 404
    data = second_delete_response.json()
    assert data["success"] is False
    assert "Commentaire déjà supprimé" in data["error"]


@pytest.mark.asyncio
async def test_get_recent_comments_route_success(async_client: AsyncClient, setup_test_comment):
    """
    Teste la récupération des commentaires récents.
    """
    response = await async_client.get("/comments/recent")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["data"]) >= 1
    assert data["data"][0]["content"] == setup_test_comment["content"]


@pytest.mark.asyncio
async def test_post_comment_invalid_field_rejected(
    async_client: AsyncClient, setup_test_concept, setup_user_token_admin
):
    """Vérifie que les valeurs de field hors nomenclature UI/Lean sont rejetées."""
    headers = create_headers_token(setup_user_token_admin)
    concept_id = setup_test_concept["id"]
    response = await async_client.post(
        f"/comments/{concept_id}",
        json={"content": "Bad field", "username": "admin", "parent_id": None, "field": "unknown_field"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_resolve_and_reopen_comment(async_client: AsyncClient, setup_test_comment, setup_user_token_admin):
    """Vérifie la résolution et réouverture d'un commentaire (is_resolved, resolved_by, resolved_at)."""
    headers = create_headers_token(setup_user_token_admin)
    comment_id = setup_test_comment["id"]
    concept_id = setup_test_comment["concept_id"]

    res_resolve = await async_client.patch(
        f"/comments/{comment_id}",
        json={"is_resolved": True},
        headers=headers,
    )
    assert res_resolve.status_code == 200

    res_list = await async_client.get(f"/comments/{concept_id}")
    target = next(c for c in res_list.json()["data"] if c["id"] == comment_id)
    assert target["is_resolved"] is True
    assert target["resolved_by"] is not None
    assert target["resolved_at"] is not None

    res_reopen = await async_client.patch(
        f"/comments/{comment_id}",
        json={"is_resolved": False},
        headers=headers,
    )
    assert res_reopen.status_code == 200
    res_list_2 = await async_client.get(f"/comments/{concept_id}")
    target_2 = next(c for c in res_list_2.json()["data"] if c["id"] == comment_id)
    assert target_2["is_resolved"] is False
    assert target_2["resolved_by"] is None
    assert target_2["resolved_at"] is None
