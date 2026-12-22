import datetime
import logging
import uuid
from logging.config import dictConfig
from typing import Literal

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.redis_client import redis_db
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.db.database import get_db
from app.db.models import Base, Category, Concept, Mathematicien, Relation, Source, Type as ConceptType, User
from app.main import app
from app.services.comments_service import CommentsService
from app.services.relation_service import infer_relation_nature
from app.schemas.TokenType import TokenPayload
from tests.constants import TEST_PASSWORD, TEST_USER_NAME, TEST_USER_EMAIL, ADMIN_USER_NAME, ADMIN_EMAIL, ADMIN_PASSWORD


TEST_DB_CONFIG = {
    "user": settings.DB_USER,
    "password": settings.DB_PASSWORD,
    "database": "test_fastapi_db",  # FORCE TEST DB TO PREVENT ACCIDENTAL TRUNCATE
    "host": settings.DB_HOST,
    "port": settings.DB_PORT,
}
TEST_SQLALCHEMY_URL = (
    f"postgresql+psycopg://{TEST_DB_CONFIG['user']}:{TEST_DB_CONFIG['password']}"
    f"@{TEST_DB_CONFIG['host']}:{TEST_DB_CONFIG['port']}/{TEST_DB_CONFIG['database']}"
)
test_engine = create_async_engine(TEST_SQLALCHEMY_URL, echo=False)
TestSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
_test_schema_initialized = False


@pytest_asyncio.fixture
async def isolate_concept_cache():
    """Nettoie uniquement les clés de cache des concepts utilisées par ce test."""
    cache_keys: set[str] = set()

    async def isolate(concept_id: int) -> None:
        key = f"mathgraph:concept:{concept_id}"
        cache_keys.add(key)
        await redis_db.delete(key)

    yield isolate

    for key in cache_keys:
        await redis_db.delete(key)


@pytest_asyncio.fixture(autouse=True)
async def setup_test_schema(request: pytest.FixtureRequest):
    """
    Initialise le schéma public pour les tests qui utilisent PostgreSQL.

    Les tests marqués `unit` restent indépendants de la base et peuvent être lancés
    avec `pytest -m unit` sans se connecter ni modifier le schéma de test.
    """
    global _test_schema_initialized
    if request.node.get_closest_marker("unit") or _test_schema_initialized:
        return

    async with test_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE;"))
        await conn.execute(text("CREATE SCHEMA public;"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm;"))
        await conn.run_sync(Base.metadata.create_all)
    _test_schema_initialized = True


@pytest_asyncio.fixture(scope="function")
async def db_session(request: pytest.FixtureRequest):
    """Fournit une session SQLAlchemy asynchrone isolée par transaction (ROLLBACK)."""
    if request.node.get_closest_marker("unit"):
        pytest.fail("Un test marqué `unit` ne peut pas utiliser la fixture `db_session`.")

    conn = await test_engine.connect()
    trans = await conn.begin()

    # join_transaction_mode="create_savepoint" permet aux tests de faire des commits
    # qui seront en fait des savepoints dans la transaction parente (qui sera annulée à la fin)
    session_maker = async_sessionmaker(
        bind=conn, class_=AsyncSession, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )

    async with session_maker() as session:
        yield session

    await trans.rollback()
    await conn.close()


@pytest_asyncio.fixture(scope="function")
async def async_client(db_session: AsyncSession):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="session", autouse=True)
def setup_test_logging():
    """
    Configure le système de logging pour les tests.
    Définit le niveau du gestionnaire de console à DEBUG pour afficher tous les logs.
    """
    test_logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"standard": {"format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s"}},
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "level": "DEBUG",  # <<<<<< ICI : Défini le niveau du gestionnaire de console à DEBUG
            },
            # Si vous voulez également un fichier de log spécifique pour les tests,
            # vous pouvez le configurer ici. Sinon, vous pouvez supprimer ce gestionnaire.
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "standard",
                "level": "DEBUG",
                "filename": "test_app.log",  # Nom de fichier de log distinct pour les tests
                "maxBytes": 10_000_000,
                "backupCount": 1,
                "encoding": "utf8",
            },
        },
        "loggers": {
            "": {  # logger racine
                "handlers": ["console", "file"],  # Attache les gestionnaires à la racine
                "level": "DEBUG",  # Le logger racine est aussi au niveau DEBUG
                "propagate": False,
            },
            "uvicorn.error": {"level": "WARNING"},
        },
    }

    # Applique la configuration de logging spécifique aux tests
    dictConfig(test_logging_config)

    # Optionnel : log de vérification que le setup est bien appliqué
    logging.info("Configuration de logging appliquée pour la session de tests (DEBUG console).")

    # `yield` permet aux tests de s'exécuter
    yield

    # Optionnel : Réinitialiser la configuration de logging après les tests
    # Cela peut être utile pour éviter des interférences si d'autres parties de votre
    # environnement de test ou des exécutions ultérieures nécessitent une configuration différente.
    for handler in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(handler)
        handler.close()
    logging.info("Configuration de logging réinitialisée après la session de tests.")


@pytest.fixture(scope="session")
def password_hashes() -> dict[str, str]:
    """Prépare un hachage bcrypt fixe par mot de passe de test pour la session."""
    return {password: get_password_hash(password) for password in {TEST_PASSWORD, ADMIN_PASSWORD}}


@pytest_asyncio.fixture
async def user_factory(db_session: AsyncSession, password_hashes: dict[str, str]):
    """Crée des utilisateurs isolés avec le rôle et les identifiants demandés."""

    async def create_user(
        *,
        username: str | None = None,
        email: str | None = None,
        password: str = TEST_PASSWORD,
        role: Literal["admin", "moderator", "user"] = "user",
    ) -> User:
        suffix = uuid.uuid4().hex
        user = User(
            id=uuid.uuid4(),
            username=username or f"test-{suffix}",
            email=email or f"{suffix}@example.com",
            password_hash=password_hashes.get(password) or get_password_hash(password),
            is_active=True,
            role=role,
        )
        db_session.add(user)
        await db_session.flush()
        return user

    return create_user


@pytest_asyncio.fixture
async def type_factory(db_session: AsyncSession):
    """Crée des types de concepts isolés sans commit forcé."""

    async def create_type(*, name: str | None = None, requires_proof: bool = True) -> ConceptType:
        suffix = uuid.uuid4().hex[:8]
        concept_type = ConceptType(name=name or f"type-{suffix}", requires_proof=requires_proof)
        db_session.add(concept_type)
        await db_session.flush()
        return concept_type

    return create_type


@pytest_asyncio.fixture
async def category_factory(db_session: AsyncSession):
    """Crée des catégories isolées sans commit forcé."""

    async def create_category(*, nom: str | None = None) -> Category:
        suffix = uuid.uuid4().hex[:8]
        category = Category(nom=nom or f"categorie-{suffix}")
        db_session.add(category)
        await db_session.flush()
        return category

    return create_category


@pytest_asyncio.fixture
async def mathematicien_factory(db_session: AsyncSession):
    """Crée des mathématiciens (auteurs) isolés sans commit forcé."""

    async def create_mathematicien(*, nom: str | None = None) -> Mathematicien:
        suffix = uuid.uuid4().hex[:8]
        author = Mathematicien(nom=nom or f"mathematicien-{suffix}")
        db_session.add(author)
        await db_session.flush()
        return author

    return create_mathematicien


@pytest_asyncio.fixture
async def source_factory(db_session: AsyncSession):
    """Crée des sources bibliographiques isolées sans commit forcé."""

    async def create_source(
        *,
        titre: str | None = None,
        auteur: str = "Auteur Test",
        annee: int | None = 2020,
        url: str | None = None,
        type: str = "livre",
    ) -> Source:
        suffix = uuid.uuid4().hex[:8]
        source = Source(
            titre=titre or f"Source {suffix}",
            auteur=auteur,
            annee=annee,
            url=url,
            type=type,
        )
        db_session.add(source)
        await db_session.flush()
        return source

    return create_source


@pytest_asyncio.fixture
async def concept_factory(db_session: AsyncSession, type_factory):
    """Crée des concepts isolés avec un type par défaut si non précisé."""

    async def create_concept(
        *,
        nom: str | None = None,
        enonce: str = "Énoncé de test",
        demonstration: str | None = None,
        verification: bool = False,
        type_id: int | None = None,
        category_id: int | None = None,
        origin_year: int | None = None,
        year_precision: str = "unknown",
        summary_intuitive: str | None = None,
        historical_context: str | None = None,
    ) -> Concept:
        suffix = uuid.uuid4().hex[:8]
        resolved_type_id = type_id if type_id is not None else (await type_factory()).id
        concept = Concept(
            nom=nom or f"Concept {suffix}",
            enonce=enonce,
            demonstration=demonstration,
            verification=verification,
            type_id=resolved_type_id,
            category_id=category_id,
            origin_year=origin_year,
            year_precision=year_precision,
            summary_intuitive=summary_intuitive,
            historical_context=historical_context,
        )
        db_session.add(concept)
        await db_session.flush()
        return concept

    return create_concept


@pytest_asyncio.fixture
async def relation_factory(db_session: AsyncSession):
    """Crée des relations typées entre concepts avec inférence automatique de relation_nature."""

    async def create_relation(
        source: Concept | int,
        target: Concept | int,
        *,
        type_relation: str = "implication",
        relation_nature: str | None = None,
        description: str | None = None,
    ) -> Relation:
        source_id = source.id if isinstance(source, Concept) else source
        target_id = target.id if isinstance(target, Concept) else target
        nature = relation_nature or infer_relation_nature(type_relation)
        relation = Relation(
            concept_source=source_id,
            concept_cible=target_id,
            type_relation=type_relation,
            relation_nature=nature,
            description=description,
        )
        db_session.add(relation)
        await db_session.flush()
        return relation

    return create_relation


@pytest_asyncio.fixture
async def setup_test_user(user_factory):
    user = await user_factory(username=TEST_USER_NAME, email=TEST_USER_EMAIL)
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "password_hash": user.password_hash,
        "is_active": user.is_active,
        "role": user.role,
    }


@pytest_asyncio.fixture
async def admin_user(user_factory):
    return await user_factory(username=ADMIN_USER_NAME, email=ADMIN_EMAIL, password=ADMIN_PASSWORD, role="admin")


@pytest_asyncio.fixture
async def moderator_user(user_factory):
    return await user_factory(role="moderator")


@pytest_asyncio.fixture(scope="function")
async def setup_test_type(db_session: AsyncSession):
    result = await db_session.execute(
        text("INSERT INTO concept_types (name) VALUES (:type_val) RETURNING *"), {"type_val": "Type 1"}
    )

    await db_session.commit()

    type_row = dict(result.mappings().first())
    type_row["type"] = type_row["name"]

    yield type_row


@pytest_asyncio.fixture(scope="function")
async def setup_test_concept(db_session: AsyncSession, setup_test_type):
    type_id = setup_test_type["id"]
    result = await db_session.execute(
        text(
            "INSERT INTO concepts (nom, enonce, demonstration, type_id) VALUES (:nom, :enonce, :demo, :type_id) RETURNING *"
        ),
        {"nom": "Concept 1", "enonce": "Enonce 1", "demo": "Demonstration 1", "type_id": type_id},
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_test_mathematicien(db_session: AsyncSession):
    result = await db_session.execute(
        text("INSERT INTO mathematiciens (nom) VALUES (:nom) RETURNING *"), {"nom": "Mathematicien 1"}
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_test_categorie(db_session: AsyncSession):
    result = await db_session.execute(
        text("INSERT INTO categories (nom) VALUES (:nom) RETURNING *"), {"nom": "Categorie 1"}
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_test_source(db_session: AsyncSession):
    result = await db_session.execute(
        text("INSERT INTO sources (titre, auteur) VALUES (:titre, :auteur) RETURNING *"),
        {"titre": "Source 1", "auteur": "Auteur 1"},
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_reset_token(db_session: AsyncSession, setup_test_user):
    from app.core.security import hash_token

    user = setup_test_user
    time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    raw_token = "token"
    result = await db_session.execute(
        text(
            "INSERT INTO password_reset_tokens (user_id, token_sha256, expires_at) "
            "VALUES (:user_id, :token_sha256, :expires_at) RETURNING *"
        ),
        {"user_id": user["id"], "token_sha256": hash_token(raw_token), "expires_at": time},
    )
    await db_session.commit()
    row = dict(result.mappings().first())
    row["token"] = raw_token
    yield row


# Fixture pour obtenir une instance du CommentsService
@pytest.fixture
def comments_service_instance(db_session: AsyncSession):
    return CommentsService(db_session)


@pytest_asyncio.fixture(scope="function")
async def setup_test_comment(db_session: AsyncSession, setup_test_concept, setup_test_user):
    result = await db_session.execute(
        text(
            """
             INSERT INTO comments (concept_id, user_id, content, field, parent_id)
             VALUES (:concept_id, :user_id, :content, :field, :parent_id)
             RETURNING id, concept_id, user_id, content, created_at, updated_at, parent_id, is_deleted, field
             """
        ),
        {
            "concept_id": setup_test_concept["id"],
            "user_id": setup_test_user["id"],
            "content": "Initial test comment",
            "field": "general",
            "parent_id": None,
        },
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_test_source_full(db_session: AsyncSession):
    result = await db_session.execute(
        text(
            "INSERT INTO sources (titre, auteur, annee, url, type) VALUES (:titre, :auteur, :annee, :url, :type) RETURNING *"
        ),
        {
            "titre": "Full Test Source",
            "auteur": "Full Author",
            "annee": 2020,
            "url": "http://full.com",
            "type": "livre",
        },
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_full_test_concept(
    db_session: AsyncSession,
    setup_test_type,
    setup_test_categorie,
    setup_test_mathematicien,
    setup_test_user,
    setup_test_source_full,
):
    # Insert a base concept
    result = await db_session.execute(
        text(
            """
             INSERT INTO concepts (nom, enonce, demonstration, verification, type_id, category_id)
             VALUES (:nom, :enonce, :demo, :verif, :type_id, :cat_id)
             RETURNING *
             """
        ),
        {
            "nom": "Full Test Concept",
            "enonce": "Enonce complet du concept de test.",
            "demo": "Demonstration complete du concept de test.",
            "verif": True,
            "type_id": setup_test_type["id"],
            "cat_id": setup_test_categorie["id"],
        },
    )
    concept = dict(result.mappings().first())
    concept_id = concept["id"]

    await db_session.execute(
        text(
            """
            INSERT INTO concept_mathematiciens (concept_id, mathematicien_id, attribution_role, display_order)
            VALUES (:cid, :mid, 'auteur', 0)
            """
        ),
        {"cid": concept_id, "mid": setup_test_mathematicien["id"]},
    )

    # Add aliases
    await db_session.execute(
        text("INSERT INTO aliases (concept_id, alias) VALUES (:cid, :alias1)"),
        {"cid": concept_id, "alias1": "Full Alias A"},
    )
    await db_session.execute(
        text("INSERT INTO aliases (concept_id, alias) VALUES (:cid, :alias2)"),
        {"cid": concept_id, "alias2": "Full Alias B"},
    )

    # Link the full source
    await db_session.execute(
        text("INSERT INTO concepts_sources (concept_id, source_id) VALUES (:cid, :sid)"),
        {"cid": concept_id, "sid": setup_test_source_full["id"]},
    )

    # Add a foreign name
    await db_session.execute(
        text(
            "INSERT INTO foreign_names (concept_id, translated_name, language_code) "
            "VALUES (:cid, :translated_name, :language_code)"
        ),
        {"cid": concept_id, "translated_name": "Complete Foreign Name", "language_code": "en"},
    )

    # Add a related concept for relations
    res_related = await db_session.execute(
        text(
            "INSERT INTO concepts (nom, enonce, demonstration, type_id) VALUES (:nom, :enonce, :demo, :type_id) RETURNING id"
        ),
        {
            "nom": "Related Concept for Full Test",
            "enonce": "Enonce du concept lié",
            "demo": "Demo du concept lié",
            "type_id": setup_test_type["id"],
        },
    )
    related_concept_id = res_related.mappings().first()["id"]

    # Add a relation
    await db_session.execute(
        text(
            "INSERT INTO relations (concept_source, concept_cible, type_relation, description) VALUES (:c_source, :c_cible, :type_rel, :desc)"
        ),
        {
            "c_source": concept_id,
            "c_cible": related_concept_id,
            "type_rel": "implication",
            "desc": "Description de la relation complète.",
        },
    )

    await db_session.commit()

    yield {
        "concept": concept,
        "aliases": ["Full Alias A", "Full Alias B"],
        "source": setup_test_source_full,
        "foreign_name": {"translated_name": "Complete Foreign Name", "language_code": "en"},
        "related_concept_id": related_concept_id,
        "user_id": setup_test_user["id"],
        "username": setup_test_user["username"],
        "type": setup_test_type["name"],
        "mathematicien": setup_test_mathematicien["nom"],
        "categorie": setup_test_categorie["nom"],
    }


@pytest_asyncio.fixture(scope="function")
async def setup_graph(db_session: AsyncSession, setup_test_concept):
    node = {"id": setup_test_concept["id"], "nom": setup_test_concept["nom"], "type_id": setup_test_concept["type_id"]}
    posDict = {"x": 100, "y": 100, "z": 100}
    node["position"] = posDict

    await db_session.execute(
        text("INSERT INTO positions (concept_id, x, y, z, vue) VALUES (:cid, :x, :y, :z, :vue)"),
        {"cid": setup_test_concept["id"], "x": posDict["x"], "y": posDict["y"], "z": posDict["z"], "vue": "physique"},
    )
    await db_session.commit()
    yield node


@pytest_asyncio.fixture(scope="function")
async def setup_two_concepts(db_session: AsyncSession):
    concept1_name = "Concept Source Test"
    concept2_name = "Concept Cible Test"

    # Check if type exists
    res_type = await db_session.execute(
        text("SELECT id FROM concept_types WHERE name = :type"), {"type": "Type de Test"}
    )
    type_row = res_type.mappings().first()

    if not type_row:
        res_new_type = await db_session.execute(
            text("INSERT INTO concept_types (name) VALUES (:type) RETURNING *"), {"type": "Type de Test"}
        )
        type_row = res_new_type.mappings().first()

    type_id = type_row["id"]

    res_c1 = await db_session.execute(
        text("INSERT INTO concepts (nom, type_id, enonce) VALUES (:nom, :type_id, :enonce) RETURNING id"),
        {"nom": concept1_name, "type_id": type_id, "enonce": "Enonce 1"},
    )
    concept1_id = res_c1.mappings().first()["id"]

    res_c2 = await db_session.execute(
        text("INSERT INTO concepts (nom, type_id, enonce) VALUES (:nom, :type_id, :enonce) RETURNING id"),
        {"nom": concept2_name, "type_id": type_id, "enonce": "Enonce 2"},
    )
    concept2_id = res_c2.mappings().first()["id"]

    await db_session.commit()

    yield {
        "concept1_id": concept1_id,
        "concept1_name": concept1_name,
        "concept2_id": concept2_id,
        "concept2_name": concept2_name,
    }


@pytest_asyncio.fixture(scope="function")
async def setup_tag(db_session: AsyncSession):
    result = await db_session.execute(text("INSERT INTO tags (name) VALUES (:name) RETURNING *"), {"name": "Tag 1"})
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture(scope="function")
async def setup_tag_concept(db_session: AsyncSession, setup_test_concept):
    res_tag = await db_session.execute(text("INSERT INTO tags (name) VALUES (:name) RETURNING *"), {"name": "Tag 1"})
    tag = res_tag.mappings().first()

    await db_session.execute(
        text("INSERT INTO concept_tags (concept_id, tag_id) VALUES (:cid, :tid)"),
        {"cid": setup_test_concept["id"], "tid": tag["id"]},
    )
    await db_session.commit()
    yield dict(tag)


@pytest_asyncio.fixture(scope="function")
async def setup_fav_user(db_session: AsyncSession, setup_test_user, setup_test_concept):
    result = await db_session.execute(
        text("INSERT INTO user_favorites (user_id, concept_id) VALUES (:uid, :cid) RETURNING *"),
        {"uid": setup_test_user["id"], "cid": setup_test_concept["id"]},
    )
    await db_session.commit()
    yield dict(result.mappings().first())


@pytest_asyncio.fixture
async def setup_user_token_admin(admin_user):
    """Fournit un jeton signé sans répéter la vérification bcrypt dans chaque test API."""
    token = create_access_token(
        TokenPayload(sub=admin_user.username, id=admin_user.id, role=admin_user.role, jti=uuid.uuid4()),
        expires_delta=datetime.timedelta(minutes=15),
    )
    return {"access_token": token, "token_type": "bearer"}
