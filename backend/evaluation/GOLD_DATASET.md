# Jeu de référence IA (section 25.2)

## Objectif

Mesurer la qualité réelle de l'extraction CPS : « l'IA n'invente jamais ».

## Format attendu

Chaque document de référence (`gold_documents` table ou fichiers hors dépôt) :

```json
{
  "name": "AO-2025-001-travaux.pdf",
  "language": "fr|ar|mixed",
  "doc_kind": "travaux|fournitures|services|it",
  "storage_key": "...",
  "annotations": {
    "required_documents": [
      {"label": "Attestation fiscale", "page": 3, "excerpt": "..."}
    ],
    "deadline": {"value": "2025-06-30", "page": 1, "excerpt": "..."},
    "provisional_guarantee": {"value": "150000", "page": 2, "excerpt": "..."}
  }
}
```

## Métriques calculées

- Rappel / Précision : liste des documents requis (par label normalisé)
- Exactitude : date limite, caution provisoire (valeur + page)
- Taux d'hallucination : valeurs extraites absentes du document source
- Citations vérifiables : % d'excerpts retrouvés dans le texte extrait (cible 100 %)

## Seuils MVP (section 25.2)

| Indicateur | Seuil |
|---|---|
| Rappel documents requis | ≥ 90 % |
| Précision documents requis | ≥ 90 % |
| Date limite + caution correctes | ≥ 95 % |
| Valeurs inventées | ≤ 1 % |
| Citations vérifiables | 100 % |

Les seuils sont ajustés après la première mesure, avec accord du porteur.

## Exécution

```bash
cd backend
DATABASE_URL=... python -m evaluation.run_evaluation
```

Le script itère sur `gold_documents`, lance le pipeline `analyze_document`,
compare aux annotations et écrit un `evaluation_runs`. Les documents sources
sont confidentiels : ils ne sont JAMAIS commités dans le dépôt.
