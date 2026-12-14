import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Alias, Concept, Position, Relation
from app.services.layout_service import LayoutService
from tests.utils import create_headers_token


@pytest.mark.asyncio
async def test_relation_nature_and_deductive_cycle_guard(
    async_client: AsyncClient, db_session: AsyncSession, setup_user_token_admin, setup_test_type
):
    """Vérifie relation_nature, la contrainte chk_relations_type_nature et le contrôle anti-cycle déductif."""
    headers = create_headers_token(setup_user_token_admin)
    type_id = setup_test_type["id"]

    c_a = Concept(nom="Concept DAG A", enonce="Enonce A", type_id=type_id)
    c_b = Concept(nom="Concept DAG B", enonce="Enonce B", type_id=type_id)
    c_c = Concept(nom="Concept DAG C", enonce="Enonce C", type_id=type_id)
    db_session.add_all([c_a, c_b, c_c])
    await db_session.flush()

    # A -> B (deductive)
    res_ab = await async_client.post(
        "/relations",
        json={"value": {"théo1": c_a.nom, "théo2": c_b.nom, "relation": "implication", "desc": "A=>B"}},
        headers=headers,
    )
    assert res_ab.status_code == 201

    # B -> C (deductive)
    res_bc = await async_client.post(
        "/relations",
        json={"value": {"théo1": c_b.nom, "théo2": c_c.nom, "relation": "utilise", "desc": "B->C"}},
        headers=headers,
    )
    assert res_bc.status_code == 201

    # C -> A (deductive) doit être rejeté car il forme un cycle A -> B -> C -> A
    res_ca_cycle = await async_client.post(
        "/relations",
        json={"value": {"théo1": c_c.nom, "théo2": c_a.nom, "relation": "implication", "desc": "Cycle"}},
        headers=headers,
    )
    assert res_ca_cycle.status_code == 409

    # C <-> A (horizontal) est autorisé car hors DAG déductif
    res_ca_horiz = await async_client.post(
        "/relations",
        json={"value": {"théo1": c_c.nom, "théo2": c_a.nom, "relation": "equivalence", "desc": "Equiv"}},
        headers=headers,
    )
    assert res_ca_horiz.status_code == 201

    rels = (
        (await db_session.execute(select(Relation).where(Relation.concept_source.in_([c_a.id, c_b.id, c_c.id]))))
        .scalars()
        .all()
    )
    natures = {r.type_relation: r.relation_nature for r in rels}
    assert natures["implication"] == "deductive"
    assert natures["utilise"] == "deductive"
    assert natures["equivalence"] == "horizontal"

    # Vérification de la contrainte SQL chk_relations_type_nature
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "INSERT INTO relations (concept_source, concept_cible, type_relation, relation_nature) "
                    "VALUES (:s, :t, 'implication', 'horizontal')"
                ),
                {"s": c_a.id, "t": c_c.id},
            )


@pytest.mark.asyncio
async def test_layout_condensation_upsert_and_no_grille(db_session: AsyncSession, setup_test_type):
    """Vérifie la condensation des arêtes horizontales dans arbre, l'UPSERT warm-start et l'absence de grille."""
    type_id = setup_test_type["id"]
    c1 = Concept(nom="Axiome Antique", enonce="E1", type_id=type_id, origin_year=-300)
    c2 = Concept(nom="Theoreme Equiv 1", enonce="E2", type_id=type_id, origin_year=1650)
    c3 = Concept(nom="Theoreme Equiv 2", enonce="E3", type_id=type_id, origin_year=1660)
    db_session.add_all([c1, c2, c3])
    await db_session.flush()

    db_session.add_all(
        [
            Relation(
                concept_source=c1.id,
                concept_cible=c2.id,
                type_relation="implication",
                relation_nature="deductive",
            ),
            Relation(
                concept_source=c2.id,
                concept_cible=c3.id,
                type_relation="equivalence",
                relation_nature="horizontal",
            ),
        ]
    )
    await db_session.flush()

    service = LayoutService(db_session)
    await service.recalculate_positions()
    # Second appel : warm-start + UPSERT sans conflit ni duplication
    await service.recalculate_positions()

    rows = (
        (await db_session.execute(select(Position).where(Position.concept_id.in_([c1.id, c2.id, c3.id]))))
        .scalars()
        .all()
    )
    assert all(r.vue != "grille" for r in rows)

    arbre_y = {r.concept_id: r.y for r in rows if r.vue.value == "arbre"}
    assert arbre_y[c2.id] == arbre_y[c3.id]
    assert arbre_y[c2.id] > arbre_y[c1.id]


@pytest.mark.asyncio
async def test_search_fts_and_pg_trgm_with_aliases(
    async_client: AsyncClient, db_session: AsyncSession, setup_test_type
):
    """Vérifie la recherche FTS (search_vector) et pg_trgm avec fautes de frappe et alias."""
    type_id = setup_test_type["id"]
    concept = Concept(
        nom="Théorème de Pythagore",
        enonce="Dans un triangle rectangle, le carré de l'hypoténuse vaut la somme des carrés des cathètes.",
        summary_intuitive="Relation géométrique fondamentale sur le triangle rectangle.",
        type_id=type_id,
    )
    db_session.add(concept)
    await db_session.flush()

    alias = Alias(concept_id=concept.id, alias="Identité pythagoricienne")
    db_session.add(alias)
    await db_session.flush()

    # 1. Faute de frappe sur le nom (pg_trgm)
    res_typo = await async_client.post(
        "/search/advanced",
        json={"q": "Pytagore", "filters": {"concept": True}},
    )
    assert res_typo.status_code == 201
    assert any(item["id"] == concept.id for item in res_typo.json()["data"])

    # 2. Recherche sur alias (avec légère faute de frappe)
    res_alias = await async_client.post(
        "/search/advanced",
        json={"q": "pythagoricien", "filters": {"concept": True}},
    )
    assert res_alias.status_code == 201
    assert any(item["id"] == concept.id for item in res_alias.json()["data"])

    # 3. Recherche FTS sur summary_intuitive (websearch_to_tsquery)
    res_fts = await async_client.post(
        "/search/advanced",
        json={"q": "fondamentale géométrique", "filters": {"concept": True}},
    )
    assert res_fts.status_code == 201
    assert any(item["id"] == concept.id for item in res_fts.json()["data"])

    # 4. Quick search tolérant aux fautes de frappe
    res_quick = await async_client.get("/search/quick?q=Pytagore")
    assert res_quick.status_code == 200
    assert any(item["id"] == concept.id for item in res_quick.json()["data"])
