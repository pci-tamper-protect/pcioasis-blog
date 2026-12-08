---
title: "Migrer de Cloud Build vers GitHub Actions avec la fédération d'identité de charge de travail"
slug: migrating-cloud-build-gha-wif
date: 2026-06-23
category: secure-devops
series: wif-gcp-cicd
series_part: 3
tags: [github-actions, workload-identity-federation, gcp, cloud-run, ci-cd, security, pci-dss]
author: Aya Ibrahim Mehjez
---

# Migrer de Cloud Build vers GitHub Actions avec la fédération d'identité de charge de travail

Cet article documente la migration de la CI/CD de `pcioasis-payments` de Cloud Build vers GitHub Actions à l'aide de la fédération d'identité de charge de travail (WIF). Il s'agit d'un compte rendu de mise en œuvre concret (identifiants de projets précis, noms de scripts et choix d'ordonnancement exacts que nous avons faits), et non d'un tutoriel général.

Si vous souhaitez le contexte conceptuel sur WIF, lisez d'abord la [partie 1](./2026-04-15-replacing-gcp-credentials-in-cicd-with-wif.md). Cet article suppose que vous comprenez ce que fait WIF et se concentre sur la manière dont nous l'avons appliqué.

---

## Pourquoi nous avons quitté Cloud Build

Cloud Build présente un avantage réel lorsque votre pipeline se trouve entièrement dans GCP : l'exécuteur est une ressource GCP, il dispose donc d'une identité GCP native sans aucune négociation d'identifiants. Pour une petite équipe qui déploie un seul service, cette simplicité est réelle.

Le problème est que les déclencheurs Cloud Build sont configurés dans la console GCP, et non dans le dépôt. Pour comprendre ce qui s'exécute lors d'un push sur `main`, il faut regarder à deux endroits : le code du workflow dans le dépôt et la configuration du déclencheur dans la console. Ces deux sources de vérité finissent par diverger. Nous avons eu des cas où le déclencheur de la console pointait vers une branche qui n'existait plus, et d'autres où un `cloudbuild.yaml` avait été mis à jour dans le dépôt sans que personne ne mette à jour les variables de substitution du déclencheur.

GitHub Actions résout ce problème en plaçant l'intégralité de la définition du pipeline (déclencheurs, étapes, variables d'environnement, étapes d'approbation) dans le dépôt. Une seule source de vérité, relue dans les PR, visible dans le même `git blame` que le code de l'application. Pour un système dans le périmètre PCI, cette différence d'auditabilité compte.

Le coût du passage à GHA est que les exécuteurs se trouvent hors de GCP : l'identité native disparaît. Il faut un mécanisme pour les authentifier. La mauvaise réponse est une clé de compte de service stockée. La bonne réponse est WIF.

---

## La situation de départ

Avant cette migration, `pcioasis-payments` était déployé via un déclencheur Cloud Build dans chaque projet GCP (`payments-pcioasis-stg` et `payments-pcioasis-prd`). Le compte de service Cloud Build disposait des permissions nécessaires pour pousser des images vers Artifact Registry et déployer sur Cloud Run. Aucun identifiant n'était stocké dans GitHub : l'identité GCP native de Cloud Build prenait tout en charge.

Les lacunes étaient les suivantes :

- **Aucune étape d'approbation pour la production.** Les déclencheurs Cloud Build se lancent immédiatement après un push. Il n'existait aucun point de contrôle humain avant qu'un commit n'atteigne `payments-pcioasis-prd`.
- **Configuration du pipeline répartie entre deux systèmes.** Le `cloudbuild.yaml` du dépôt et la configuration du déclencheur dans la console étaient des artefacts distincts.
- **Aucun contrôle de la concurrence.** Deux pushs rapprochés sur `main` pouvaient produire deux exécutions Cloud Build simultanées déployant des images différentes vers le même service Cloud Run.

---

## L'architecture retenue

### Deux comptes de service par environnement

La conception utilise deux identités distinctes par environnement, l'une pour le pipeline CI/CD, l'autre pour le service en cours d'exécution :

**Compte de service de déploiement** (`github-cloudrun-deploy@<project>.iam.gserviceaccount.com`) : utilisé par GitHub Actions lors d'un déploiement. Il dispose exactement des permissions nécessaires à un déploiement, et de rien de plus :
- `roles/secretmanager.secretAccessor` : pour récupérer le secret `.env` pendant le build
- `roles/artifactregistry.writer` : pour pousser les images Docker vers Artifact Registry
- `roles/run.admin` : pour déployer sur Cloud Run

**Compte de service d'exécution** (`cloudrun-runtime@<project>.iam.gserviceaccount.com`) : associé au service Cloud Run lui-même. Il ne dispose que des permissions nécessaires à l'application en cours d'exécution, sans aucune permission de déploiement. Le compte de service de déploiement n'est jamais associé au service en production.

Cette séparation signifie qu'un identifiant de déploiement compromis ne peut pas servir à élever les permissions à l'exécution, et qu'un identifiant d'exécution compromis ne peut pas servir à pousser de nouvelles images ni à déclencher des déploiements.

### Un seul pool WIF, partagé entre tous les projets

Le pool d'identités de charge de travail réside dans un projet partagé dédié, `wif-pcioasis-global`, et non dans le projet stg ou prd. Chaque compte de service de tous les projets fait référence au même pool et au même fournisseur. Ajouter à WIF le compte de service de déploiement d'un nouveau service ne nécessite pas de créer une nouvelle infrastructure de pool.

```
wif-pcioasis-global (project number: 915700598355)
└── Pool: github-actions-pool
    └── Provider: github-oidc

payments-pcioasis-stg
└── SA: github-cloudrun-deploy@payments-pcioasis-stg   ← WIF binding: env == "stg"
└── SA: cloudrun-runtime@payments-pcioasis-stg

payments-pcioasis-prd
└── SA: github-cloudrun-deploy@payments-pcioasis-prd   ← WIF binding: env == "prd"
└── SA: cloudrun-runtime@payments-pcioasis-prd
```

L'association WIF de chaque compte de service de déploiement est limitée à la fois au dépôt (`pci-tamper-protect/pcioasis-payments`) et à l'environnement GitHub (`stg` ou `prd`). Un job exécuté dans l'environnement `stg` ne peut pas emprunter l'identité du compte de service de déploiement prd : la condition d'attribut ne correspond pas.

---

## Les scripts de mise en place

La mise en place est orchestrée par un petit ensemble de scripts shell numérotés dans `deploy/`. Ils délèguent à des scripts WIF partagés du dépôt `pcioasis-ops`, qui contiennent la logique d'infrastructure générique et réutilisable. Les scripts numérotés fournissent la configuration propre à chaque service.

### `01-setup-env.sh`

À exécuter une fois par environnement pour provisionner toute l'infrastructure GCP :

```bash
./01-setup-env.sh --env stg
./01-setup-env.sh --env prd
```

En interne, il exécute deux étapes dans l'ordre.

**Étape A** : crée le compte de service de déploiement et configure son association WIF :

```bash
bash "$WIF_SCRIPTS/02-create-sa.sh" \
  --sa-name     "github-cloudrun-deploy" \
  --sa-project  "payments-pcioasis-stg" \
  --repo        "pci-tamper-protect/pcioasis-payments" \
  --environment "stg" \
  --pool-project "wif-pcioasis-global" \
  --roles       ".:roles/secretmanager.secretAccessor \
                 .:roles/artifactregistry.writer \
                 .:roles/run.admin"
```

**Étape B** : crée le dépôt Artifact Registry, le compte de service d'exécution et les autres associations IAM :

```bash
bash "$WIF_SCRIPTS/03-setup-cloudrun-infra.sh" \
  --project         "payments-pcioasis-stg" \
  --service         "payments-pcioasis-stg" \
  --region          "us-central1" \
  --ar-repo         "payments-pcioasis-stg" \
  --runtime-sa-name "cloudrun-runtime" \
  --deploy-sa       "github-cloudrun-deploy@payments-pcioasis-stg.iam.gserviceaccount.com" \
  --env-var         "ENVIRONMENT=stg"
```

L'étape A doit être terminée avant l'étape B. Le script d'infrastructure accorde au compte de service de déploiement le rôle `iam.serviceAccountUser` sur le compte de service d'exécution (requis pour `gcloud run deploy --service-account`), et cette attribution échoue si le compte de service de déploiement n'existe pas encore.

### `03-set-github-vars.sh`

Définit le nom de ressource du fournisseur WIF comme variable GitHub Actions au niveau du dépôt :

```bash
gh variable set WIF_PROVIDER \
  --body "projects/915700598355/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc" \
  --repo "pci-tamper-protect/pcioasis-payments"
```

`WIF_PROVIDER` est une *variable* GitHub, pas un secret. Le nom de ressource du fournisseur n'est pas sensible : c'est un identifiant public, et le traiter comme un secret ajoute de la friction sans apporter de sécurité. `deploy-stg.yml` et `deploy-prd.yml` le lisent tous deux depuis `vars.WIF_PROVIDER` : une seule variable sert donc les deux environnements.

### `05-switch-runtime-sa.sh`

Fait passer le service Cloud Run en production sur le compte de service d'exécution dédié :

```bash
./05-switch-runtime-sa.sh --env stg
./05-switch-runtime-sa.sh --env prd
```

Ce script est volontairement séparé de `01-setup-env.sh` et n'est exécuté qu'après un déploiement réussi de bout en bout par le nouveau workflow GHA. L'exécuter avant la validation laisserait le service fonctionner sous le nouveau compte de service d'exécution sans chemin de déploiement confirmé : si le premier déploiement GHA échouait ensuite, la reprise nécessiterait de rétablir manuellement le compte de service.

---

## Les workflows

`deploy-stg.yml` et `deploy-prd.yml` suivent la même structure. Les différences portent sur les branches de déclenchement, les identifiants de projets, le nom de l'environnement et le nom du secret.

```yaml
# deploy-stg.yml (abbreviated for readability)
on:
  push:
    branches: [stg]
  pull_request:
    branches: [stg]

concurrency:
  group: deploy-stg
  cancel-in-progress: false

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: stg

    permissions:
      contents: read
      id-token: write   # required for WIF OIDC token

    env:
      PROJECT_ID: payments-pcioasis-stg
      REGION: us-central1
      SERVICE: payments-pcioasis-stg
      AR_IMAGE: us-central1-docker.pkg.dev/payments-pcioasis-stg/payments-pcioasis-stg/payments-pcioasis-stg
      RUNTIME_SA: cloudrun-runtime@payments-pcioasis-stg.iam.gserviceaccount.com

    steps:
      - uses: actions/checkout@v4

      - name: Authenticate to GCP
        uses: google-github-actions/auth@v2
        with:
          workload_identity_provider: ${{ vars.WIF_PROVIDER }}
          service_account: github-cloudrun-deploy@payments-pcioasis-stg.iam.gserviceaccount.com

      - uses: google-github-actions/setup-gcloud@v2

      - name: Configure Docker for Artifact Registry
        run: gcloud auth configure-docker ${{ env.REGION }}-docker.pkg.dev --quiet

      - name: Read env secret
        run: |
          gcloud secrets versions access latest \
            --secret=ENV \
            --project=${{ env.PROJECT_ID }} > .env

      - name: Build image
        run: |
          docker build \
            -t ${{ env.AR_IMAGE }}:${{ github.sha }} \
            -t ${{ env.AR_IMAGE }}:latest \
            .

      - name: Push image
        run: |
          docker push ${{ env.AR_IMAGE }}:${{ github.sha }}
          docker push ${{ env.AR_IMAGE }}:latest

      - name: Deploy to Cloud Run
        run: |
          gcloud run deploy ${{ env.SERVICE }} \
            --image ${{ env.AR_IMAGE }}:${{ github.sha }} \
            --platform managed \
            --region ${{ env.REGION }} \
            --service-account ${{ env.RUNTIME_SA }} \
            --set-env-vars ENVIRONMENT=stg \
            --allow-unauthenticated \
            --project ${{ env.PROJECT_ID }} \
            --quiet

      - name: Show service URL
        run: |
          gcloud run services describe ${{ env.SERVICE }} \
            --region ${{ env.REGION }} \
            --project ${{ env.PROJECT_ID }} \
            --format "value(status.url)"
```

Le workflow de production (`deploy-prd.yml`) est identique, à ces exceptions près :
- Déclencheur : `push` sur `main` uniquement, sans déclencheur `pull_request`
- `environment: prd` : cet environnement est configuré dans GitHub pour exiger une approbation manuelle avant l'exécution du job
- Nom du secret : `ENV_PRD`
- Tous les noms de ressources utilisent `payments-pcioasis-prd`

**Principales décisions dans la conception du workflow :**

`id-token: write` dans les permissions du job est non négociable : GitHub n'émettra pas de jeton OIDC pour un job qui ne le déclare pas.

`cancel-in-progress: false` dans la configuration de concurrence signifie qu'un déploiement en cours va toujours jusqu'au bout. Nous ne voulons pas qu'un push plus récent annule un déploiement en train de pousser une image vers Artifact Registry ou en plein `gcloud run deploy`.

L'étape de déploiement utilise `${{ github.sha }}` comme tag d'image, et non `latest`. Le service en cours d'exécution est ainsi lié à un commit précis et auditable. `latest` est poussé comme tag de commodité, mais n'est jamais utilisé dans la commande de déploiement elle-même.

---

## Difficultés rencontrées

### Difficulté 1 : l'ordre de provisionnement

Le script de mise en place de l'infrastructure (`03-setup-cloudrun-infra.sh`) accorde au compte de service de déploiement le rôle `iam.serviceAccountUser` sur le compte de service d'exécution. Cela échoue si le compte de service de déploiement n'existe pas au moment de l'exécution du script. L'erreur renvoyée par `gcloud` ne permet pas d'en identifier immédiatement la cause : elle signale un échec de mise à jour de la politique IAM plutôt qu'un « compte de service introuvable ».

La solution réside dans la conception des scripts : les étapes A et B sont appelées successivement dans `01-setup-env.sh`, l'étape A se terminant systématiquement avant le début de l'étape B. Si vous exécutez l'étape B isolément sur un projet nouvellement créé (sans compte de service de déploiement), elle échouera. La convention de numérotation des scripts rend l'ordre explicite.

### Difficulté 2 : le moment du changement de compte de service d'exécution

Nous avons provisionné le compte de service d'exécution dans le cadre de l'étape B, mais ne l'avons pas immédiatement associé au service en production. Le service Cloud Run en cours d'exécution utilisait toujours l'identité du compte de service Cloud Build.

Le script `05-switch-runtime-sa.sh` existe précisément pour effectuer cette transition au bon moment. Les commentaires du script sont explicites sur le risque : faire passer le service sur le nouveau compte de service d'exécution avant que le workflow GHA n'ait réussi un déploiement complet crée une période pendant laquelle le service fonctionne sous une nouvelle identité sans chemin éprouvé pour le redéployer si une modification s'avérait nécessaire. Nous avons d'abord validé le workflow de bout en bout en préproduction, confirmé un déploiement réussi, et seulement ensuite exécuté `05-switch-runtime-sa.sh --env stg`. Même séquence pour la production.

### Difficulté 3 : `WIF_PROVIDER` est identique pour les deux environnements

Comme le pool réside dans `wif-pcioasis-global` et non dans le projet de l'un des environnements, le nom de ressource complet du fournisseur est identique pour la préproduction et la production :

```
projects/915700598355/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc
```

C'est voulu (le pool est partagé), mais légèrement contre-intuitif. L'isolation de sécurité entre stg et prd ne réside pas dans la valeur du fournisseur. Elle réside dans la condition de l'association WIF de chaque compte de service (limitée à `environment:stg` ou `environment:prd`) et dans la déclaration `environment:` du job GHA. Définir `WIF_PROVIDER` une seule fois au niveau du dépôt plutôt que par environnement renforce ce point : le fournisseur est une infrastructure partagée, et la limitation par environnement est appliquée côté GCP.

---

## La situation actuelle

L'état complet après la migration :

| | Avant (Cloud Build) | Après (GHA + WIF) |
|---|---|---|
| Identifiants stockés dans GitHub | Aucun (Cloud Build était natif GCP) | Aucun |
| Emplacement de la définition du pipeline | `cloudbuild.yaml` + déclencheur dans la console GCP | `.github/workflows/` uniquement |
| Étape d'approbation pour la production | Non | Oui (environnement GitHub) |
| Contrôle de la concurrence | Non | Oui (`cancel-in-progress: false`) |
| Isolation du compte de service de déploiement | Compte de service Cloud Build (partagé) | Par environnement, par dépôt |
| Compte de service d'exécution | Compte de service Cloud Build (le même que pour le déploiement) | Distinct, moindre privilège |
| Durée de vie des identifiants | Sans objet (identité native) | 1 heure par exécution de workflow |

Aucune clé de compte de service n'existe dans les secrets GitHub. Aucun identifiant à longue durée de vie, de quelque nature que ce soit. La variable `WIF_PROVIDER` n'est pas sensible. Chaque déploiement s'authentifie en prouvant ce qu'il est (un job de workflow dans un dépôt précis, exécuté dans un environnement GitHub précis) et reçoit des identifiants qui expirent à la fin du job.

Le compte de service de déploiement et le compte de service d'exécution sont des identités distinctes. Une compromission de la chaîne de déploiement ne peut pas servir à élever les permissions à l'exécution, et une compromission de l'identité d'exécution ne peut pas servir à pousser de nouvelles images ni à déclencher des déploiements.

Chaque déploiement en production exige une approbation humaine enregistrée dans le journal d'audit de l'environnement GitHub : horodatage, SHA du commit et identité de l'approbateur. Cet enregistrement est accessible aux auditeurs sans aucune instrumentation supplémentaire.

---

## Enseignements

Cette migration a pris plus de temps que je ne l'avais prévu en la découvrant. WIF, comptes de service, associations IAM, environnements GitHub : rien de tout cela ne m'était familier au départ. J'ai dû relire plusieurs fois les mêmes pages de documentation GCP avant que les éléments ne s'assemblent.

Voici quelques conseils que je me donnerais au départ :

**L'ordre compte davantage que les commandes.** Le plus difficile n'a pas été d'écrire les scripts, mais de comprendre pourquoi l'étape A devait précéder l'étape B, et pourquoi le changement de compte de service d'exécution devait intervenir après un déploiement validé. Une fois la chaîne de dépendances comprise, les scripts devenaient logiques. Avant cela, ce n'étaient que des commandes que j'exécutais en espérant qu'elles fonctionnent.

**Les erreurs sont des informations.** Lorsque le script d'infrastructure a échoué parce que le compte de service de déploiement n'existait pas encore, le message d'erreur n'en indiquait pas clairement la cause. Apprendre à lire les erreurs IAM, et à remonter jusqu'à une ressource manquante ou à un mauvais ordonnancement, est une compétence en soi. Chaque échec m'a appris quelque chose sur le fonctionnement réel de GCP.

**L'infrastructure n'est que du code, avec des conséquences.** Je venais du développement front-end et applicatif. L'infrastructure me semblait différente : plus permanente, plus difficile à annuler. Mais la même discipline s'applique : comprendre ce que fait chaque ligne avant de l'exécuter, relire les modifications avant leur mise en production et tester d'abord en préproduction. Les outils sont différents ; la réflexion est la même.

**Tout s'éclaircit en avançant.** La première fois que j'ai lu sur WIF, je ne comprenais pas pourquoi c'était mieux qu'une clé de compte de service. À la fin de cette migration, je pouvais expliquer le modèle de menace à quelqu'un d'autre. Ce passage de « exécuter des commandes » à « comprendre pourquoi » est ce qui a justifié le temps investi.

La tâche était plus difficile au départ qu'elle n'en avait l'air. C'est toujours le cas. Mais chaque élément d'infrastructure que je ne comprenais pas au début, je le comprends maintenant. C'est un bon échange.

---

*PCI Oasis publie des contenus d'ingénierie destinés aux équipes qui conçoivent et exploitent des systèmes conformes à PCI. Les articles reflètent de véritables décisions de mise en œuvre, et non des cadres de conformité théoriques.*
