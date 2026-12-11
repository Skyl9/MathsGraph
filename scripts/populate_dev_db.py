import argparse
import asyncio
import os
import sys
from datetime import date
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import selectinload

# Append the project root to sys.path so app can be imported
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.db.models import Type, Category, Mathematicien, Concept, Relation, Tag, Source, Alias, ForeignName


def require_local_development_write(parser: argparse.ArgumentParser) -> None:
    if settings.ENVIRONMENT != "development":
        parser.error("ce script est réservé à ENVIRONMENT=development")
    database = urlsplit(settings.DATABASE_URL)
    if not database.scheme.startswith("sqlite") and database.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("la base configurée n'est pas locale; écriture bloquée")


async def populate():
    async with AsyncSessionLocal() as session:
        print("Starting DB population (Extended)...")

        # 1. Types
        types_data = ["Théorème", "Définition", "Lemme", "Corollaire", "Axiome", "Propriété", "Formule", "Conjecture"]
        type_objs = {}
        for t_name in types_data:
            res = await session.execute(select(Type).where(Type.type == t_name))
            t_obj = res.scalar_one_or_none()
            if not t_obj:
                t_obj = Type(type=t_name)
                session.add(t_obj)
                await session.flush()
            type_objs[t_name] = t_obj

        # 2. Categories
        categories_data = {
            "Mathématiques": None,
            "Algèbre": "Mathématiques",
            "Algèbre linéaire": "Algèbre",
            "Théorie des groupes": "Algèbre",
            "Analyse": "Mathématiques",
            "Calcul différentiel": "Analyse",
            "Calcul intégral": "Analyse",
            "Géométrie": "Mathématiques",
            "Géométrie euclidienne": "Géométrie",
            "Théorie des nombres": "Mathématiques",
            "Topologie": "Mathématiques",
        }
        category_objs = {}
        for cat_name, parent_name in categories_data.items():
            if parent_name is None:
                res = await session.execute(select(Category).where(Category.nom == cat_name))
                c_obj = res.scalar_one_or_none()
                if not c_obj:
                    c_obj = Category(nom=cat_name, description=f"Catégorie racine {cat_name}")
                    session.add(c_obj)
                    await session.flush()
                category_objs[cat_name] = c_obj
        for cat_name, parent_name in categories_data.items():
            if parent_name is not None:
                res = await session.execute(select(Category).where(Category.nom == cat_name))
                c_obj = res.scalar_one_or_none()
                if not c_obj:
                    parent_obj = category_objs[parent_name]
                    c_obj = Category(nom=cat_name, description=f"Sous-catégorie {cat_name}", parent_id=parent_obj.id)
                    session.add(c_obj)
                    await session.flush()
                category_objs[cat_name] = c_obj

        # 3. Mathematicians
        maths_data = [
            {"nom": "Euclide", "epoque": "Antiquité", "domaine": "Géométrie"},
            {
                "nom": "Leonhard Euler",
                "date_naissance": date(1707, 4, 15),
                "date_deces": date(1783, 9, 18),
                "nationalite": "Suisse",
                "domaine": "Analyse, Théorie des nombres",
            },
            {
                "nom": "Isaac Newton",
                "date_naissance": date(1643, 1, 4),
                "date_deces": date(1727, 3, 31),
                "nationalite": "Anglais",
                "domaine": "Analyse, Physique",
            },
            {
                "nom": "Évariste Galois",
                "date_naissance": date(1811, 10, 25),
                "date_deces": date(1832, 5, 31),
                "nationalite": "Français",
                "domaine": "Algèbre",
            },
            {
                "nom": "Carl Friedrich Gauss",
                "date_naissance": date(1777, 4, 30),
                "date_deces": date(1855, 2, 23),
                "nationalite": "Allemand",
                "domaine": "Théorie des nombres, Géométrie",
            },
            {"nom": "Pythagore", "epoque": "Antiquité", "domaine": "Géométrie, Arithmétique"},
            {
                "nom": "David Hilbert",
                "date_naissance": date(1862, 1, 23),
                "date_deces": date(1943, 2, 14),
                "nationalite": "Allemand",
                "domaine": "Fondements, Algèbre",
            },
            {
                "nom": "Bernhard Riemann",
                "date_naissance": date(1826, 9, 17),
                "date_deces": date(1866, 7, 20),
                "nationalite": "Allemand",
                "domaine": "Analyse, Géométrie",
            },
        ]
        math_objs = {}
        for m_data in maths_data:
            res = await session.execute(select(Mathematicien).where(Mathematicien.nom == m_data["nom"]))
            m_obj = res.scalar_one_or_none()
            if not m_obj:
                m_obj = Mathematicien(**m_data)
                session.add(m_obj)
                await session.flush()
            math_objs[m_data["nom"]] = m_obj

        # 4. Concepts
        concepts_data = [
            {
                "nom": "Théorème de Pythagore",
                "enonce": "Dans un triangle rectangle, le carré de la longueur de l'hypoténuse est égal à la somme des carrés des longueurs des deux autres côtés.",
                "type_name": "Théorème",
                "cat_name": "Géométrie euclidienne",
                "math_name": "Pythagore",
            },
            {
                "nom": "Espace vectoriel",
                "enonce": "Structure algébrique composée d'un ensemble de vecteurs, muni d'une addition interne et d'une multiplication externe par des scalaires.",
                "type_name": "Définition",
                "cat_name": "Algèbre linéaire",
                "math_name": None,
            },
            {
                "nom": "Dérivée",
                "enonce": "La dérivée d'une fonction réelle d'une variable réelle en un point mesure la pente de la tangente à la courbe représentative de la fonction en ce point.",
                "type_name": "Définition",
                "cat_name": "Calcul différentiel",
                "math_name": "Isaac Newton",
            },
            {
                "nom": "Intégrale de Riemann",
                "enonce": "L'intégrale de Riemann d'une fonction positive représente l'aire du domaine délimité par l'axe des abscisses et la courbe de la fonction.",
                "type_name": "Définition",
                "cat_name": "Calcul intégral",
                "math_name": "Bernhard Riemann",
            },
            {
                "nom": "Théorème fondamental de l'analyse",
                "enonce": "Toute fonction continue sur un intervalle y admet des primitives, et l'intégration d'une fonction sur un segment donne la différence des valeurs de l'une quelconque de ses primitives aux bornes.",
                "type_name": "Théorème",
                "cat_name": "Calcul différentiel",
                "math_name": "Isaac Newton",
            },
            {
                "nom": "Nombre premier",
                "enonce": "Un entier naturel qui admet exactement deux diviseurs distincts entiers et positifs : 1 et lui-même.",
                "type_name": "Définition",
                "cat_name": "Théorie des nombres",
                "math_name": "Euclide",
            },
            {
                "nom": "Groupe",
                "enonce": "Un ensemble muni d'une loi de composition interne associative, admettant un élément neutre, et pour laquelle chaque élément admet un symétrique.",
                "type_name": "Définition",
                "cat_name": "Théorie des groupes",
                "math_name": "Évariste Galois",
            },
            {
                "nom": "Théorème de Lagrange (théorie des groupes)",
                "enonce": "L'ordre de tout sous-groupe d'un groupe fini divise l'ordre de ce groupe.",
                "type_name": "Théorème",
                "cat_name": "Théorie des groupes",
                "math_name": None,
            },
            {
                "nom": "Identité d'Euler",
                "enonce": "e^(i*pi) + 1 = 0",
                "demonstration": "Découle de la formule d'Euler e^(ix) = cos(x) + i*sin(x) évaluée en x = pi.",
                "type_name": "Formule",
                "cat_name": "Analyse",
                "math_name": "Leonhard Euler",
            },
        ]

        concept_objs = {}
        for c_data in concepts_data:
            res = await session.execute(select(Concept).where(Concept.nom == c_data["nom"]))
            c_obj = res.scalar_one_or_none()
            if not c_obj:
                c_obj = Concept(
                    nom=c_data["nom"],
                    enonce=c_data["enonce"],
                    demonstration=c_data.get("demonstration"),
                    verification=True,
                    type_id=type_objs[c_data["type_name"]].id,
                    categorie_id=category_objs[c_data["cat_name"]].id,
                    mathematicien_id=math_objs[c_data["math_name"]].id if c_data.get("math_name") else None,
                )
                session.add(c_obj)
                await session.flush()
            concept_objs[c_data["nom"]] = c_obj

        # 5. Relations
        relations_data = [
            {"source": "Théorème fondamental de l'analyse", "cible": "Dérivée", "type_relation": "utilise"},
            {
                "source": "Théorème fondamental de l'analyse",
                "cible": "Intégrale de Riemann",
                "type_relation": "utilise",
            },
            {"source": "Théorème de Lagrange (théorie des groupes)", "cible": "Groupe", "type_relation": "utilise"},
        ]
        for r_data in relations_data:
            source_c = concept_objs[r_data["source"]]
            cible_c = concept_objs[r_data["cible"]]
            res = await session.execute(
                select(Relation).where(
                    Relation.concept_source == source_c.id,
                    Relation.concept_cible == cible_c.id,
                    Relation.type_relation == r_data["type_relation"],
                )
            )
            r_obj = res.scalar_one_or_none()
            if not r_obj:
                r_obj = Relation(
                    concept_source=source_c.id, concept_cible=cible_c.id, type_relation=r_data["type_relation"]
                )
                session.add(r_obj)

        # 6. Tags
        tags_list = ["Fondamental", "Avancé", "Historique", "Calcul"]
        tag_objs = {}
        for t_name in tags_list:
            res = await session.execute(select(Tag).where(Tag.name == t_name))
            t_obj = res.scalar_one_or_none()
            if not t_obj:
                t_obj = Tag(name=t_name)
                session.add(t_obj)
                await session.flush()
            tag_objs[t_name] = t_obj

        # Link Tags
        res = await session.execute(
            select(Concept).options(selectinload(Concept.tags)).where(Concept.nom == "Théorème de Pythagore")
        )
        pyth_c = res.scalar_one()
        if tag_objs["Fondamental"] not in pyth_c.tags:
            pyth_c.tags.append(tag_objs["Fondamental"])
        if tag_objs["Historique"] not in pyth_c.tags:
            pyth_c.tags.append(tag_objs["Historique"])

        # 7. Aliases
        aliases_data = [{"concept_id": pyth_c.id, "alias": "Propriété de Pythagore"}]
        for a_data in aliases_data:
            res = await session.execute(select(Alias).where(Alias.alias == a_data["alias"]))
            if not res.scalar_one_or_none():
                session.add(Alias(**a_data))

        # 8. Foreign Names
        foreign_data = [
            {"concept_id": pyth_c.id, "langue": "en", "nom_etranger": "Pythagorean theorem"},
            {"concept_id": pyth_c.id, "langue": "de", "nom_etranger": "Satz des Pythagoras"},
        ]
        for fd in foreign_data:
            res = await session.execute(select(ForeignName).where(ForeignName.nom_etranger == fd["nom_etranger"]))
            if not res.scalar_one_or_none():
                session.add(ForeignName(**fd))

        # 9. Sources
        sources_data = [{"titre": "Éléments d'Euclide", "auteur": "Euclide", "type": "livre", "langue": "grc"}]
        source_objs = {}
        for s_data in sources_data:
            res = await session.execute(select(Source).where(Source.titre == s_data["titre"]))
            s_obj = res.scalar_one_or_none()
            if not s_obj:
                s_obj = Source(**s_data)
                session.add(s_obj)
                await session.flush()
            source_objs[s_data["titre"]] = s_obj

        # Link Source to concept
        res = await session.execute(
            select(Concept).options(selectinload(Concept.sources)).where(Concept.nom == "Nombre premier")
        )
        np_c = res.scalar_one()
        if source_objs["Éléments d'Euclide"] not in np_c.sources:
            np_c.sources.append(source_objs["Éléments d'Euclide"])

        await session.commit()
        print("Extended population completed successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ajoute les données de démonstration MathGraph à la base locale.")
    parser.add_argument(
        "--confirm-write",
        action="store_true",
        help="confirme l'ajout des données de démonstration dans la base configurée",
    )
    args = parser.parse_args()

    require_local_development_write(parser)
    if not args.confirm_write:
        parser.error("ajoute --confirm-write pour autoriser l'écriture en base")

    asyncio.run(populate())
