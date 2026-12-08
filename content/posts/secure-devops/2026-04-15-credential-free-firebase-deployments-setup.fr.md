---
title: "Mettre en place la fédération d'identité de charge de travail : un déploiement assisté par un agent"
slug: replacing-gcp-credentials-cicd-wif-setup
date: 2026-04-15
category: secure-devops
series: wif-gcp-cicd
series_part: 2
tags: [gcp, workload-identity-federation, github-actions, iam, service-accounts, claude-code, ai-agents, pci-dss]
author: Kesten Broughton
---

# Mettre en place la fédération d'identité de charge de travail : un déploiement assisté par un agent

*Partie 2 sur 2 : mise en œuvre*

La [partie 1](./2026-04-15-replacing-gcp-credentials-in-cicd-with-wif.md) a présenté les concepts et les trois décisions à prendre : où placer le pool WIF, s'il faut utiliser des conditions de branche ou d'environnement, et qui approuve les déploiements en production.

Cet article détaille le déploiement proprement dit à l'aide d'un agent de codage IA (Claude Code), chargé d'examiner votre infrastructure existante, de proposer un plan et de l'exécuter étape par étape, pendant que vous examinez et approuvez chaque point de décision. L'agent se charge du travail mécanique. Vous prenez les décisions de sécurité.

---

## Pourquoi utiliser un agent plutôt que d'exécuter directement des scripts ?

Un script encode une procédure figée. Un agent peut examiner ce qui existe réellement avant de proposer quoi faire.

Pour un déploiement WIF, la structure existante de votre organisation GCP détermine presque tout : où placer le pool, quels projets ont besoin de comptes de service, à quoi ressemblent les politiques IAM actuelles et ce qui risque de casser si vous les modifiez. Exécuter un script sans comprendre votre état actuel, c'est ainsi que l'on crée une dérive IAM.

La démarche proposée ici :
1. **Examiner** : l'agent lit votre organisation GCP, vos projets et votre IAM existants
2. **Planifier** : l'agent propose une configuration WIF fondée sur ce qu'il a trouvé
3. **Relire** : vous lisez le plan et corrigez les hypothèses erronées
4. **Exécuter** : l'agent exécute les commandes étape par étape, en marquant une pause aux étapes critiques

Les étapes critiques (associations IAM et configuration des GitHub Environments) sont celles pour lesquelles vous devez lire exactement ce qui va être défini avant que cela ne se produise.

---

## Prérequis

Avant de commencer, vérifiez que vous disposez :

- de la CLI `gcloud` authentifiée : `gcloud auth list`
- de la CLI `gh` authentifiée : `gh auth status`
- de permissions IAM GCP au niveau de l'organisation ou du dossier (pour créer le pool WIF)
- d'un accès administrateur GitHub aux dépôts que vous migrez

Si `gcloud auth list` n'affiche aucun compte, exécutez :
```
gcloud auth login
gcloud auth application-default login
```

---

## Phase 1 : examiner votre infrastructure existante

Donnez ce prompt à l'agent pour qu'il recense l'existant avant de proposer la moindre modification.

> **Prompt pour l'agent : phase 1, examen**
>
> Je souhaite mettre en place la fédération d'identité de charge de travail (WIF) pour GitHub Actions dans notre organisation GCP, en remplacement des déploiements Firebase fondés sur FIREBASE_TOKEN.
>
> Avant de proposer quoi que ce soit, examine notre infrastructure existante :
>
> 1. Exécute `gcloud organizations list` et `gcloud resource-manager folders list --organization=ORG_ID` pour cartographier la hiérarchie des dossiers
> 2. Exécute `gcloud projects list --format="table(projectId,parent.id,parent.type)"` pour voir tous les projets et le dossier auquel chacun appartient
> 3. Pour le projet d'exploitation partagé (cherche un projet nommé par exemple `ops-*` ou `*-global`), vérifie si un pool WIF existe déjà : `gcloud iam workload-identity-pools list --location=global --project=OPS_PROJECT`
> 4. Pour chaque projet contenant des ressources Firebase (cherche `ui-firebase-*` ou similaire), vérifie les comptes de service existants : `gcloud iam service-accounts list --project=PROJECT_ID`
> 5. Vérifie nos workflows GitHub Actions : lis tous les fichiers `.github/workflows/*.yml` du dépôt courant et identifie ceux qui utilisent `FIREBASE_TOKEN` ou `GCP_SA_KEY`
>
> Rends compte avec :
> - La hiérarchie des dossiers sous forme d'arborescence
> - Les projets existants et leur rôle (déduit de leur nom)
> - L'existence éventuelle d'un pool WIF quelque part
> - Les workflows à migrer et les projets GCP vers lesquels ils déploient
> - Les comptes de service existants éventuellement réutilisables
>
> N'effectue encore aucune modification. Il s'agit d'un inventaire en lecture seule.

**Ce qu'il faut examiner dans le rapport de l'agent :**

Lisez attentivement l'arborescence des dossiers. Le pool WIF doit résider dans le projet qui sert déjà de pivot à votre infrastructure partagée. Si l'agent identifie un projet nommé par exemple `ops-*-global`, c'est presque certainement le bon emplacement. Si plusieurs projets peuvent héberger le pool, demandez à l'agent d'expliquer les compromis avant de décider.

---

## Phase 2 : proposer un plan

Une fois l'inventaire obtenu, donnez ce prompt à l'agent.

> **Prompt pour l'agent : phase 2, plan**
>
> À partir de l'inventaire de l'infrastructure, propose un plan de mise en place de WIF. Le plan doit :
>
> 1. Identifier le projet GCP qui hébergera le pool WIF unique et partagé, et expliquer pourquoi
> 2. Lister chaque triplet (dépôt GitHub, projet GCP, environnement) nécessitant un compte de service et une association IAM, sous forme de tableau
> 3. Pour chaque association, écrire la condition d'attribut exacte qui sera définie (en utilisant les GitHub Environments et non des conditions de branche : nous voulons des étapes d'approbation sur prd)
> 4. Lister les rôles IAM minimaux nécessaires à chaque compte de service pour le déploiement de Firebase Functions
> 5. Lister les dépôts GitHub dans lesquels les environnements `stg` et `prd` doivent être créés
> 6. Identifier les comptes de service ou associations existants qui entreraient en conflit avec cette configuration ou seraient remplacés par elle
>
> Présente le plan sous forme d'étapes numérotées, avec les commandes `gcloud` et `gh` exactes qui seront exécutées à chaque étape. Pour chaque commande, ajoute une phrase expliquant ce qu'elle fait et pourquoi elle est nécessaire.
>
> N'exécute encore aucune commande.

**Ce qu'il faut relire dans le plan :**

Deux sections exigent une relecture attentive avant de poursuivre :

**Le tableau des associations IAM.** Chaque ligne doit indiquer : l'adresse e-mail du compte de service, la condition d'attribut et la signification de cette condition en langage clair. Par exemple :

```
SA: github-deployer@ui-firebase-pcioasis-prd.iam.gserviceaccount.com
Condition: google.subject == "repo:pci-tamper-protect/e-skimming-app:environment:prd"
Meaning: only a GitHub Actions job that declares 'environment: prd'
         in the pci-tamper-protect/e-skimming-app repo can use this SA
```

Si une condition est plus large que prévu (par exemple s'il manque la portée `repository` et qu'elle pourrait être déclenchée par n'importe quel dépôt de votre organisation), corrigez le plan avant de poursuivre.

**La liste des rôles.** Le déploiement de Firebase Functions requiert un ensemble précis de rôles. Le plan ne doit inclure ni `roles/editor` ni `roles/owner`. Si vous voyez l'un ou l'autre, refusez et demandez les rôles minimaux requis.

---

## Phase 3 : ajuster le plan

C'est ici que vous prenez la main. Ajustements courants :

**Si le projet du pool est incorrect :**
> L'inventaire montre que `ops-pcioasis-global-470710` est le projet d'exploitation partagé. Utilise-le pour le pool WIF, et non `pcioasis-operations`.

**Si les rôles sont trop larges :**
> Supprime `roles/editor`. Le compte de service doit seulement déployer des Firebase Functions. Trouve les rôles minimaux requis pour `firebase deploy --only functions` et utilise-les à la place.

**Si un dépôt déploie vers plusieurs projets :**
> Le dépôt `e-skimming-app` déploie à la fois vers `ui-firebase-pcioasis-stg` et `ui-firebase-pcioasis-prd`. Vérifie que le plan crée des comptes de service distincts dans chaque projet, avec des associations distinctes, et non un seul compte de service ayant accès aux deux.

**Si vous souhaitez ajouter un approbateur pour prd :**
> Ajoute `kesten.broughton@pcioasis.com` comme approbateur obligatoire de l'environnement GitHub prd. Définis `prevent_self_review: true`.

Demandez à l'agent de réviser le plan jusqu'à ce qu'il reflète fidèlement votre intention. Ces allers-retours constituent la partie la plus utile du processus : ils font apparaître les hypothèses avant toute modification.

---

## Phase 4 : exécuter, en gardant la main

Une fois le plan approuvé, exécutez-le par étapes. Ne demandez pas à l'agent de tout exécuter d'un coup.

### Étape A : créer le pool WIF (une seule fois, risque faible)

> **Prompt pour l'agent : étape A**
>
> Exécute l'étape 1 du plan : crée le pool WIF et le fournisseur OIDC GitHub dans `ops-pcioasis-global-470710`.
>
> Avant d'exécuter chaque commande, affiche-la avec son explication. Après l'avoir exécutée, affiche le résultat et confirme ce qui a été créé.
>
> Si une commande échoue, arrête-toi et explique pourquoi avant de tenter quoi que ce soit d'autre.

La création du pool présente un risque faible : il s'agit d'une nouvelle ressource dont rien ne dépend encore. En cas de problème, vous la supprimez et recommencez.

À l'issue de cette étape, l'agent doit afficher le nom complet de la ressource du fournisseur. **Conservez cette chaîne.** Vous en aurez besoin dans chaque fichier de workflow que vous mettrez à jour. Elle ressemble à ceci :

```
projects/123456789/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc
```

### Étape B : créer les comptes de service et les associations IAM (un dépôt à la fois)

> **Prompt pour l'agent : étape B (un dépôt)**
>
> Exécute les étapes de création du compte de service et de l'association IAM pour le dépôt `e-skimming-app` uniquement.
>
> Pour chaque commande d'association IAM, affiche la commande complète et l'expression de condition qui sera définie. Marque une pause et demande-moi confirmation avant de créer l'association : je veux vérifier que la condition est correcte avant qu'elle ne prenne effet.
>
> Une fois l'association créée, exécute `gcloud iam service-accounts get-iam-policy SA_EMAIL` et montre-moi le résultat pour que je vérifie que l'association a été correctement définie.

**Pourquoi marquer une pause avant l'association ?** La condition d'attribut est l'élément critique pour la sécurité. Si elle est mal définie (trop large, mauvais format de sujet, mauvais dépôt), un workflow qui ne devrait pas avoir accès à un compte de service pourrait l'obtenir. Lire la condition exacte avant qu'elle ne soit appliquée vaut bien 30 secondes supplémentaires.

Le résultat attendu après une association prd correcte :

```yaml
bindings:
- condition:
    expression: google.subject == "repo:pci-tamper-protect/e-skimming-app:environment:prd"
    title: github-env-prd
  members:
  - principalSet://iam.googleapis.com/projects/.../workloadIdentityPools/github-actions-pool/attribute.repository/pci-tamper-protect/e-skimming-app
  role: roles/iam.workloadIdentityUser
```

Si l'expression de condition ne correspond pas exactement à ce que vous vouliez, corrigez-la avant de passer au dépôt suivant.

### Étape C : créer les GitHub Environments

> **Prompt pour l'agent : étape C**
>
> Pour le dépôt `pci-tamper-protect/e-skimming-app`, crée les GitHub Environments `stg` et `prd` à l'aide de la CLI `gh`.
>
> - stg : aucune approbation requise, limité à la branche `stg`
> - prd : approbation de kbroughton requise, limité à la branche `main`, interdiction de l'auto-approbation activée
>
> Affiche chaque appel `gh api` avant de l'exécuter. Après la création de chaque environnement, récupère-le avec `gh api repos/pci-tamper-protect/e-skimming-app/environments/ENVIRONMENT_NAME` et montre-moi sa configuration pour que je vérifie qu'elle correspond à l'intention.

À l'issue de cette étape, vérifiez dans l'interface GitHub : `https://github.com/pci-tamper-protect/e-skimming-app/settings/environments`. L'environnement prd doit afficher l'approbateur obligatoire et la restriction à la branche `main`. Le voir dans l'interface vaut confirmation.

### Étape D : mettre à jour le fichier de workflow

> **Prompt pour l'agent : étape D**
>
> Mets à jour `.github/workflows/deploy-functions-stg.yml` pour utiliser WIF au lieu de `FIREBASE_TOKEN`.
>
> Modifications nécessaires :
> - Ajouter `id-token: write` au bloc `permissions` du job (requis pour WIF)
> - Ajouter `environment: stg` au job
> - Remplacer l'étape de déploiement par deux étapes : une étape `google-github-actions/auth@v2` utilisant le fournisseur WIF et le compte de service stg, puis l'étape firebase deploy (sans `FIREBASE_TOKEN` dans env)
>
> Montre-moi le diff avant d'écrire le fichier. Utilise ces valeurs :
> - Fournisseur WIF : [collez le nom de ressource du fournisseur obtenu à l'étape A]
> - Compte de service : github-deployer@ui-firebase-pcioasis-stg.iam.gserviceaccount.com

Relisez le diff. Points essentiels à confirmer :
- `id-token: write` figure dans `permissions` : sans cela, GitHub n'émettra pas de jeton OIDC pour le job
- `environment: stg` est défini sur le job, et non sur l'étape : c'est ce qui conditionne le sujet OIDC
- Le workflow mis à jour ne contient plus `FIREBASE_TOKEN`
- L'étape `google-github-actions/auth@v2` utilise `v2`, et non une version plus ancienne

Une fois le diff relu, demandez à l'agent de l'appliquer. Poussez ensuite la branche et suivez l'exécution du workflow dans GitHub Actions. L'étape d'authentification doit réussir sans aucun secret stocké.

---

## Phase 5 : valider avant de supprimer l'ancien identifiant

Ne supprimez pas `FIREBASE_TOKEN` de vos secrets GitHub tant que vous n'avez pas confirmé que le workflow fondé sur WIF réussit de bout en bout.

Exécutez le workflow mis à jour sur `stg` et vérifiez :

1. Que l'étape « Authenticate to GCP (WIF) » réussit
2. Que l'étape `firebase deploy` réussit
3. Que le déploiement apparaît dans la console Firebase
4. Qu'aucune erreur liée à `FIREBASE_TOKEN` ou à l'authentification n'apparaît dans les journaux du workflow

Ce n'est qu'après une exécution réussie de bout en bout que vous devez supprimer `FIREBASE_TOKEN` dans `Settings → Secrets and variables → Actions`.

---

## Déployer sur plusieurs dépôts

Une fois un premier dépôt opérationnel, le schéma se répète. Pour chaque dépôt supplémentaire, vous exécutez les étapes B, C et D ; l'étape A (le pool) est déjà faite.

> **Prompt pour l'agent : déploiement par lots**
>
> WIF est en place pour `e-skimming-app`. Déploie-le maintenant sur ces dépôts supplémentaires :
> [liste des dépôts]
>
> Pour chaque dépôt, suis le même processus : crée les comptes de service, définis les associations IAM (en marquant une pause pour ma confirmation sur chacune), crée les GitHub Environments et montre-moi le diff du workflow avant de l'écrire.
>
> Traite un dépôt à la fois. Ne passe pas au dépôt suivant tant que je n'ai pas confirmé que le dépôt en cours fonctionne.

La discipline « un dépôt à la fois, confirmation avant le suivant » compte lorsque l'on déploie sur 20 dépôts. Une erreur d'association IAM repérée sur le dépôt 2 est bien plus facile à corriger qu'une erreur que vous ne remarquez qu'au dépôt 15.

---

## Ce dont vous disposez désormais

Une fois le déploiement terminé :

- **Aucun identifiant stocké** pour les déploiements Firebase : ni `FIREBASE_TOKEN`, ni clé de compte de service dans les secrets GitHub
- **Une isolation cryptographique** entre stg et prd, appliquée par le plan de contrôle de GCP et non par du code de workflow que n'importe qui peut modifier
- **Des étapes d'approbation humaine** pour chaque déploiement en production, avec un journal d'audit horodaté
- **Un seul pool à maintenir**, quel que soit le nombre de dépôts et de projets ajoutés

L'agent a fait le travail mécanique. Vous avez pris les décisions de sécurité. C'est la bonne répartition des rôles.

---

*PCI Oasis publie des contenus d'ingénierie destinés aux équipes qui conçoivent et exploitent des systèmes conformes à PCI. Les articles reflètent de véritables décisions de mise en œuvre, et non des cadres de conformité théoriques.*
