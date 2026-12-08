---
title: "Remplacer les identifiants GCP statiques de la CI/CD par la fédération d'identité de charge de travail"
slug: replacing-gcp-credentials-cicd-workload-identity
date: 2026-04-15
category: secure-devops
series: wif-gcp-cicd
series_part: 1
tags: [gcp, workload-identity-federation, github-actions, ci-cd, iam, service-accounts, pci-dss]
author: Kesten Broughton
---

# Remplacer les identifiants GCP statiques de la CI/CD par la fédération d'identité de charge de travail

*Partie 1 sur 2 : concepts et architecture*

Si vos workflows GitHub Actions s'authentifient auprès de GCP à l'aide d'un secret stocké (un fichier JSON de clé de compte de service, un `FIREBASE_TOKEN` ou tout autre identifiant à longue durée de vie), vous avez un problème d'identifiants statiques. Le format de l'identifiant importe peu. Le problème, c'est qu'il existe au repos, dans GitHub, et qu'il a été généré par une personne qui ne travaille peut-être plus chez vous.

Cet article explique comment remplacer chaque identifiant GCP statique de vos pipelines CI/CD par la **fédération d'identité de charge de travail** (Workload Identity Federation, WIF) : une approche dans laquelle aucun identifiant n'est stocké nulle part, et où chaque exécution de workflow s'authentifie avec un jeton de courte durée qui expire automatiquement. La partie 1 couvre les concepts et les trois décisions d'architecture à prendre avant de toucher à la moindre CLI. La partie 2 détaille la mise en place proprement dite, à l'aide d'un déploiement assisté par un agent.

---

## Principes directeurs

Avant d'entrer dans le fonctionnement, il est utile d'énoncer les principes que la conception doit faire respecter. Chaque décision d'architecture de cet article découle de l'un d'eux.

**1. Séparation stricte entre stg et prd.**
Stg et prd sont des domaines de sécurité différents. Un identifiant qui fonctionne en stg ne doit pas fonctionner en prd, et inversement. Cette règle est appliquée techniquement (projets GCP distincts, comptes de service distincts, GitHub Environments distincts), et pas seulement par convention ou par processus.

**2. Les développeurs disposent d'un accès étendu à stg.**
Les développeurs peuvent pousser vers stg, déclencher les workflows stg et itérer librement. L'environnement stg sert à détecter les problèmes tôt. Ajouter de la friction en stg ralentit le développement sans améliorer la sécurité.

**3. Seule la CI/CD accède régulièrement à prd.**
La production est modifiée via le pipeline automatisé. Les développeurs conservent la *possibilité* d'accéder à prd pour la réponse aux incidents et les tâches d'administration, mais le chemin normal passe par la CI/CD avec une étape d'approbation. L'approbation relève de l'équipe CODEOWNERS (`frontend-eng`) : au moins un membre qui n'est pas l'auteur doit valider avant qu'un déploiement en prd ne se poursuive.

**4. Les secrets suivent l'environnement auquel ils appartiennent.**
Un secret nécessaire uniquement en stg réside dans le périmètre de l'environnement `stg`. Un secret nécessaire uniquement en prd réside dans `prd`. Les secrets au niveau du dépôt sont réservés aux valeurs réellement identiques dans tous les environnements. Un secret prd est physiquement inaccessible à un workflow exécuté dans l'environnement stg, non par convention, mais parce que GitHub ne l'injectera pas.

**5. L'identifiant est la dernière ligne de défense, pas la première.**
Les protections de branche, les étapes d'approbation des environnements et les conditions d'attributs WIF sont toutes appliquées avant qu'un identifiant ne soit émis. Au moment où une identité CI/CD s'authentifie auprès de GCP, plusieurs contrôles indépendants ont déjà vérifié qu'elle doit s'exécuter.

---

## Le schéma courant et pourquoi il échoue

Les workflows GitHub Actions qui interagissent avec GCP font généralement deux choses : lire des secrets dans Secret Manager et déployer quelque chose (Cloud Run, Firebase Functions, images Artifact Registry, etc.). Ces deux opérations nécessitent une identité GCP.

La manière dont les équipes procèdent habituellement :

1. Créer un compte de service GCP doté des permissions nécessaires
2. Générer une clé JSON pour ce compte de service
3. L'encoder en Base64 et la stocker comme secret GitHub (`GCP_SA_KEY`, `GOOGLE_CREDENTIALS` ou similaire)
4. Dans le workflow, la décoder et l'activer : `gcloud auth activate-service-account --key-file`

Certaines équipes utilisent `FIREBASE_TOKEN` (un jeton d'actualisation OAuth2 personnel) spécifiquement pour les déploiements Firebase. Format différent, même problème.

**Ce que ces identifiants ont en commun :**

- **Longue durée de vie** : les clés de compte de service n'expirent pas sauf rotation explicite. Les jetons Firebase restent valides jusqu'à leur révocation.
- **Liés à une personne ou à un processus manuel** : quelqu'un a généré la clé, quelqu'un l'a stockée, quelqu'un doit penser à la renouveler.
- **Statiques** : stockés au repos dans les secrets GitHub, accessibles à toute personne disposant d'un accès administrateur au dépôt ou à tout workflow capable de lire des secrets.
- **Étendus** : les clés de compte de service sont souvent surdimensionnées (« donnons-lui simplement Editor, on restreindra plus tard »).

Pour la conformité PCI DSS, cela crée des lacunes précises au regard de trois exigences :

- **Exigence 7** (restreindre l'accès) : une clé de compte de service stockée accorde un accès persistant aux ressources GCP, et non un accès limité à une exécution de workflow donnée
- **Exigence 8** (identifier et authentifier) : les systèmes automatisés devraient utiliser des identités machine au cycle de vie défini, et non des clés liées à des individus ou générées au cas par cas
- **Exigence 10** (journaliser et surveiller) : lorsque plusieurs workflows partagent un identifiant ou utilisent un jeton personnel, les journaux d'audit perdent l'attribution ; vous voyez l'adresse e-mail du compte de service, pas ce qui a déclenché l'action

---

## Ce que la fédération d'identité de charge de travail fait différemment

Au lieu de stocker un identifiant, WIF permet à un exécuteur GitHub Actions de *prouver ce qu'il est* à GCP en temps réel, à l'aide d'un jeton signé que GitHub émet pour chaque exécution de workflow.

Voici le flux complet :

**1. Le workflow démarre un job.**

GitHub génère un jeton web JSON (JWT) OIDC de courte durée pour cette exécution précise. Le jeton est signé avec la clé privée de GitHub et contient des revendications (claims) sur l'exécution :

```json
{
  "sub": "repo:your-org/your-repo:environment:prd",
  "repository": "your-org/your-repo",
  "ref": "refs/heads/main",
  "environment": "prd",
  "iss": "https://token.actions.githubusercontent.com",
  "exp": 1713200000
}
```

Ce jeton ne peut pas être falsifié : GCP peut le vérifier à l'aide des clés publiques de GitHub publiées à une URL connue.

**2. L'étape `google-github-actions/auth` présente ce JWT à GCP.**

Elle appelle le Security Token Service (STS) de GCP : « J'ai ce JWT de GitHub. Je veux des identifiants pour le compte de service associé à mon identité. »

**3. GCP valide le JWT et vérifie la condition d'attribut.**

Le pool d'identités de charge de travail fait confiance aux jetons émis par `token.actions.githubusercontent.com`. GCP vérifie la signature et l'expiration, puis évalue la condition définie sur l'association IAM du compte de service. Par exemple :

```
google.subject == "repo:your-org/your-repo:environment:prd"
```

Si la condition est remplie, GCP émet des identifiants de courte durée (valides 1 heure) pour ce compte de service.

**4. Le workflow s'exécute avec les identifiants par défaut de l'application (ADC).**

`google-github-actions/auth` écrit les identifiants de courte durée dans l'environnement. Chaque outil GCP (`gcloud`, Firebase CLI, déploiement Cloud Run, SDK Secret Manager) les récupère automatiquement. Pas de fichier de clé. Pas de `FIREBASE_TOKEN`. Pas d'option `--key-file`.

**Résultat :** des identifiants qui existent pendant une heure, pour une exécution de workflow, pour un dépôt et un environnement précis. Rien à stocker. Rien à renouveler. Rien à exfiltrer.

---

## Une identité par pipeline CI/CD et par environnement

L'unité naturelle de la configuration WIF est : un compte de service par couple (projet GCP, environnement). Le pipeline CI/CD de chaque dépôt reçoit deux identités, une pour la préproduction et une pour la production, chacune dotée des permissions minimales dont ce pipeline a réellement besoin.

```
ops-pcioasis-global
└── WIF Pool: "github-actions-pool"      ← one pool, shared by all repos
    └── Provider: "github-oidc"

project-foo-stg
└── SA: github-cicd@project-foo-stg      ← reads secrets, deploys to stg
    └── IAM binding: environment == "stg" in repo "org/project-foo"

project-foo-prd
└── SA: github-cicd@project-foo-prd      ← reads secrets, deploys to prd
    └── IAM binding: environment == "prd" in repo "org/project-foo"
```

Les permissions de chaque compte de service dépendent de ce que fait le pipeline. Un dépôt qui déploie des Firebase Functions a besoin de rôles différents de ceux d'un dépôt qui pousse des images Docker vers Artifact Registry et déploie sur Cloud Run. La phase d'examen (partie 2) recense ce que fait réellement chaque workflow avant l'attribution des rôles.

---

## Les trois décisions à prendre

### Décision 1 : où placer le pool WIF ?

Le seul rôle du pool est d'établir la confiance envers l'émetteur OIDC de GitHub. Vous le créez une seule fois, dans un seul projet, et chaque compte de service de tous vos projets peut y faire référence.

**Créez un seul pool dans votre projet d'exploitation partagé.** Pour une organisation comptant 20 dépôts et 40 projets GCP, une approche avec un pool par projet implique 40 configurations identiques à maintenir. Un pool unique n'en implique qu'une.

### Décision 2 : conditions de branche ou GitHub Environments ?

La condition de l'association IAM de chaque compte de service détermine quelle identité GitHub peut l'utiliser. Deux options :

**Fondée sur la branche :** `attribute.ref == "refs/heads/main"` : seuls les workflows déclenchés sur `main` peuvent utiliser le compte de service prd. Simple, sans configuration GitHub supplémentaire.

**GitHub Environments :** `google.subject == "repo:org/repo:environment:prd"` : seul un job de workflow qui déclare `environment: prd` peut utiliser le compte de service prd. Nécessite de configurer des GitHub Environments dans chaque dépôt, mais ajoute des étapes d'approbation.

**Pour les systèmes PCI, utilisez les GitHub Environments.** Les étapes d'approbation créent un point de contrôle humain documenté avant chaque modification de la production. Le journal d'audit des environnements GitHub enregistre qui a approuvé chaque déploiement : c'est une preuve visible par l'auditeur.

### Décision 3 : de quelles permissions chaque compte de service a-t-il besoin ?

Cela dépend de ce que fait réellement le workflow. Schémas courants :

| Type de workflow | Rôles minimaux |
|---|---|
| Lire des secrets dans Secret Manager | `roles/secretmanager.secretAccessor` |
| Déployer des Firebase Functions | `roles/firebase.admin`, `roles/cloudfunctions.developer`, `roles/iam.serviceAccountUser` |
| Pousser vers Artifact Registry + déployer sur Cloud Run | `roles/artifactregistry.writer`, `roles/run.developer`, `roles/iam.serviceAccountUser` |
| Tout ce qui précède | Combiner les rôles ci-dessus, toujours sans `roles/editor` |

La phase d'examen recense ce que fait chaque workflow avant l'attribution des rôles. N'attribuez pas `roles/editor` par facilité : ce rôle accorde un accès en écriture à presque tous les services GCP et échouera lors d'une revue PCI.

---

## Comment l'isolation est appliquée

L'association IAM de chaque compte de service comporte une condition d'attribut :

```
google.subject == "repo:pci-tamper-protect/project-foo:environment:prd"
```

Lorsqu'un job de workflow demande des identifiants, GCP vérifie cette condition par rapport aux revendications du jeton OIDC. Si le job s'exécute dans l'environnement `stg` (ou dans tout autre environnement, ou sans environnement), la condition ne correspond pas et les identifiants sont refusés. Il est impossible de contourner cela depuis un workflow : modifier les associations IAM requiert des permissions IAM GCP dont le workflow ne dispose pas.

Le compte de service stg d'un dépôt ne peut pas être utilisé par un autre dépôt. Le compte de service prd d'un dépôt ne peut pas être utilisé par un workflow stg du même dépôt. Chaque identité a un périmètre précis.

---

## Ce que voit un auditeur PCI

Avec le schéma des identifiants statiques, l'auditeur demande comment vous garantissez que seul le personnel autorisé déploie en production. La réponse décrit un processus humain : quelqu'un a généré une clé, quelqu'un l'a stockée, quelqu'un doit penser à la renouveler.

Avec WIF et les GitHub Environments :

- **Exigence 7** : chaque compte de service dispose des permissions minimales pour son workflow précis, et non d'un accès étendu au niveau du projet
- **Exigence 8** : des identités machine au périmètre défini et sans aucun identifiant stocké remplacent les jetons personnels ad hoc et les clés de compte de service partagées
- **Exigence 10** : chaque déploiement en production est journalisé dans l'audit des environnements GitHub, avec l'horodatage, le commit et l'approbateur

Le contrôle est technique et démontrable, pas procédural.

---

## Partie 2

La [partie 2 →]({{< relref "2026-04-15-credential-free-firebase-deployments-setup.md" >}}) couvre le déploiement assisté par un agent : l'inventaire des identifiants GCP présents dans vos dépôts, la correspondance entre chaque workflow et les permissions dont il a besoin, et la mise en place dépôt par dépôt avec une revue humaine à chaque association IAM.

---

*PCI Oasis publie des contenus d'ingénierie destinés aux équipes qui conçoivent et exploitent des systèmes conformes à PCI.*
