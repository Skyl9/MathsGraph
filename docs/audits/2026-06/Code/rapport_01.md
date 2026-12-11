# Rapport d'Audit : Duplication de Code (MathGraph)

## Résumé exécutif
L'audit du projet MathGraph a révélé plusieurs zones de duplication de code, tant sur le backend que sur le frontend. Les principales redondances se situent au niveau des opérations CRUD (Repositories et Services) côté backend, et de la structure d'affichage des listes d'entités côté frontend.

**Total des duplications majeures identifiées :** 3 patterns principaux.
**Top des refactorisations à fort impact :**
1. Création d'un `BaseRepository[T]` générique dans le backend pour centraliser les appels SQLAlchemy.
2. Création d'un composant frontend `EntityList<T>` pour harmoniser l'affichage des listes (Types, Catégories, Mathématiciens, Concepts).
3. Centralisation de la logique de vérification des droits d'accès (`admin/moderator`) dans les services backend via une fonction centralisée ou un décorateur.

---

## Section Backend

### Pattern 1 : Logique CRUD identique dans les Repositories
- **Fichiers concernés :**
  - `app/repositories/category_repository.py`
  - `app/repositories/type_repository.py`
  - `app/repositories/tags_repository.py`
  - `app/repositories/mathematicien_repository.py`
- **Description :** Les méthodes `get_all`, `get_by_id`, `get_by_name`, `add` et `flush` répètent les mêmes appels SQLAlchemy pour chaque modèle.
- **Extrait dupliqué :**
```python
# category_repository.py
async def get_by_id(self, id_category: int):
    return await self.db.get(Category, id_category)

async def add(self, category: Category):
    self.db.add(category)
    await self.db.flush()
    return category

# type_repository.py
async def get_by_id(self, id_type: int):
    return await self.db.get(Type, id_type)

async def add(self, t: Type):
    self.db.add(t)
    await self.db.flush()
```
- **Refactorisation proposée :** Créer un `BaseRepository[T]` générique.
```python
from typing import TypeVar, Generic
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

T = TypeVar("T")

class BaseRepository(Generic[T]):
    def __init__(self, model: type[T], db: AsyncSession):
        self.model = model
        self.db = db

    async def get_by_id(self, id: int) -> T | None:
        return await self.db.get(self.model, id)

    async def add(self, entity: T) -> T:
        self.db.add(entity)
        await self.db.flush()
        return entity
```

### Pattern 2 : Vérification des rôles et mise à jour standard dans les Services
- **Fichiers concernés :**
  - `app/services/category_service.py`
  - `app/services/type_service.py`
  - `app/services/mathematicien_service.py`
  - `app/services/tags_service.py`
- **Description :** La vérification du rôle (`admin`, `moderator`) et la mise à jour conditionnelle (Whitelist des champs + `setattr`) est répétée partout lors des `update_*` et `add_*`.
- **Refactorisation proposée :** Créer une fonction utilitaire pour vérifier les permissions ou un décorateur, ainsi qu'une méthode utilitaire pour l'update dynamique.
```python
# Exemple d'extraction
def verify_admin_moderator(current_user: dict):
    role = current_user.get("role", "").lower() if current_user else ""
    if role not in ["admin", "moderator"]:
        raise ForbiddenException(detail="Vous n'avez pas les droits pour modifier cette ressource.")
```

---

## Section Frontend

### Pattern 3 : Composants d'affichage de listes (`List Pages`)
- **Fichiers concernés :**
  - `src/pages/CategoryList.tsx`
  - `src/pages/TypeList.tsx`
  - `src/pages/ConceptList.tsx`
  - `src/pages/MathematicienList.tsx`
- **Description :** Structure JSX globale, gestion d'erreurs, état de chargement (`ListSkeleton`), configuration `framer-motion`, liste virtuelle `react-window` et le fallback statique caché pour le SEO sont intégralement copiés-collés entre les pages avec quelques variables modifiées.
- **Extrait dupliqué :**
```tsx
{loading && <ListSkeleton count={6} />}
{error && <Alert severity="error">{error instanceof Error ? error.message : t("entities.error_occurred")}</Alert>}
{!loading && !error && (
  <motion.div variants={containerVariants} initial="hidden" animate="show">
    {/* React-window List et fallback SEO répétés à l'identique */}
  </motion.div>
)}
```
- **Refactorisation proposée :** Créer un composant générique `EntityList<T>` pour centraliser toute cette logique d'UI.
```tsx
interface EntityListProps<T> {
  queryKey: string[];
  queryFn: () => Promise<T[]>;
  title: string;
  renderItem: (item: T, index: number, style: any) => React.ReactNode;
  seoLinkFn: (item: T) => { url: string; label: string };
  emptyMessage: string;
}

export function EntityList<T>(props: EntityListProps<T>) {
  // Encapsulation de useQuery, des Skeletons, Alertes d'erreurs et de Framer-Motion List.
}
```

---

## Tableau Récapitulatif

| Pattern | Fichiers affectés | Lignes dupliquées (est.) | Priorité | Refactorisation proposée |
|---------|--------------------|---------------------------|-----------|---------------------------|
| Repositories CRUD | `category_repository.py`, `type_repository.py`, etc. | ~150 | 🔴 Haute | `BaseRepository[T]` avec génériques SQLAlchemy |
| Services Security & CRUD | `category_service.py`, `type_service.py`, etc. | ~100 | 🔴 Haute | Centraliser l'autorisation (`verify_admin_moderator`) et l'Update |
| Listes d'entités JSX | `CategoryList.tsx`, `TypeList.tsx`, etc. | ~600 | 🔴 Haute | Composant générique `EntityList<T>` encapsulant `useQuery` et le rendu |
