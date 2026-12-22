import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Concept, Category, Type, Source


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_wanted_concepts_empty(async_client: AsyncClient, db_session: AsyncSession):
    response = await async_client.get("/concepts/wanted")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["error"] is None
    assert isinstance(data["data"], list)


@pytest.mark.asyncio
async def test_get_wanted_concepts_with_data(async_client: AsyncClient, db_session: AsyncSession, setup_test_type):
    # Créer une catégorie
    cat = Category(nom="Topologie")
    db_session.add(cat)
    await db_session.flush()

    # Créer un concept "wanted" (pas de démonstration, pas de sources)
    wanted_concept = Concept(
        nom="Concept test voulu",
        enonce="Ceci est un test",
        demonstration=None,
        category_id=cat.id,
    )
    db_session.add(wanted_concept)
    await db_session.flush()

    response = await async_client.get("/concepts/wanted")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["data"]) >= 1

    # Vérifier que notre concept est bien remonté et possède les bons champs manquants
    test_concept = next((c for c in data["data"] if c["nom"] == "Concept test voulu"), None)
    assert test_concept is not None
    assert test_concept["categorie"] == "Topologie"
    assert "demonstration" in test_concept["missing_fields"]
    assert "sources" in test_concept["missing_fields"]


@pytest.mark.asyncio
async def test_get_wanted_concepts_axiom_requires_proof_false(async_client: AsyncClient, db_session: AsyncSession):
    """Un axiome (requires_proof=False) sans démonstration n'est pas signalé pour démonstration manquante."""
    axiom_type = Type(name="axiome_test_wanted", requires_proof=False)
    src = Source(titre="Éléments", auteur="Euclide", annee=-300, type="livre")
    db_session.add_all([axiom_type, src])
    await db_session.flush()

    axiom_with_source = Concept(
        nom="Axiome avec source",
        enonce="Par deux points passe une droite.",
        demonstration=None,
        type_id=axiom_type.id,
    )
    axiom_with_source.sources.append(src)

    axiom_without_source = Concept(
        nom="Axiome sans source",
        enonce="Un autre axiome.",
        demonstration=None,
        type_id=axiom_type.id,
    )
    db_session.add_all([axiom_with_source, axiom_without_source])
    await db_session.flush()

    response = await async_client.get("/concepts/wanted")
    assert response.status_code == 200
    items = response.json()["data"]

    assert not any(c["nom"] == "Axiome avec source" for c in items)
    missing_source_item = next((c for c in items if c["nom"] == "Axiome sans source"), None)
    assert missing_source_item is not None
    assert missing_source_item["missing_fields"] == ["sources"]
