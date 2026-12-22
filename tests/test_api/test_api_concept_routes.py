from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Concept,
    ConceptFormalization,
    ConceptView,
    ForeignName,
    Relation,
    Tag,
    UserContribution,
    UserFavorite,
    concept_tags,
)
from app.core.redis_client import redis_db
from app.services.relation_service import RelationService
from tests.utils import create_headers_token


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_concept_success(async_client: AsyncClient, setup_full_test_concept):
    """
    Teste la récupération réussie d'un concept avec toutes ses informations associées.
    """
    concept_id = setup_full_test_concept["concept"]["id"]
    response = await async_client.get(f"/concepts/{concept_id}")

    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    concept = data["data"]

    assert concept["id"] == concept_id
    assert concept["nom"] == setup_full_test_concept["concept"]["nom"]
    assert concept["type"] == setup_full_test_concept["type"]  # 'type' field from Type table
    assert concept["enonce"] == setup_full_test_concept["concept"]["enonce"]
    assert "aliases" in concept
    assert sorted(concept["aliases"]) == sorted(setup_full_test_concept["aliases"])
    assert "sources" in concept
    assert len(concept["sources"]) >= 1
    assert any(s["titre"] == setup_full_test_concept["source"]["titre"] for s in concept["sources"])
    assert "noms_etrangers" in concept
    assert len(concept["noms_etrangers"]) >= 1
    assert any(
        n["translated_name"] == setup_full_test_concept["foreign_name"]["translated_name"]
        and n["language_code"] == setup_full_test_concept["foreign_name"]["language_code"]
        for n in concept["noms_etrangers"]
    )
    assert "relations" in concept
    assert len(concept["relations"]) >= 1
    assert any(
        r["concept_source"]["id"] == concept_id or r["concept_cible"]["id"] == concept_id for r in concept["relations"]
    )
    assert concept["mathematicien"]["mathematicien"] == setup_full_test_concept["mathematicien"]
    assert concept["categorie"]["category"] == setup_full_test_concept["categorie"]


@pytest.mark.asyncio
async def test_get_concept_not_found(async_client: AsyncClient):
    """
    Teste la récupération d'un concept inexistant.
    """
    response = await async_client.get("/concepts/99999")
    assert response.status_code == 404  # Si NotFoundException est convertie en InternalServerError
    data = response.json()
    assert data["success"] is False
    assert "Concept non trouvé" in data["error"]


@pytest.mark.asyncio
async def test_get_all_concept_name_success(async_client: AsyncClient, setup_test_concept, setup_full_test_concept):
    """
    Teste la récupération de tous les noms de concepts.
    """
    response = await async_client.get("/concepts/getAllConceptName")
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    concept_names = data["data"]

    assert isinstance(concept_names, list)
    assert len(concept_names) >= 2  # Au moins le concept de base et le full test concept

    # Vérifier que les noms de concepts connus sont présents
    known_names = [setup_test_concept["nom"], setup_full_test_concept["concept"]["nom"]]
    retrieved_names = [c["nom"] for c in concept_names]
    for name in known_names:
        assert name in retrieved_names


@pytest.mark.asyncio
async def test_get_editable_fields_options_success(
    async_client: AsyncClient, setup_test_type, setup_test_categorie, setup_test_mathematicien
):
    """
    Teste la récupération des options pour les champs éditables.
    """
    response = await async_client.get("/concepts/getEditableFieldsOptions")
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    options = data["data"]

    assert "mathematicien" in options
    assert isinstance(options["mathematicien"], list)
    assert setup_test_mathematicien["nom"] in options["mathematicien"]

    assert "categorie" in options
    assert isinstance(options["categorie"], list)
    assert setup_test_categorie["nom"] in options["categorie"]

    assert "type" in options
    assert isinstance(options["type"], list)
    assert setup_test_type["type"] in options["type"]


@pytest.mark.asyncio
async def test_update_concept_simple_field_success(
    async_client: AsyncClient,
    setup_full_test_concept,
    setup_test_user,
    setup_user_token_admin,
    isolate_concept_cache,
):
    """
    Teste la mise à jour réussie d'un champ simple (e.g., 'nom').
    """

    headers = create_headers_token(setup_user_token_admin)

    concept_id = setup_full_test_concept["concept"]["id"]
    await isolate_concept_cache(concept_id)
    updated_name = "New Updated Concept Name"
    update_data = {
        "field": "nom",
        "value": updated_name,
        "username": setup_test_user["username"],
        "note": "Test simple field update",
    }

    get_response = await async_client.get(f"/concepts/{concept_id}")
    get_data = get_response.json()

    response = await async_client.patch(f"/concepts/{concept_id}", json=update_data, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"] is None

    # Vérifier que le nom a bien été mis à jour en le récupérant
    get_response = await async_client.get(f"/concepts/{concept_id}")
    get_data = get_response.json()

    assert get_data["success"] is True
    assert get_data["meta"]["source"] == "db"
    assert get_data["data"]["nom"] == updated_name

    # Vérifier qu'une entrée d'historique a été créée
    history_response = await async_client.get(f"/concepts/history/{concept_id}")
    history_data = history_response.json()
    assert history_data["success"] is True
    assert len(history_data["data"]) >= 1
    history_entry = next((h for h in history_data["data"] if h["field_modified"] == "nom"), None)
    assert history_entry is not None
    assert history_entry["new_value"] == updated_name
    assert history_entry["note"] == update_data["note"]


@pytest.mark.asyncio
async def test_update_concept_invalid_id(async_client: AsyncClient, setup_test_user, setup_user_token_admin):
    """
    Teste la mise à jour d'un concept avec un ID inexistant.
    """
    headers = create_headers_token(setup_user_token_admin)

    update_data = {
        "field": "nom",
        "value": "Invalid Concept",
        "note": "Test invalid ID",
        "username": setup_test_user["username"],
    }
    response = await async_client.patch("/concepts/99999", json=update_data, headers=headers)
    assert response.status_code == 404  # Si NotFoundException est convertie en InternalServerError
    data = response.json()
    assert data["success"] is False
    assert "Concept non trouvé" in data["error"]


@pytest.mark.asyncio
async def test_rollback_concept_success(
    async_client: AsyncClient,
    setup_full_test_concept,
    setup_test_user,
    setup_user_token_admin,
    isolate_concept_cache,
):
    """
    Teste la restauration d'une version précédente d'un concept.
    """

    headers = create_headers_token(setup_user_token_admin)
    concept_id = setup_full_test_concept["concept"]["id"]
    await isolate_concept_cache(concept_id)
    original_name = setup_full_test_concept["concept"]["nom"]  # Nom initial du concept de la fixture

    # Étape 1: Mettre à jour le concept pour créer une entrée d'historique
    first_update_data = {
        "field": "nom",
        "value": "Temp Name for Rollback",
        "note": "Temporary name",
        "username": setup_test_user["username"],
    }
    await async_client.patch(f"/concepts/{concept_id}", json=first_update_data, headers=headers)

    # Étape 2: Obtenir l'historique pour trouver la version originale (avant la mise à jour)
    history_response = await async_client.get(f"/concepts/history/{concept_id}")
    history_data = history_response.json()
    assert history_data["success"] is True
    assert len(history_data["data"]) >= 1

    # Trouver l'entrée d'historique qui représente le nom original du concept
    # C'est l'entrée la plus ancienne pour le champ 'nom' avant la mise à jour temporaire.
    # Ou la version 1 si c'est la première modification du nom.
    history_entries_for_nom = [h for h in history_data["data"] if h["field_modified"] == "nom"]

    # On prend la dernière entrée (la plus ancienne version) comme cible de rollback
    # C'est un peu simpliste, une approche plus robuste serait de se baser sur un numéro de version spécifique
    # ou une note pour identifier la version exacte à laquelle revenir.
    # Pour ce test, nous allons simuler un rollback à la première version du nom.
    target_history_entry = None
    if len(history_entries_for_nom) > 0:
        # Trouver l'entrée correspondant au nom original de la fixture
        for entry in history_entries_for_nom:
            if entry["old_value"] == original_name:  # Si l'old_value de cette version correspond à notre original
                target_history_entry = entry
                break
        if not target_history_entry:  # Si l'original n'a pas été trouvé, prendre la plus ancienne version 'nom'
            target_history_entry = history_entries_for_nom[-1]  # Assuming oldest is last

    assert target_history_entry is not None, "Impossible de trouver une entrée d'historique pour le rollback."

    rollback_data = {
        "version_number": target_history_entry["version_number"],
        "field_modified": "nom",  # Le champ que nous voulons restaurer
        "username": setup_test_user["username"],
    }

    response = await async_client.patch(f"/concepts/rollback/{concept_id}", json=rollback_data, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"] is None

    # Vérifier que le concept a été restauré à son nom original
    get_response = await async_client.get(f"/concepts/{concept_id}")
    get_data = get_response.json()
    assert get_data["success"] is True
    assert get_data["data"]["nom"] == original_name


@pytest.mark.asyncio
async def test_get_concept_history_success(
    async_client: AsyncClient, setup_full_test_concept, setup_test_user, setup_user_token_admin
):
    """
    Teste la récupération de l'historique des versions d'un concept.
    """
    headers = create_headers_token(setup_user_token_admin)
    concept_id = setup_full_test_concept["concept"]["id"]

    # Créer quelques entrées d'historique via des mises à jour API
    await async_client.patch(
        f"/concepts/{concept_id}",
        json={"field": "nom", "value": "Name Change 1", "note": "Note 1", "username": setup_test_user["username"]},
        headers=headers,
    )
    await async_client.patch(
        f"/concepts/{concept_id}",
        json={"field": "enonce", "value": "Enonce Change 1", "note": "Note 2", "username": setup_test_user["username"]},
        headers=headers,
    )
    await async_client.patch(
        f"/concepts/{concept_id}",
        json={"field": "nom", "value": "Name Change 2", "note": "Note 3", "username": setup_test_user["username"]},
        headers=headers,
    )

    response = await async_client.get(f"/concepts/history/{concept_id}", headers=headers)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    history_list = data["data"]

    assert isinstance(history_list, list)
    assert len(history_list) >= 3  # Au moins les 3 mises à jour effectuées

    # Vérifier la présence des entrées d'historique créées
    assert any(h["field_modified"] == "nom" and h["new_value"] == "Name Change 2" for h in history_list)
    assert any(h["field_modified"] == "enonce" and h["new_value"] == "Enonce Change 1" for h in history_list)
    assert any(h["note"] == "Note 1" for h in history_list)
    assert all(h["modified_by"] is not None for h in history_list)  # Vérifier que l'utilisateur est bien lié


@pytest.mark.asyncio
async def test_create_concept_success(async_client: AsyncClient, setup_user_token_admin, setup_test_type):
    """
    Teste la création réussie d'un concept via POST /concept
    """
    headers = create_headers_token(setup_user_token_admin)
    # We can just use the async_client dependency or inject it, wait, we don't need to.
    # The route will create it ? No, the route tries to find "Théorème" and if it doesn't find it, uses None, which defaults to 1.
    payload = {
        "nom": "Nouveau Concept Test",
        "enonce": "Ceci est un énoncé de test",
        "demonstration": "Démo de test",
        "verification": True,
        "type": setup_test_type["type"],  # Use the type we just created instead of hardcoding "Théorème"
        "mathematicien_id": None,
        "category_id": None,
    }

    response = await async_client.post("/concepts", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()

    assert data["success"] is True
    assert data["data"]["nom"] == "Nouveau Concept Test"
    assert "id" in data["data"]


@pytest.mark.asyncio
async def test_get_recent_history_success(async_client: AsyncClient, setup_full_test_concept):
    """
    Teste la récupération de l'historique récent global via GET /recent-history
    """
    response = await async_client.get("/concepts/recent-history?limit=10")
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert "data" in data
    assert isinstance(data["data"], list)


@pytest.mark.asyncio
async def test_delete_concept_cascades_and_set_null(db_session: AsyncSession, setup_full_test_concept, setup_test_user):
    """Vérifie qu'un concept référencé (favoris, vues, tags, traductions, contributions) peut être supprimé sans IntegrityError."""
    concept_id = setup_full_test_concept["concept"]["id"]
    user_id = setup_test_user["id"]

    # Lier un favori, une vue, un tag et une contribution au concept (ForeignName est déjà créé par setup_full_test_concept)
    tag = Tag(name="tag_cascade_test")
    db_session.add(tag)
    await db_session.flush()
    await db_session.execute(concept_tags.insert().values(concept_id=concept_id, tag_id=tag.id))

    fav = UserFavorite(user_id=user_id, concept_id=concept_id)
    view = ConceptView(concept_id=concept_id, view_count=1, auth_view_count=1)
    contrib = UserContribution(user_id=user_id, concept_id=concept_id, action_type="edit")
    db_session.add_all([fav, view, contrib])
    await db_session.flush()
    contrib_id = contrib.id

    # Supprimer le concept en SQL (comme en cascade BDD)
    await db_session.execute(delete(Concept).where(Concept.id == concept_id))
    await db_session.flush()
    db_session.expire_all()

    assert await db_session.scalar(select(UserFavorite).where(UserFavorite.concept_id == concept_id)) is None
    assert await db_session.scalar(select(ConceptView).where(ConceptView.concept_id == concept_id)) is None
    assert await db_session.scalar(select(ForeignName).where(ForeignName.concept_id == concept_id)) is None
    kept_contrib = await db_session.scalar(select(UserContribution).where(UserContribution.id == contrib_id))
    assert kept_contrib is not None
    assert kept_contrib.concept_id is None


@pytest.mark.asyncio
async def test_relations_and_favorites_constraints(
    db_session: AsyncSession, setup_test_concept, setup_full_test_concept, setup_test_user
):
    """Vérifie les contraintes anti-boucle/doublon sur relations, l'unicité sur user_favorites et RelationService."""
    c1_id = setup_test_concept["id"]
    c2_id = setup_full_test_concept["concept"]["id"]
    c1_name = setup_test_concept["nom"]
    c2_name = setup_full_test_concept["concept"]["nom"]
    user_id = setup_test_user["id"]

    # 1. Auto-boucle interdite sur relations
    async with db_session.begin_nested():
        with pytest.raises(IntegrityError):
            db_session.add(Relation(concept_source=c1_id, concept_cible=c1_id, type_relation="utilise"))
            await db_session.flush()

    # 2. Deux types différents sur le même couple (source, cible) autorisés via RelationService
    rel_service = RelationService(db_session)
    await rel_service.add_relation({"value": {"théo1": c1_name, "théo2": c2_name, "relation": "utilise", "desc": "d1"}})
    await rel_service.add_relation(
        {"value": {"théo1": c1_name, "théo2": c2_name, "relation": "implication", "desc": "d2"}}
    )

    # 3. Doublon exact (source, cible, type_relation) interdit en BDD
    async with db_session.begin_nested():
        with pytest.raises(IntegrityError):
            db_session.add(Relation(concept_source=c1_id, concept_cible=c2_id, type_relation="utilise"))
            await db_session.flush()

    # 4. Doublon sur user_favorites interdit
    db_session.add(UserFavorite(user_id=user_id, concept_id=c1_id))
    await db_session.flush()
    async with db_session.begin_nested():
        with pytest.raises(IntegrityError):
            db_session.add(UserFavorite(user_id=user_id, concept_id=c1_id))
            await db_session.flush()


@pytest.mark.asyncio
async def test_concept_formalization_tiers_exposure_and_cascade(
    async_client: AsyncClient,
    db_session: AsyncSession,
    setup_test_concept,
    setup_test_user,
    isolate_concept_cache,
):
    """Vérifie la persistance des 4 paliers Lean 4, l'exposition dans GET /concepts/{id} et la cascade à la suppression."""
    concept_id = setup_test_concept["id"]
    user_id = setup_test_user["id"]
    await isolate_concept_cache(concept_id)

    # Sans formalisation : le résumé doit être exposé à None
    res_empty = await async_client.get(f"/concepts/{concept_id}")
    assert res_empty.status_code == 200
    assert res_empty.json()["meta"]["source"] == "db"
    assert res_empty.json()["data"]["formalization"] is None

    # Création au palier 1 (mathlib_linked) puis transition sur les paliers suivants
    formalization = ConceptFormalization(
        concept_id=concept_id,
        maturity_level="mathlib_linked",
        mathlib_identifier="EuclideanGeometry.dist_sq_eq_dist_sq_add_dist_sq",
        doc_gen4_url="https://leanprover-community.github.io/mathlib4_docs/Mathlib/Geometry/Euclidean/Triangle.html",
        updated_by=user_id,
    )
    db_session.add(formalization)
    await db_session.flush()
    # L'écriture directe ne passe pas par le service qui invalide le cache après commit.
    await isolate_concept_cache(concept_id)

    sql_tier = await db_session.scalar(
        select(ConceptFormalization.maturity_level).where(ConceptFormalization.concept_id == concept_id)
    )
    assert sql_tier == "mathlib_linked"
    response = await async_client.get(f"/concepts/{concept_id}")
    assert response.status_code == 200
    assert response.json()["meta"]["source"] == "db"
    formalization_data = response.json()["data"]["formalization"]
    assert formalization_data is not None
    assert formalization_data["maturity_level"] == "mathlib_linked"
    assert formalization_data["mathlib_identifier"] == "EuclideanGeometry.dist_sq_eq_dist_sq_add_dist_sq"
    assert formalization_data["doc_gen4_url"] is not None
    assert "lean_code" not in formalization_data

    for tier in ("statement_formalized", "proof_pending", "proof_verified"):
        formalization.maturity_level = tier
        if tier == "statement_formalized":
            formalization.lean_toolchain = "leanprover/lean4:v4.12.0"
            formalization.lean_code = "theorem pythagoras : True := by sorry"
        elif tier == "proof_verified":
            formalization.mathlib_commit = "a" * 40
            formalization.lean_code = "theorem pythagoras : True := trivial"
            formalization.source_sha256 = "b" * 64
            formalization.axioms_used = ["propext"]
            formalization.verified_at = datetime.now(timezone.utc)
        await db_session.flush()
        # La fixture modifie directement la ligne SQL, donc seule sa clé est purgée.
        await isolate_concept_cache(concept_id)

        sql_tier = await db_session.scalar(
            select(ConceptFormalization.maturity_level).where(ConceptFormalization.concept_id == concept_id)
        )
        assert sql_tier == tier

        response = await async_client.get(f"/concepts/{concept_id}")
        assert response.status_code == 200
        assert response.json()["meta"]["source"] == "db"
        f_data = response.json()["data"]["formalization"]
        assert f_data is not None
        assert f_data["maturity_level"] == tier
        assert f_data["mathlib_identifier"] == "EuclideanGeometry.dist_sq_eq_dist_sq_add_dist_sq"
        assert f_data["doc_gen4_url"] is not None
        assert "lean_code" not in f_data
        assert f_data["lean_toolchain"] == "leanprover/lean4:v4.12.0"
        if tier == "proof_verified":
            assert f_data["source_sha256"] == "b" * 64
            assert f_data["axioms_used"] == ["propext"]
            assert f_data["verified_at"] is not None

    # Contrainte CHECK sur maturity_level
    async with db_session.begin_nested():
        with pytest.raises(IntegrityError):
            formalization.maturity_level = "invalid_tier"
            await db_session.flush()
    await db_session.refresh(formalization)

    # Contrainte UNIQUE sur concept_id
    async with db_session.begin_nested():
        with pytest.raises(IntegrityError):
            db_session.add(ConceptFormalization(concept_id=concept_id, maturity_level="none"))
            await db_session.flush()

    # Cascade à la suppression du concept
    await db_session.execute(delete(Concept).where(Concept.id == concept_id))
    await db_session.flush()
    db_session.expire_all()
    assert (
        await db_session.scalar(select(ConceptFormalization).where(ConceptFormalization.concept_id == concept_id))
        is None
    )


@pytest.mark.asyncio
async def test_update_foreign_names_normalized_and_timestamptz(
    async_client: AsyncClient,
    db_session: AsyncSession,
    setup_test_concept,
    setup_test_user,
    setup_user_token_admin,
    isolate_concept_cache,
):
    """Vérifie le renommage foreign_names (translated_name, language_code) et date_modification TIMESTAMPTZ."""
    headers = create_headers_token(setup_user_token_admin)
    concept_id = setup_test_concept["id"]
    await isolate_concept_cache(concept_id)

    res_patch = await async_client.patch(
        f"/concepts/{concept_id}",
        json={
            "field": "noms_etrangers",
            "value": [{"translated_name": "Pythagorean theorem", "language_code": "en"}],
            "username": setup_test_user["username"],
        },
        headers=headers,
    )
    assert res_patch.status_code == 200

    res_get = await async_client.get(f"/concepts/{concept_id}")
    assert res_get.status_code == 200
    data = res_get.json()["data"]
    assert data["noms_etrangers"][0]["translated_name"] == "Pythagorean theorem"
    assert data["noms_etrangers"][0]["language_code"] == "en"

    concept_row = await db_session.get(Concept, concept_id)
    assert concept_row is not None
    assert concept_row.date_modification.tzinfo is not None


@pytest.mark.asyncio
async def test_concept_cache_hit_invalidation_and_reread_fresh(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    concept_factory,
    setup_test_user,
    setup_user_token_admin,
):
    """Vérifie le cycle complet : lecture DB -> hit cache -> vraie mutation PATCH -> relecture à jour."""
    store: dict[str, str] = {}

    async def fake_get(key: str) -> str | None:
        return store.get(key)

    async def fake_set(key: str, value: str, ex: int | None = None) -> bool:
        store[key] = value
        return True

    async def fake_delete(*keys: str) -> int:
        removed = 0
        for key in keys:
            if key in store:
                del store[key]
                removed += 1
        return removed

    async def fake_scan_iter(match: str):
        prefix = match.rstrip("*")
        for key in list(store):
            if key.startswith(prefix):
                yield key

    monkeypatch.setattr(redis_db, "get", fake_get)
    monkeypatch.setattr(redis_db, "set", fake_set)
    monkeypatch.setattr(redis_db, "delete", fake_delete)
    monkeypatch.setattr(redis_db, "scan_iter", fake_scan_iter)

    concept = await concept_factory(nom="Concept Cache Cycle", enonce="Initial")
    headers = create_headers_token(setup_user_token_admin)
    store["mathgraph:data"] = '{"nodes": [], "edges": []}'

    first_get = await async_client.get(f"/concepts/{concept.id}")
    assert first_get.status_code == 200
    assert first_get.json()["meta"]["source"] == "db"
    assert f"mathgraph:concept:{concept.id}" in store

    cached_get = await async_client.get(f"/concepts/{concept.id}")
    assert cached_get.status_code == 200
    assert cached_get.json()["meta"]["source"] == "cache"
    assert cached_get.json()["data"]["enonce"] == "Initial"

    patch_res = await async_client.patch(
        f"/concepts/{concept.id}",
        json={"field": "enonce", "value": "Mis à jour", "username": setup_test_user["username"]},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert f"mathgraph:concept:{concept.id}" not in store
    assert "mathgraph:data" not in store

    fresh_get = await async_client.get(f"/concepts/{concept.id}")
    assert fresh_get.status_code == 200
    assert fresh_get.json()["meta"]["source"] == "db"
    assert fresh_get.json()["data"]["enonce"] == "Mis à jour"


@pytest.mark.asyncio
async def test_concept_get_and_patch_fallback_when_redis_unavailable(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    concept_factory,
    setup_test_user,
    setup_user_token_admin,
):
    """Vérifie le repli gracieux sur PostgreSQL quand Redis est indisponible."""
    import redis

    async def fail_redis(*args, **kwargs):
        raise redis.exceptions.ConnectionError("Redis indisponible")

    async def fail_scan(*args, **kwargs):
        if False:
            yield ""
        raise redis.exceptions.ConnectionError("Redis indisponible")

    monkeypatch.setattr(redis_db, "get", fail_redis)
    monkeypatch.setattr(redis_db, "set", fail_redis)
    monkeypatch.setattr(redis_db, "delete", fail_redis)
    monkeypatch.setattr(redis_db, "scan_iter", fail_scan)

    concept = await concept_factory(nom="Concept Sans Redis", enonce="Avant")
    headers = create_headers_token(setup_user_token_admin)

    get_res = await async_client.get(f"/concepts/{concept.id}")
    assert get_res.status_code == 200
    assert get_res.json()["meta"]["source"] == "db"
    assert get_res.json()["data"]["enonce"] == "Avant"

    patch_res = await async_client.patch(
        f"/concepts/{concept.id}",
        json={"field": "enonce", "value": "Après", "username": setup_test_user["username"]},
        headers=headers,
    )
    assert patch_res.status_code == 200

    after_res = await async_client.get(f"/concepts/{concept.id}")
    assert after_res.status_code == 200
    assert after_res.json()["meta"]["source"] == "db"
    assert after_res.json()["data"]["enonce"] == "Après"
