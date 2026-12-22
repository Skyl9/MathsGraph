from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

import app.services.concept_service as concept_service_module
import app.services.relation_service as relation_service_module
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.schemas.concept import ConceptCreate, RollbackConcept


pytestmark = pytest.mark.unit


def _concept_service(monkeypatch: pytest.MonkeyPatch, repo: SimpleNamespace):
    monkeypatch.setattr(concept_service_module, "ConceptRepository", lambda _: repo)
    return concept_service_module.ConceptService(db=None)


def _relation_service(monkeypatch: pytest.MonkeyPatch, repo: SimpleNamespace):
    monkeypatch.setattr(relation_service_module, "RelationRepository", lambda _: repo)
    return relation_service_module.RelationService(db=None)


@pytest.mark.asyncio
async def test_get_concept_info_not_found_without_db(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SimpleNamespace(get_concept_info=AsyncMock(return_value=None))
    service = _concept_service(monkeypatch, repo)

    with pytest.raises(NotFoundException, match="Concept non trouvé"):
        await service.get_concept_info(404)


@pytest.mark.asyncio
async def test_get_concept_info_maps_relations_authors_and_formalization_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    concept = SimpleNamespace(
        id=1,
        nom="Pythagore",
        type=SimpleNamespace(name="théorème"),
        enonce="a^2 + b^2 = c^2",
        demonstration="Preuve",
        verification=True,
        date_modification=now,
        origin_year=-500,
        year_precision="century",
        summary_intuitive="Intuition",
        historical_context="Grèce antique",
        category_id=2,
        category=SimpleNamespace(nom="Géométrie"),
        aliases=[SimpleNamespace(alias="Identité")],
        sources=[SimpleNamespace(id=3, titre="Éléments", auteur="Euclide", annee=-300, url=None, type="livre")],
        outgoing_relations=[
            SimpleNamespace(
                id=10,
                concept_source=1,
                concept_cible=2,
                target_concept=SimpleNamespace(nom="Al-Kashi"),
                type_relation="implication",
                description="Généralisation",
            )
        ],
        incoming_relations=[
            SimpleNamespace(
                id=11,
                concept_source=3,
                source_concept=SimpleNamespace(nom="Aire du carré"),
                concept_cible=1,
                type_relation="utilise",
                description=None,
            )
        ],
        foreign_names=[SimpleNamespace(id=4, translated_name="Pythagorean theorem", language_code="en")],
        mathematicien_links=[
            SimpleNamespace(
                mathematicien_id=20,
                mathematicien=SimpleNamespace(nom="Euclide"),
                attribution_role="preuve",
                display_order=1,
            ),
            SimpleNamespace(
                mathematicien_id=10,
                mathematicien=SimpleNamespace(nom="Pythagore"),
                attribution_role="auteur",
                display_order=0,
            ),
        ],
        formalization=SimpleNamespace(
            maturity_level="proof_verified",
            mathlib_identifier="EuclideanGeometry.dist_sq",
            doc_gen4_url="https://example.test/doc",
            lean_toolchain="leanprover/lean4:v4.12.0",
            mathlib_commit="a" * 40,
            source_sha256="b" * 64,
            axioms_used=["propext"],
            verified_at=now,
            updated_at=now,
            lean_code="theorem secret : True := trivial",
        ),
    )
    repo = SimpleNamespace(get_concept_info=AsyncMock(return_value=concept))
    service = _concept_service(monkeypatch, repo)
    tags_service = SimpleNamespace(
        get_tags_name_and_id_by_concept_id=AsyncMock(return_value=[{"id": 1, "name": "géo"}])
    )
    monkeypatch.setattr(concept_service_module, "TagsService", lambda _: tags_service)

    result = await service.get_concept_info(1)

    assert result["mathematicien"] == {"id": 10, "mathematicien": "Pythagore"}
    assert [m["mathematicien"] for m in result["mathematiciens"]] == ["Pythagore", "Euclide"]
    assert len(result["relations"]) == 2
    assert result["formalization"]["maturity_level"] == "proof_verified"
    assert "lean_code" not in result["formalization"]
    assert result["tags"] == [{"id": 1, "name": "géo"}]


@pytest.mark.asyncio
async def test_create_concept_rejects_duplicate_name_without_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SimpleNamespace(get_concept_id_by_name=AsyncMock(return_value=42), commit=AsyncMock())
    service = _concept_service(monkeypatch, repo)
    invalidate = AsyncMock()
    monkeypatch.setattr(concept_service_module, "invalidate_graph_cache", invalidate)

    with pytest.raises(ConflictException, match="Un concept avec ce nom existe déjà."):
        await service.create_concept(ConceptCreate(nom="Doublon", enonce="Énoncé"), username="alice")

    repo.commit.assert_not_awaited()
    invalidate.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_concept_succeeds_even_when_redis_invalidation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    added: list[object] = []

    async def fake_add(obj: object) -> None:
        added.append(obj)

    async def fake_flush() -> None:
        added[0].id = 7  # type: ignore[attr-defined]

    repo = SimpleNamespace(
        get_concept_id_by_name=AsyncMock(return_value=None),
        get_type_id_by_name=AsyncMock(return_value=1),
        add=AsyncMock(side_effect=fake_add),
        flush=AsyncMock(side_effect=fake_flush),
        commit=AsyncMock(),
    )
    service = _concept_service(monkeypatch, repo)
    monkeypatch.setattr(service, "add_concept_version", AsyncMock())
    invalidate = AsyncMock(side_effect=ConnectionError("redis down"))
    monkeypatch.setattr(concept_service_module, "invalidate_graph_cache", invalidate)

    result = await service.create_concept(ConceptCreate(nom="Nouveau", enonce="Énoncé"), username="alice")

    assert result == {"id": 7, "nom": "Nouveau"}
    repo.commit.assert_awaited_once()
    invalidate.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "concept_exists,user_exists,current_version,base_version,exc_type,match",
    [
        (False, True, 0, None, NotFoundException, "Concept non trouvé"),
        (True, False, 0, None, NotFoundException, "Utilisateur alice introuvable"),
        (True, True, 3, 2, ConflictException, "Conflit de version optimiste"),
    ],
)
async def test_apply_concept_changeset_error_guards_rollback_without_cache_invalidation(
    monkeypatch: pytest.MonkeyPatch,
    concept_exists: bool,
    user_exists: bool,
    current_version: int,
    base_version: int | None,
    exc_type: type[Exception],
    match: str,
) -> None:
    repo = SimpleNamespace(
        get_concept_by_id_for_update=AsyncMock(return_value=SimpleNamespace(id=1) if concept_exists else None),
        get_user_id_by_username=AsyncMock(return_value=uuid4() if user_exists else None),
        get_current_global_version=AsyncMock(return_value=current_version),
        rollback=AsyncMock(),
        commit=AsyncMock(),
    )
    service = _concept_service(monkeypatch, repo)
    invalidate = AsyncMock()
    redis_delete = AsyncMock()
    monkeypatch.setattr(concept_service_module, "invalidate_graph_cache", invalidate)
    monkeypatch.setattr(concept_service_module.redis_db, "delete", redis_delete)

    with pytest.raises(exc_type, match=match):
        await service.apply_concept_changeset(
            concept_id=1,
            changes={"enonce": "MAJ"},
            username="alice",
            base_global_version=base_version,
        )

    repo.rollback.assert_awaited_once()
    repo.commit.assert_not_awaited()
    invalidate.assert_not_awaited()
    redis_delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_rollback_history_missing_version_raises_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SimpleNamespace(get_version_for_rollback=AsyncMock(return_value=None))
    service = _concept_service(monkeypatch, repo)

    with pytest.raises(NotFoundException, match="Version non trouvée"):
        await service.rollback_history(1, RollbackConcept(version_number=99, field_modified="enonce", username="alice"))


@pytest.mark.parametrize(
    "type_relation,expected_nature",
    [
        ("implication", "deductive"),
        ("utilise", "deductive"),
        ("equivalence", "horizontal"),
        ("reciproque", "horizontal"),
    ],
)
def test_infer_relation_nature_parametrized(type_relation: str, expected_nature: str) -> None:
    assert relation_service_module.infer_relation_nature(type_relation) == expected_nature


def test_infer_relation_nature_rejects_unknown_type() -> None:
    with pytest.raises(BadRequestException, match="Type de relation inconnu"):
        relation_service_module.infer_relation_nature("inconnue")


@pytest.mark.asyncio
async def test_relation_cycle_guard_rejects_self_loop_and_deductive_cycle(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SimpleNamespace(has_deductive_path=AsyncMock(return_value=True))
    service = _relation_service(monkeypatch, repo)

    with pytest.raises(ConflictException, match="Concept cannot be related to itself"):
        await service.ensure_no_deductive_cycle(1, 1, "implication")

    with pytest.raises(ConflictException, match="Cycle détecté dans le graphe déductif"):
        await service.ensure_no_deductive_cycle(3, 1, "implication")

    # Une arête horizontale n'est jamais bloquée par le contrôle de cycle déductif.
    assert await service.ensure_no_deductive_cycle(3, 1, "equivalence") == "horizontal"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "requires_proof,demonstration,has_sources,expected_missing",
    [
        (True, None, False, ["demonstration", "sources"]),
        (True, "<p><br></p>", True, ["demonstration"]),
        (False, None, False, ["sources"]),
        (False, None, True, []),
    ],
)
async def test_get_wanted_concepts_respects_requires_proof(
    monkeypatch: pytest.MonkeyPatch,
    requires_proof: bool,
    demonstration: str | None,
    has_sources: bool,
    expected_missing: list[str],
) -> None:
    concept = SimpleNamespace(
        id=1,
        nom="Concept",
        type=SimpleNamespace(requires_proof=requires_proof),
        demonstration=demonstration,
        sources=[SimpleNamespace(id=1)] if has_sources else [],
        category=SimpleNamespace(nom="Algèbre"),
    )
    repo = SimpleNamespace(get_wanted_concepts=AsyncMock(return_value=[concept]))
    service = _concept_service(monkeypatch, repo)

    result = await service.get_wanted_concepts()

    assert result == [{"id": 1, "nom": "Concept", "categorie": "Algèbre", "missing_fields": expected_missing}]
