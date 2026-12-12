---
name: obsidian-vault
description: Maintient les tickets et le Kanban du vault Obsidian mathgraph_obsidian. Use when the user asks to create, qualify, move, close, archive, or audit an Obsidian ticket or the MathGraph Kanban.
---

# Suivi des Tickets Obsidian — MathGraph

Ce skill maintient le sous-vault autonome `../mathgraph_obsidian/` (Kanban `Avancement du projet.md` et dossier `Tickets/`).

## Règles d'Or & Compatibilité `Portfolio_Obsidian`
- **Isolation `Portfolio_Obsidian`** : ne **jamais** écrire dans `Portfolio_Obsidian/`. Ce vault fonctionne en mode pull via `scripts/audit.py`.
- **Anti-doublon SDD** : `mathgraph_obsidian/` sert uniquement au suivi (Kanban, tickets, reprise). Les spécifications et la documentation technique vivent dans `mathgraph_backend/` et `maths_graph_typescript/`.
- **Zéro secret** : ne jamais copier de secrets ou de variables Railway dans les notes.
- **Dépôt Git autonome** : `mathgraph_obsidian/` possède son propre `.git/`. Ne jamais committer ni pousser sans accord explicite (`proposer-commits`).

## Structure du Vault
- `Avancement du projet.md` : tableau Kanban avec les colonnes canoniques (`needs-triage`, `needs-info`, `ready-for-spec`, `ready-for-tickets`, `ready-for-agent`, `blocked`, `in-progress`, `ready-for-review`, `ready-for-human`, `done`, `wontfix`).
- `Tickets/ticket-actif/` : fiches des tickets actifs.
- `Tickets/Archives/` : fiches des tickets terminés ou abandonnés.

## Procédure
1. Vérifier le dépôt avec `git -C ../mathgraph_obsidian status --short` et lire `../mathgraph_obsidian/Avancement du projet.md`.
2. Ne placer un ticket dans `🚀 Prêts pour agent (ready-for-agent)` que si son objectif, ses fichiers cibles et ses critères de sortie sont vérifiables.
3. Lors de la modification du Kanban, préserver intact le bloc `%% kanban:settings ... %%` et l'ordre des autres cartes.
4. Lors de la clôture d'un ticket, déplacer sa fiche vers `Tickets/Archives/`, mettre à jour le wikilink dans `Avancement du projet.md`, cocher `- [x]` et ajouter la date `✅ YYYY-MM-DD`.
5. Rechercher ensuite les tickets `blocked` dans `Tickets/ticket-actif/` qui référençaient ce ticket en prérequis : mettre à jour leurs wikilinks vers `Tickets/Archives/` et débloquer ceux dont tous les prérequis sont désormais livrés (statut et colonne Kanban adaptés).
