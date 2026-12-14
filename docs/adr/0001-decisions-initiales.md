# ADR — Décisions d'architecture

## ADR-001 : Source des données marchés publics (MVP)

**Statut** : acté (décision utilisateur)
**Contexte** : aucune API officielle des marchés publics marocains n'est garantie. Le PMMP (Trésorerie Générale du Royaume) fait l'objet d'une démarche d'accès à engager.
**Décision** : MVP = import manuel de fichiers (CSV/Excel) + interface connecteur (`TenderSourceAdapter`) prête pour un connecteur futur. Aucun scraping non autorisé.
**Conséquences** : la Phase 3 démarre avec l'import manuel ; un connecteur PMMP pourra être ajouté sans refonte.

## ADR-002 : Fournisseur d'IA

**Statut** : acté
**Décision** : OpenAI / Azure OpenAI via une couche d'abstraction (`app/ai/` : interface + adaptateurs). Le choix Azure vs OpenAI direct se fera selon contraintes de résidence des données (région EU).
**Conséquences** : les données documentaires seront transmises hors Maroc → déclaration CNDP requise (loi 09-08) ; coûts journalisés par analyse (`ai_usage_costs`).

## ADR-003 : Hébergement

**Statut** : acté
**Décision** : cloud EU (OVH/Scaleway) pour la production ; stockage objet S3-compatible. Les données sont hébergées hors Maroc — à couvrir dans la politique de confidentialité et les formalités CNDP.

## ADR-004 : Authentification et sessions

**Statut** : acté
**Décision** : Argon2id pour les mots de passe ; sessions stateful en base (`user_sessions`, token hashé SHA-256) plutôt que JWT — révocation immédiate possible. Cookie HttpOnly/SameSite=Lax, Secure en production.
**Conséquences** : scalabilité horizontale OK (session en base, pas d'état local) ; cleanup des sessions expirées à prévoir (tâche planifiée).
