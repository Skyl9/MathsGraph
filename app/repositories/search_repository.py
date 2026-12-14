from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import ColumnElement, select, literal, union_all, func, or_
from app.db.models import Alias, Concept, ConceptMathematicien, Mathematicien, Category
from app.schemas.search import SearchFilters


class SearchRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def global_quick_search(self, search_pattern: str, limit: int, query: str | None = None):
        clean_query = (query if query is not None else search_pattern.strip("%")).strip()
        ts_query = func.websearch_to_tsquery("french", clean_query)

        concept_match: list[ColumnElement[bool]] = [Concept.nom.ilike(search_pattern)]
        math_match: list[ColumnElement[bool]] = [Mathematicien.nom.ilike(search_pattern)]
        cat_match: list[ColumnElement[bool]] = [Category.nom.ilike(search_pattern)]

        if clean_query:
            concept_match.extend(
                [
                    Concept.nom.op("%")(clean_query),
                    func.similarity(Concept.nom, clean_query) >= 0.2,
                    Concept.search_vector.op("@@")(ts_query),
                    Concept.aliases.any(
                        or_(
                            Alias.alias.ilike(search_pattern),
                            Alias.alias.op("%")(clean_query),
                            func.similarity(Alias.alias, clean_query) >= 0.2,
                        )
                    ),
                ]
            )
            math_match.extend(
                [Mathematicien.nom.op("%")(clean_query), func.similarity(Mathematicien.nom, clean_query) >= 0.2]
            )
            cat_match.extend([Category.nom.op("%")(clean_query), func.similarity(Category.nom, clean_query) >= 0.2])

        stmt_concepts = (
            select(Concept.id, Concept.nom, literal("concept").label("entity_type"))
            .where(or_(*concept_match))
            .limit(limit)
        )

        stmt_maths = (
            select(Mathematicien.id, Mathematicien.nom, literal("mathematicien").label("entity_type"))
            .where(or_(*math_match))
            .limit(limit)
        )

        stmt_categories = (
            select(Category.id, Category.nom, literal("category").label("entity_type"))
            .where(or_(*cat_match))
            .limit(limit)
        )

        union_stmt = union_all(stmt_concepts, stmt_maths, stmt_categories).order_by("nom").limit(limit * 2)

        results = list((await self.db.execute(union_stmt)).all())

        return results

    async def search_concepts(self, search_term: str, pattern: str, filters: SearchFilters):
        clean_term = search_term.strip()
        ts_query = func.websearch_to_tsquery("french", clean_term)

        text_conditions: list[ColumnElement[bool]] = [Concept.nom.ilike(pattern)]
        if clean_term:
            text_conditions.extend(
                [
                    Concept.search_vector.op("@@")(ts_query),
                    Concept.nom.op("%")(clean_term),
                    func.similarity(Concept.nom, clean_term) >= 0.2,
                    Concept.aliases.any(
                        or_(
                            Alias.alias.ilike(pattern),
                            Alias.alias.op("%")(clean_term),
                            func.similarity(Alias.alias, clean_term) >= 0.2,
                        )
                    ),
                ]
            )

        conditions = [or_(*text_conditions)]

        if filters.verifiedOnly:
            conditions.append(Concept.verification.is_(True))
        if filters.categorie_id:
            conditions.append(Concept.categorie_id == filters.categorie_id)
        if filters.type_id:
            conditions.append(Concept.type_id == filters.type_id)
        if filters.mathematicien_id:
            conditions.append(
                Concept.mathematicien_links.any(ConceptMathematicien.mathematicien_id == filters.mathematicien_id)
            )
        if filters.date_start:
            conditions.append(Concept.date_modification >= filters.date_start)
        if filters.date_end:
            conditions.append(Concept.date_modification <= filters.date_end)

        fts_rank = func.coalesce(func.ts_rank_cd(Concept.search_vector, ts_query), 0.0)
        alias_sim = (
            select(func.max(func.similarity(Alias.alias, clean_term)))
            .where(Alias.concept_id == Concept.id)
            .correlate(Concept)
            .scalar_subquery()
        )
        trgm_score = func.greatest(func.similarity(Concept.nom, clean_term), func.coalesce(alias_sim, 0.0))
        score = (fts_rank * 2.0 + trgm_score).label("score")

        stmt = (
            select(
                Concept.id,
                Concept.nom,
                Concept.enonce.label("extrait"),
                literal("concept").label("entity_type"),
            )
            .where(*conditions)
            .order_by(score.desc(), Concept.id.asc())
            .limit(50)
        )

        result = await self.db.execute(stmt)
        return result.all()

    async def search_maths(self, pattern: str):
        stmt = (
            select(
                Mathematicien.id,
                Mathematicien.nom,
                Mathematicien.biographie.label("extrait"),
                literal("mathematicien").label("entity_type"),
            )
            .where(Mathematicien.nom.ilike(pattern))
            .limit(50)
        )

        result = await self.db.execute(stmt)
        return result.all()

    async def search_categories(self, pattern: str):
        stmt = (
            select(
                Category.id,
                Category.nom,
                Category.description.label("extrait"),
                literal("category").label("entity_type"),
            )
            .where(Category.nom.ilike(pattern))
            .limit(50)
        )

        result = await self.db.execute(stmt)
        return result.all()
