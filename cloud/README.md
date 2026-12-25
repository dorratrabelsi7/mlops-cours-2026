# API de scoring sur Google Cloud Run

Même image que la production kind : celle de `k8s/overlays/prod`, construite et testée par la CI.
Elle est publique sur GHCR et contient le modèle `@champion` ; aucun secret n'est nécessaire.

```bash
gcloud auth login                                # une fois, dans le navigateur
PROJECT_ID=mon-projet ./cloud/deploy.sh          # déploie, puis vérifie
./cloud/verify.sh https://url-du-service         # vérifie seulement
PROJECT_ID=mon-projet ./cloud/deploy.sh 2.1.11   # revient à un tag précis
```

| Réglage | Valeur | Raison |
|---|---|---|
| Instances | 0 à 1 | Rien à payer pour le calcul sans trafic, dépense bornée en cas d'abus |
| Ressources | 1 CPU, 512 Mio | L'API utilise environ 170 Mio |
| Accès | Public | Demandé par le projet (`/docs` ouvert depuis un téléphone) |
| Identité | Compte de service sans rôle | L'API n'appelle aucun service Google |
| `LOG_PREDICTIONS` | `false` | On n'enregistre pas ce que saisissent les visiteurs |
| `MAX_BATCH` | 100 | Limite la taille d'une requête |

L'image reste sur GHCR : aucun stockage n'est payé chez Google. Le service ne consomme que pendant
les requêtes, dans la limite du quota gratuit mensuel de Cloud Run, partagé entre tous les projets
du même compte de facturation. Pour tout arrêter, supprimer le service (commande plus bas).

Sans trafic, l'instance s'arrête : la première requête attend le démarrage. Appeler `/health`
quelques minutes avant la soutenance.

Supprimer après la publication des notes :
`gcloud run services delete scoring-api --region europe-west1 --project mon-projet`.
