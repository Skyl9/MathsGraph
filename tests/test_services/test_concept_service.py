import pytest
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Concept, ConceptVersion, Changeset, Source, concepts_sources
from app.services.concept_service import ConceptService
from app.schemas.concept import ConceptCreate, RollbackConcept
from app.schemas import UpdateConceptDict
from app.core.exceptions import NotFoundException, ConflictException


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_concept_info_success(db_session: AsyncSession, setup_full_test_concept):
    service = ConceptService(db_session)
    concept_id = setup_full_test_concept["concept"]["id"]
    result = await service.get_concept_info(concept_id)
    assert result["id"] == concept_id
    assert result["nom"] == setup_full_test_concept["concept"]["nom"]
    assert len(result["aliases"]) == 2
    assert len(result["sources"]) == 1
    assert len(result["relations"]) == 1


@pytest.mark.asyncio
async def test_get_concept_info_not_found(db_session: AsyncSession):
    service = ConceptService(db_session)
    with pytest.raises(NotFoundException, match="Concept non trouvé"):
        await service.get_concept_info(999999)


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_create_concept_success(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_user, setup_test_type
):
    service = ConceptService(db_session)
    data = ConceptCreate(
        nom="Nouveau Concept", enonce="Ceci est un énoncé", demonstration="Une démo", type=setup_test_type["type"]
    )
    result = await service.create_concept(data, setup_test_user["username"])
    assert result["nom"] == "Nouveau Concept"
    assert "id" in result
    mock_invalidate.assert_called_once()


@pytest.mark.asyncio
async def test_create_concept_conflict(db_session: AsyncSession, setup_test_concept, setup_test_user):
    service = ConceptService(db_session)
    data = ConceptCreate(nom=setup_test_concept["nom"], enonce="Ceci est un énoncé")
    with pytest.raises(ConflictException, match="Un concept avec ce nom existe déjà."):
        await service.create_concept(data, setup_test_user["username"])


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_update_concept_success(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_concept, setup_test_user
):
    service = ConceptService(db_session)
    update_data = UpdateConceptDict(field="enonce", value="Nouvel énoncé test", username=setup_test_user["username"])
    await service.updateConcept(setup_test_concept["id"], update_data)

    info = await service.get_concept_info(setup_test_concept["id"])
    assert info["enonce"] == "Nouvel énoncé test"
    mock_invalidate.assert_called_once()
    mock_redis_delete.assert_called_once()


@pytest.mark.asyncio
async def test_update_concept_not_found(db_session: AsyncSession, setup_test_user):
    service = ConceptService(db_session)
    update_data = UpdateConceptDict(field="enonce", value="Nouvel énoncé test", username=setup_test_user["username"])
    with pytest.raises(NotFoundException, match="Concept non trouvé"):
        await service.updateConcept(999999, update_data)


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_rollback_history_success(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_concept, setup_test_user
):
    service = ConceptService(db_session)

    # Update first to create a history version
    update_data = UpdateConceptDict(field="enonce", value="Modifié", username=setup_test_user["username"])
    await service.updateConcept(setup_test_concept["id"], update_data)

    history = await service.get_concept_versions(setup_test_concept["id"])
    assert len(history) > 0
    target_version = next((v for v in history if v.field_modified == "enonce" and v.new_value == "Modifié"), None)
    assert target_version is not None

    rollback_data = RollbackConcept(
        version_number=target_version.version_number,
        field_modified=target_version.field_modified,
        username=setup_test_user["username"],
    )

    await service.rollback_history(setup_test_concept["id"], rollback_data)

    info = await service.get_concept_info(setup_test_concept["id"])
    assert info["enonce"] == target_version.old_value


@pytest.mark.asyncio
async def test_rollback_history_not_found(db_session: AsyncSession, setup_test_user):
    service = ConceptService(db_session)
    rollback_data = RollbackConcept(version_number=999, field_modified="enonce", username=setup_test_user["username"])
    with pytest.raises(NotFoundException, match="Version non trouvée"):
        await service.rollback_history(999999, rollback_data)


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_apply_concept_changeset_atomic_multi_fields(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_concept, setup_test_user
):
    service = ConceptService(db_session)
    concept_id = setup_test_concept["id"]

    changeset = await service.apply_concept_changeset(
        concept_id=concept_id,
        changes={"enonce": "Énoncé lot", "demonstration": "Démo lot"},
        username=setup_test_user["username"],
        edit_source="mcp",
        summary="Lot MCP",
        base_global_version=0,
    )

    assert changeset.id is not None
    assert changeset.edit_source == "mcp"

    info = await service.get_concept_info(concept_id)
    assert info["enonce"] == "Énoncé lot"
    assert info["demonstration"] == "Démo lot"

    versions = (
        (await db_session.execute(select(ConceptVersion).where(ConceptVersion.changeset_id == changeset.id)))
        .scalars()
        .all()
    )
    assert len(versions) == 2
    assert {v.field_modified for v in versions} == {"enonce", "demonstration"}
    mock_invalidate.assert_called_once()
    mock_redis_delete.assert_called_once()


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_apply_concept_changeset_rollback_on_last_field_error(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_concept, setup_test_user
):
    service = ConceptService(db_session)
    concept_id = setup_test_concept["id"]
    original_enonce = setup_test_concept["enonce"]

    # Le dernier champ ("sources") référence une source inexistante -> doit annuler tout le changeset
    with pytest.raises(NotFoundException, match="Source 999999 introuvable"):
        await service.apply_concept_changeset(
            concept_id=concept_id,
            changes={"enonce": "Ne doit pas persister", "sources": [{"id": 999999}]},
            username=setup_test_user["username"],
            edit_source="mcp",
        )

    info = await service.get_concept_info(concept_id)
    assert info["enonce"] == original_enonce

    changesets = (await db_session.execute(select(Changeset).where(Changeset.concept_id == concept_id))).scalars().all()
    assert changesets == []
    mock_invalidate.assert_not_called()
    mock_redis_delete.assert_not_called()


@pytest.mark.asyncio
async def test_apply_concept_changeset_optimistic_conflict(
    db_session: AsyncSession, setup_test_concept, setup_test_user
):
    service = ConceptService(db_session)
    with pytest.raises(ConflictException, match="Conflit de version optimiste"):
        await service.apply_concept_changeset(
            concept_id=setup_test_concept["id"],
            changes={"enonce": "Conflit"},
            username=setup_test_user["username"],
            base_global_version=42,
        )


@pytest.mark.asyncio
@patch("app.services.concept_service.invalidate_graph_cache", new_callable=AsyncMock)
@patch("app.services.concept_service.redis_db.delete", new_callable=AsyncMock)
async def test_update_sources_does_not_mutate_shared_source(
    mock_redis_delete, mock_invalidate, db_session: AsyncSession, setup_test_concept, setup_test_user, setup_test_type
):
    service = ConceptService(db_session)

    # Créer une source partagée et un second concept
    shared_source = Source(titre="Source Originale", auteur="Auteur Orig", annee=2020, type="livre")
    other_concept = Concept(nom="Concept B", enonce="Énoncé B", type_id=setup_test_type["id"])
    db_session.add_all([shared_source, other_concept])
    await db_session.flush()

    await db_session.execute(
        concepts_sources.insert().values(
            [
                {"concept_id": setup_test_concept["id"], "source_id": shared_source.id},
                {"concept_id": other_concept.id, "source_id": shared_source.id},
            ]
        )
    )
    await db_session.commit()

    # Mettre à jour les sources du concept A : passer un dict avec id=shared_source.id + valeurs différentes,
    # ainsi qu'une nouvelle source sans id
    await service.apply_concept_changeset(
        concept_id=setup_test_concept["id"],
        changes={
            "sources": [
                {"id": shared_source.id, "titre": "TITRE MUTÉ", "auteur": "MUTÉ", "annee": 1999, "type": "livre"},
                {"titre": "Nouvelle Source", "auteur": "Auteur 2", "annee": 2024, "type": "article"},
            ]
        },
        username=setup_test_user["username"],
    )

    # Vérifier que la source partagée n'a PAS été mutée
    refreshed_shared = await db_session.get(Source, shared_source.id)
    assert refreshed_shared is not None
    assert refreshed_shared.titre == "Source Originale"
    assert refreshed_shared.auteur == "Auteur Orig"

    # Vérifier que le concept A a 2 sources (la partagée intacte + la nouvelle)
    info_a = await service.get_concept_info(setup_test_concept["id"])
    assert len(info_a["sources"]) == 2
    assert {s["titre"] for s in info_a["sources"]} == {"Source Originale", "Nouvelle Source"}

    # Vérifier que le concept B conserve la source originale intacte
    info_b = await service.get_concept_info(other_concept.id)
    assert len(info_b["sources"]) == 1
    assert info_b["sources"][0]["titre"] == "Source Originale"
