from typing import Any

from app.core.redis_client import invalidate_graph_cache
from app.schemas.enums import RelationNature, VueLayout

import math
import logging
import networkx as nx
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.exceptions import InternalServerError
from app.repositories.layout_repository import LayoutRepository

logger = logging.getLogger(__name__)


class LayoutService:
    def __init__(self, db: AsyncSession):
        self.repo = LayoutRepository(db)

    async def recalculate_positions(self):
        logger.info("Début du calcul des layouts (physique, arbre et timeline)...")

        try:
            # 1. Récupération des concepts avec leur mathématicien associé (pour les dates)
            concepts = await self.repo.get_all_concepts_with_mathematicien()
            concept_ids = [c.id for c in concepts]

            # 2. Récupération des relations pour la structure des graphes
            edges = await self.repo.get_all_edges()

            if not concepts:
                logger.warning("Aucun concept trouvé, calcul annulé.")
                return

            # Positions existantes pour warm-start (préservation des repères spatiaux)
            existing_pos = await self.repo.get_existing_positions([VueLayout.physique, VueLayout.arbre])

            new_positions: list[dict[str, Any]] = []

            # ==========================================
            # 3. CALCUL DU LAYOUT PHYSIQUE (Force-Directed sur DiGraph)
            # ==========================================
            G = nx.DiGraph()
            G.add_nodes_from(concept_ids)
            G.add_edges_from([(e.concept_source, e.concept_cible) for e in edges])

            init_pos_3d = {
                cid: existing_pos[(VueLayout.physique, cid)]
                for cid in concept_ids
                if (VueLayout.physique, cid) in existing_pos
            }
            pos_physique = await run_in_threadpool(
                nx.spring_layout,
                G,
                dim=3,
                pos=init_pos_3d or None,
                scale=30.0,
                iterations=100,
            )

            for node_id, coords in pos_physique.items():
                new_positions.append(
                    {
                        "concept_id": int(node_id),
                        "vue": VueLayout.physique,
                        "x": float(coords[0]),
                        "y": float(coords[1]),
                        "z": float(coords[2]),
                    }
                )

            # ==========================================
            # 4. CALCUL DU LAYOUT ARBRE HIERARCHIQUE (DAG condensé)
            # ==========================================
            # Regrouper les composantes horizontales (equivalence / reciproque) en super-nœuds
            horizontal_graph = nx.DiGraph()
            horizontal_graph.add_nodes_from(concept_ids)
            for edge in edges:
                if edge.relation_nature == RelationNature.horizontal.value:
                    horizontal_graph.add_edge(edge.concept_source, edge.concept_cible)
                    horizontal_graph.add_edge(edge.concept_cible, edge.concept_source)

            condensed: nx.DiGraph = nx.condensation(horizontal_graph)
            mapping: dict[int, int] = condensed.graph["mapping"]

            for edge in edges:
                if edge.relation_nature == RelationNature.deductive.value:
                    su = mapping.get(edge.concept_source)
                    sv = mapping.get(edge.concept_cible)
                    if su is not None and sv is not None and su != sv:
                        condensed.add_edge(su, sv)

            super_levels: dict[int, int] = {s: 0 for s in condensed.nodes()}
            if nx.is_directed_acyclic_graph(condensed):
                for su in nx.topological_sort(condensed):
                    for sv in condensed.successors(su):
                        if super_levels[sv] < super_levels[su] + 1:
                            super_levels[sv] = super_levels[su] + 1
            else:
                for _ in range(min(len(condensed), 50)):
                    changed = False
                    for su, sv in condensed.edges():
                        if super_levels[sv] < super_levels[su] + 1:
                            super_levels[sv] = super_levels[su] + 1
                            changed = True
                    if not changed:
                        break

            levels = {cid: super_levels[mapping[cid]] for cid in concept_ids}

            init_pos_2d = {
                cid: (existing_pos[(VueLayout.arbre, cid)][0], existing_pos[(VueLayout.arbre, cid)][2])
                for cid in concept_ids
                if (VueLayout.arbre, cid) in existing_pos
            }
            pos_2d = await run_in_threadpool(
                nx.spring_layout,
                G,
                dim=2,
                pos=init_pos_2d or None,
                scale=40.0,
                iterations=100,
            )

            spacing_y = 15.0  # Espacement vertical
            for node_id, coords in pos_2d.items():
                lvl = levels.get(node_id, 0)
                new_positions.append(
                    {
                        "concept_id": int(node_id),
                        "vue": VueLayout.arbre,
                        "x": float(coords[0]),
                        "y": float(lvl * spacing_y),
                        "z": float(coords[1]),
                    }
                )

            # ==========================================
            # 5. CALCUL DU LAYOUT CHRONOLOGIQUE (Timeline)
            # ==========================================
            def _concept_year(concept_obj: object) -> int | None:
                origin_yr = getattr(concept_obj, "origin_year", None)
                if origin_yr is not None:
                    return int(origin_yr)
                links = sorted(
                    getattr(concept_obj, "mathematicien_links", []),
                    key=lambda link: (link.display_order, link.mathematicien_id),
                )
                primary = next((link.mathematicien for link in links if link.mathematicien), None)
                if not primary:
                    return None
                if primary.birth_year is not None:
                    return int(primary.birth_year)
                if primary.death_year is not None:
                    return int(primary.death_year)
                if primary.date_naissance:
                    return int(primary.date_naissance.year)
                if primary.date_deces:
                    return int(primary.date_deces.year)
                return None

            years_with_data = [yr for c in concepts if (yr := _concept_year(c)) is not None]

            min_year = min(years_with_data) if years_with_data else 1500
            max_year = max(years_with_data) if years_with_data else 2000
            default_year = int(sum(years_with_data) / len(years_with_data)) if years_with_data else 1800

            time_groups: dict[int, list[int]] = {}
            for c in concepts:
                year = _concept_year(c)
                if year is None:
                    year = default_year
                decade = (year // 10) * 10
                time_groups.setdefault(decade, []).append(c.id)

            year_span = (max_year - min_year) if (max_year - min_year) > 0 else 100

            for decade, node_list in time_groups.items():
                z = float(((decade - min_year) / year_span) * 70.0 - 35.0)
                n = len(node_list)

                if n == 1:
                    new_positions.append(
                        {
                            "concept_id": int(node_list[0]),
                            "vue": VueLayout.timeline,
                            "x": 0.0,
                            "y": 0.0,
                            "z": z,
                        }
                    )
                else:
                    radius = max(3.0, math.sqrt(n) * 2.5)
                    for idx, node_id in enumerate(node_list):
                        angle = (2 * math.pi * idx) / n
                        x = radius * math.cos(angle)
                        y = radius * math.sin(angle)
                        new_positions.append(
                            {
                                "concept_id": int(node_id),
                                "vue": VueLayout.timeline,
                                "x": float(x),
                                "y": float(y),
                                "z": z,
                            }
                        )

            # ==========================================
            # 6. SAUVEGARDE EN BASE DE DONNÉES (UPSERT atomique)
            # ==========================================
            await self.repo.upsert_positions(new_positions)
            await self.repo.flush()
            await invalidate_graph_cache()

            logger.info(
                "Layouts VueLayout.physique, VueLayout.arbre et VueLayout.timeline recalculés et upsertés avec succès !"
            )

        except Exception as e:
            logger.error(f"Erreur lors de la sauvegarde des positions : {e}")
            raise InternalServerError("Erreur lors de la mise à jour des positions physiques et structurées.")
