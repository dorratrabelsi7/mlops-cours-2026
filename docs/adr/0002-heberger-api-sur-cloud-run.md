# ADR-0002 — Héberger l'API publique sur Google Cloud Run

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @dorratrabelsi7
- **Relu par :** personne (travail en solo)
- **Périmètre :** socle (Lab 10, déploiement cloud)
- **Liens :** PR #26, `cloud/README.md`

## Contexte

L'API doit répondre en HTTPS, publiquement, jusqu'à la publication des notes. Le crédit de 50 $
est partagé avec d'autres projets : le coût doit rester minimal. Le trafic attendu est très
faible (jury, quelques essais). L'image de la CI est autonome et déjà publique sur GHCR.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| **Google Cloud Run** | S'arrête sans trafic ; quota gratuit mensuel ; prend l'image de GHCR | Démarrage à froid |
| AWS ECS Express Mode | Compte AWS Academy disponible | Équilibreur de charge facturé en continu |
| Cluster managé (GKE) avec KServe | Identique au socle | Nœuds facturés en continu, sans rapport avec le trafic |

## Décision

Nous utilisons Cloud Run, avec **0 instance sans trafic et 1 au maximum**, 1 CPU et 512 Mio
(l'API en utilise environ 170). Le service tourne avec un compte sans aucun rôle, n'enregistre pas
les données saisies et limite une requête à 100 demandes. Une alerte prévient à 0,50 $ puis 1 $.

## Conséquences

- **Positives :** coût proche de zéro ; même image et même modèle que la production kind.
- **Négatives / dette acceptée :** la première requête après une pause attend le démarrage ; une
  instance unique ne tient pas une forte charge ; l'alerte ne bloque pas les dépenses ; le
  déploiement reste une commande manuelle, il n'est pas lancé par la CI.
- **Vérification :** `cloud/verify.sh` contrôle la santé, la version du modèle et une prédiction.
