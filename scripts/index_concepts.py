import argparse
import asyncio
import os
import sys
from urllib.parse import urlsplit

# Ajouter le répertoire parent au sys.path pour les imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.db.models import Concept
from app.services.embedding_service import embedding_service


def require_local_development_write(parser: argparse.ArgumentParser) -> None:
    if settings.ENVIRONMENT != "development":
        parser.error("ce script est réservé à ENVIRONMENT=development")
    database = urlsplit(settings.DATABASE_URL)
    if not database.scheme.startswith("sqlite") and database.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("la base configurée n'est pas locale; écriture bloquée")


async def main():
    async with AsyncSessionLocal() as session:
        # Récupérer tous les concepts
        result = await session.execute(select(Concept))
        concepts = result.scalars().all()

        print(f"Indexation de {len(concepts)} concepts en cours...")

        for idx, concept in enumerate(concepts):
            # Créer le texte à vectoriser (nom + énoncé)
            text_to_embed = f"{concept.nom}. {concept.enonce}"
            embedding = embedding_service.get_embedding(text_to_embed)
            concept.embedding = embedding

            if (idx + 1) % 10 == 0:
                print(f"{idx + 1} / {len(concepts)} concepts traités...")

        await session.commit()
        print("Mise à jour des embeddings terminée avec succès.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recalcule et enregistre les embeddings des concepts.")
    parser.add_argument(
        "--confirm-write",
        action="store_true",
        help="confirme l'écriture des embeddings dans la base configurée",
    )
    args = parser.parse_args()

    require_local_development_write(parser)
    if not args.confirm_write:
        parser.error("ajoute --confirm-write pour autoriser l'écriture en base")

    asyncio.run(main())
