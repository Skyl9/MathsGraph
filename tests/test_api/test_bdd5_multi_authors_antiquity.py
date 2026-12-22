import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Mathematicien
from app.services.concept_service import ConceptService
from tests.utils import create_headers_token


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_concept_multi_authors_and_compat_field(
    async_client: AsyncClient,
    db_session: AsyncSession,
    setup_test_type,
    setup_test_categorie,
    setup_test_user,
    setup_user_token_admin,
):
    """Vérifie la création/lecture multi-auteurs et le champ de compatibilité `mathematicien`."""
    m1 = Mathematicien(nom="Euclide d'Alexandrie", birth_year=-300, year_precision="circa")
    m2 = Mathematicien(nom="David Hilbert", birth_year=1862, death_year=1943, year_precision="exact")
    db_session.add_all([m1, m2])
    await db_session.flush()

    headers = create_headers_token(setup_user_token_admin)
    payload = {
        "nom": "Postulat des parallèles",
        "enonce": "Par un point extérieur à une droite passe une unique parallèle.",
        "type": setup_test_type["type"],
        "categorie_id": setup_test_categorie["id"],
        "origin_year": -300,
        "year_precision": "circa",
        "mathematiciens": [
            {"mathematicien_id": m1.id, "attribution_role": "auteur", "display_order": 0},
            {"mathematicien_id": m2.id, "attribution_role": "formalisateur", "display_order": 1},
        ],
    }
    res_create = await async_client.post("/concepts", json=payload, headers=headers)
    assert res_create.status_code == 201
    concept_id = res_create.json()["data"]["id"]

    res_get = await async_client.get(f"/concepts/{concept_id}")
    assert res_get.status_code == 200
    data = res_get.json()["data"]

    assert data["origin_year"] == -300
    assert data["year_precision"] == "circa"
    assert data["mathematicien"] == {"id": m1.id, "mathematicien": "Euclide d'Alexandrie"}
    assert len(data["mathematiciens"]) == 2
    assert data["mathematiciens"][0]["attribution_role"] == "auteur"
    assert data["mathematiciens"][1]["id"] == m2.id
    assert data["mathematiciens"][1]["attribution_role"] == "formalisateur"

    # Mise à jour via changeset sur le champ mathematiciens
    service = ConceptService(db_session)
    await service.apply_concept_changeset(
        concept_id=concept_id,
        changes={
            "mathematiciens": [
                {"mathematicien_id": m2.id, "attribution_role": "auteur", "display_order": 0},
            ]
        },
        username=setup_test_user["username"],
    )
    res_get_after = await async_client.get(f"/concepts/{concept_id}")
    data_after = res_get_after.json()["data"]
    assert data_after["mathematicien"] == {"id": m2.id, "mathematicien": "David Hilbert"}
    assert len(data_after["mathematiciens"]) == 1


@pytest.mark.asyncio
async def test_ancient_mathematician_signed_years_and_timeline(
    async_client: AsyncClient,
    db_session: AsyncSession,
    setup_user_token_admin,
):
    """Vérifie qu'un mathématicien né en -300 est supporté sans crash sur fiche, PATCH et timeline."""
    ancient = Mathematicien(
        nom="Euclide (-300)",
        birth_year=-300,
        death_year=-265,
        year_precision="circa",
        epoque="Antiquité",
        biographie="Mathématicien de la Grèce antique.",
    )
    modern = Mathematicien(
        nom="Henri Poincaré",
        birth_year=1854,
        death_year=1912,
        year_precision="exact",
        epoque="XIXe siècle",
    )
    db_session.add_all([ancient, modern])
    await db_session.flush()

    res_one = await async_client.get(f"/mathematiciens/{ancient.id}")
    assert res_one.status_code == 200
    one_data = res_one.json()["data"]
    assert one_data["birth_year"] == -300
    assert one_data["death_year"] == -265
    assert one_data["year_precision"] == "circa"

    res_timeline = await async_client.get("/mathematiciens/timeline/all")
    assert res_timeline.status_code == 200
    timeline = res_timeline.json()["data"]
    names = [m["nom"] for m in timeline]
    assert "Euclide (-300)" in names
    assert "Henri Poincaré" in names
    assert names.index("Euclide (-300)") < names.index("Henri Poincaré")

    headers = create_headers_token(setup_user_token_admin)
    res_patch = await async_client.patch(
        f"/mathematiciens/{ancient.id}",
        json={"field": "birth_year", "value": -325},
        headers=headers,
    )
    assert res_patch.status_code == 200

    res_one_updated = await async_client.get(f"/mathematiciens/{ancient.id}")
    assert res_one_updated.json()["data"]["birth_year"] == -325
