---
title: "zkTLS : la preuve cryptographique que des données web sont authentiques"
slug: zktls-proof-of-provenance
date: 2026-05-09
category: cryptography
tags: [zktls, tls, zero-knowledge-proofs, mpc, reclaim-protocol, tlsnotary, compliance, identity, web3]
author: Kesten Broughton
---

# zkTLS : la preuve cryptographique que des données web sont authentiques

Vous pouvez faire une capture d'écran d'un relevé bancaire. Vous pouvez exporter un CSV depuis votre prestataire de paie. Vous pouvez copier le texte de n'importe quelle page HTTPS à laquelle vous avez accès. Ce que vous ne pouviez pas faire jusqu'à récemment, c'est prouver à un tiers que ces données proviennent bien de la source que vous indiquez, sans lui remettre vos identifiants, sans passer par une passerelle KYC centralisée et sans demander la coopération du serveur d'origine.

zkTLS change la donne. Cette technique permet à un utilisateur de prouver, avec une solidité cryptographique, qu'une donnée précise figurait dans une réponse HTTPS précise, sans rien révéler d'autre : ni la clé de session, ni la réponse complète, ni les identifiants de connexion de l'utilisateur.

Cet article présente ce qu'est zkTLS, le fonctionnement des trois grandes familles de protocoles, les acteurs du domaine et les raisons pour lesquelles cette approche compte pour les cas d'usage liés à la conformité et à l'identité.

{{< figure src="zktls-flow-animation.gif" caption="Vérification des revenus de bout en bout avec zkTLS et le Reclaim Protocol. Phase 1 : le navigateur récupère la page de demande de location. Phase 2 : la session TLS passe par l'attestateur Reclaim jusqu'au serveur de paie d'ADP. Phase 3 : la preuve ZK est soumise directement à apartments.com ; le salaire ne quitte jamais le navigateur." >}}

---

## Le problème de la provenance TLS

HTTPS assure la confidentialité et l'intégrité entre un client et un serveur. Il ne fournit pas de *preuve exportable* de ce que le serveur a répondu.

Lorsque vous consultez le solde de votre compte sur `https://bank.com/account`, TLS garantit que personne n'a altéré la réponse en chemin. Mais une fois cette réponse arrivée dans votre navigateur, la preuve s'évapore. Le MAC qui authentifiait chaque enregistrement a été calculé avec votre clé de session, un secret que vous partagez avec la banque et avec personne d'autre. Vous pouvez transmettre les octets à un tiers, mais celui-ci n'a aucun moyen de savoir que vous ne les avez pas fabriqués. La banque pourrait confirmer les données de son côté, mais cela l'obligerait à créer et à maintenir une API dédiée à cet usage, ce que la plupart des établissements ne feront pas.

Cette lacune pèse dans un nombre surprenant de contextes :

- **Souscription financière** : prouver ses revenus ou son historique de dépôts à un prêteur sans recourir au screen scraping (qui exige de remettre ses identifiants de connexion)
- **Preuves de conformité** : démontrer que le portail de configuration d'un fournisseur affichait un état de contrôle précis au moment de l'audit
- **Identité multiplateforme** : prouver que vous détenez un compte sur la plateforme A lors de votre inscription sur la plateforme B, sans coopération OAuth de la plateforme A
- **Vérification de justificatifs** : présenter un statut KYC, une licence professionnelle ou une certification issus d'une source faisant autorité, sans que cette source ait à créer un point de terminaison de preuve dédié

Le problème de fond est que TLS a été conçu pour la sécurité du transport, et non pour l'attestation. zkTLS ajoute l'attestation à l'infrastructure TLS existante sans nécessiter de modification côté serveur.

---

## Trois familles de protocoles

Le domaine s'est structuré autour de trois approches distinctes, chacune avec ses propres compromis en matière de confiance, de performances et de déploiement.

### Approche par proxy (Reclaim Protocol)

C'est l'architecture la plus simple. L'utilisateur fait passer sa requête HTTPS par un attestateur, un tiers semi-fiable qui agit comme un proxy transparent. L'attestateur voit le trafic TLS chiffré et cosigne un engagement (commitment) sur la réponse ; l'utilisateur génère ensuite une preuve à divulgation nulle de connaissance attestant qu'une sous-chaîne précise de la réponse satisfait un prédicat donné (par ex. « solde ≥ 10 000 $ »), sans révéler la réponse complète ni la clé de session.

Le Reclaim Protocol met en œuvre cette approche. La sécurité économique repose sur une place de marché décentralisée d'attestateurs : les attestateurs mettent en jeu une garantie (stake), et un mécanisme de pot de miel (honeypot) crée des incitations adverses pour détecter les fausses attestations. L'utilisateur choisit un attestateur dans ce groupe par le biais d'une enchère. Un attestateur et un utilisateur de connivence peuvent fabriquer une preuve, mais le pot de miel les piège s'ils essaient.

**Compromis** : plus simple et plus rapide que les approches fondées sur le MPC. Exige de faire confiance à l'attestateur pour qu'il ne s'entende pas avec l'utilisateur. Adapté aux cas d'usage où une collusion de l'attestateur serait économiquement irrationnelle compte tenu de la garantie en jeu.

{{< figure src="diagram-page1.png" caption="Vue d'ensemble : le navigateur du locataire récupère la demande de location (①②), fait passer une session TLS par l'attestateur Reclaim jusqu'au serveur de paie d'ADP (③–⑥) et soumet une preuve ZK de revenus directement à apartments.com (⑧⑨) ; le montant du salaire ne quitte jamais le navigateur." >}}

{{< figure src="diagram-page2.png" caption="Détail 2 : ce que voit le locataire dans la fenêtre ADP. Ces données en clair sont visibles localement dans le navigateur, mais elles sont chiffrées en transit et ne sont jamais envoyées au back-end du site de location." >}}

{{< figure src="diagram-page3.png" caption="Détail 3 : la vue de l'attestateur. L'attestateur cosigne un engagement sur la réponse TLS chiffrée sans pouvoir lire le montant du salaire. Le mécanisme de pot de miel rend la falsification économiquement irrationnelle." >}}

{{< figure src="diagram-page4.png" caption="Détail 4 : génération de la preuve ZK dans le navigateur. Le circuit WASM déchiffre la réponse localement, vérifie le prédicat sur le salaire et supprime le texte en clair. Seuls les octets de la preuve sont soumis." >}}

### MPC-TLS (DECO, TLSNotary)

C'est l'approche la plus rigoureuse sur le plan académique. Au lieu de faire passer le trafic par un attestateur, le client et un vérificateur exécutent conjointement la poignée de main TLS grâce au calcul multipartite (MPC). Le vérificateur co-dérive la clé MAC TLS sans jamais la voir en entier, de sorte qu'aucune des deux parties ne peut falsifier ce qu'a répondu le serveur.

**DECO** (Cornell Tech / IC3, ACM CCS 2020) est l'article fondateur. Il introduit la poignée de main à trois parties (3PH) : le prouveur détient la clé TLS, mais le MAC est calculé conjointement avec le vérificateur via un calcul à deux parties (2PC). C'est la participation du vérificateur au calcul du MAC qui rend les réponses du serveur infalsifiables, y compris par le prouveur. DECO introduit également l'ouverture sélective : des preuves ZK efficaces sur des sous-chaînes, qui exploitent la structure CBC-HMAC et ne nécessitent qu'environ 3 invocations AES au lieu de 1 024 avec une approche naïve.

**TLSNotary** est l'implémentation de production de l'approche MPC-TLS. L'article de synthèse de l'équipe vlayer publié en 2024 (arXiv:2409.17670) est la présentation la plus complète, schémas à l'appui, du fonctionnement réel du protocole : des circuits brouillés (garbled circuits) prennent en charge le calcul 2PC du MAC, des extensions OT le rendent efficace, et le protocole DEAP (Dual Execution with Asymmetric Privacy) gère la phase de divulgation sélective.

**Compromis** : la confiance requise est minimale, car le vérificateur ne détient jamais la clé de session, ce qui rend les attaques par collusion plus difficiles. Mais le MPC est coûteux en calcul. Les mesures de DECO font état d'une poignée de main à trois parties de 2,85 s sur un réseau étendu, plus 3 à 13 s pour la génération de la preuve ZK, avant toute logique applicative. L'approche par proxy de Reclaim s'exécute en moins d'une seconde.

### Approche fondée sur les TEE

Une troisième approche utilise des environnements d'exécution de confiance (TEE : Intel SGX, AMD SEV) pour attester qu'un client TLS s'est exécuté sans modification dans une enclave matérielle. L'attestation provient de la racine de confiance du fabricant du matériel plutôt que d'un MPC cryptographique. Plus rapide à mettre en œuvre et souvent plus rapide à l'exécution, elle hérite cependant du modèle de menace des TEE : des vulnérabilités matérielles (Spectre, attaques par canal auxiliaire sur SGX) peuvent annuler les garanties d'attestation. Elle n'est pas traitée en détail ici, car les approches MPC et par proxy reposent sur des fondements cryptographiques plus solides.

---

## Principales implémentations

### Reclaim Protocol

La pile zkTLS la plus déployée en 2026. Le livre blanc (v2.0, septembre 2025) décrit un système de production qui traite de véritables attestations financières. Reclaim a publié un tutoriel pratique lors de Devconnect 2025 à Buenos Aires et dispose d'un SDK actif pour les développeurs. Le réseau décentralisé d'attestateurs est opérationnel. Le système de preuves utilise PLONK/Groth16 pour la couche ZK.

L'architecture par proxy convient bien aux cas d'usage à haut débit où l'hypothèse d'honnêteté des attestateurs est économiquement fondée, ce qui couvre la plupart des cas d'usage de la fintech grand public et de l'identité.

### TLSNotary + vlayer

TLSNotary est l'implémentation de référence de MPC-TLS. vlayer est le principal acteur à bâtir des produits sur cette base : sa démonstration GitHub Contribution Verifier (présentée à Devconnect 2025) montre une attestation on-chain en direct d'un historique de contributions GitHub à l'aide de preuves TLSNotary. L'article de synthèse complet de l'équipe vlayer est le meilleur document unique pour comprendre ce que fait réellement le protocole au niveau des circuits.

### Brave DiStefano

L'approche de Brave Research (décembre 2024) aborde le problème du côté du navigateur. DiStefano (Designated-Commitment TLS / DCTLS) étend la poignée de main TLS afin que des engagements sur les données de session soient générés au niveau du navigateur pour un vérificateur désigné. Cela évite tout recours à un SDK ou à un proxy : la capacité de preuve est intégrée au navigateur lui-même. Le projet en est à ses débuts, mais c'est la seule approche qui vise un zkTLS natif dans le navigateur, sans client séparé.

### Primus Labs

Se concentre sur la couche d'efficacité cryptographique, en particulier Ferret OT (Oblivious Transfer, transfert inconscient) et QuickSilver pour la génération de preuves ZK, des briques utiles pour rendre MPC-TLS suffisamment rapide pour un usage réel. Présenté lors du zkTLS Day 2025.

---

## Le paysage concurrentiel

La conférence zkTLS Day, organisée lors de Devconnect 2025 (Buenos Aires, 19 novembre), a réuni pour la première fois les quatre grandes équipes de protocoles (vlayer, Primus Labs, Reclaim et TLSNotary) en tant que domaine coordonné. La principale tension du secteur réside dans le compromis proxy/MPC : Reclaim optimise les performances et la simplicité de déploiement ; TLSNotary optimise la solidité cryptographique.

Les deux approches résolvent le même problème utilisateur. La synthèse de Shoal Research (mars 2025) présente clairement le paysage des cas d'usage : Nike vérifiant la participation à un marathon à partir d'une application de course, Uber Eats vérifiant l'historique d'achats sur une plateforme de restauration pour des incitations inter-applications. La valeur est toujours la même : un utilisateur prouve quelque chose sur ses données Web2 à une partie de confiance Web3 (ou Web2), sans que cette dernière ait besoin d'une relation d'API avec la source de données d'origine.

Un article de 2025 (Singh et al.) en propose l'analyse de sécurité formelle : pour falsifier des preuves zkTLS, un adversaire doit casser soit la sécurité de la PRF de TLS, soit la solidité du SNARK, soit la clé de signature du notaire. Ces trois hypothèses de difficulté sont indépendantes, si bien qu'une falsification exige de casser simultanément plusieurs fondements cryptographiques.

---

## Front de recherche : du contenu des données à l'identité du certificat

Le domaine évolue au-delà de la preuve de *ce qu'a dit un serveur* vers la preuve de *l'identité du serveur*. L'article zk-X509 (Tokamak Network, mars 2026, arXiv:2603.25190) propose des preuves à divulgation nulle de connaissance sur l'infrastructure PKI X.509 existante (4 milliards de certificats actifs dans le monde) pour une identité décentralisée on-chain, sans KYC centralisé, sans lecteurs NFC ni nouvelle infrastructure DID.

C'est un prolongement naturel : si zkTLS prouve le contenu d'une réponse, zk-X509 prouve l'identité du serveur qui l'a produite. La combinaison des deux permet des affirmations prouvables de bout en bout : « le serveur `bank.com` (vérifié par une chaîne de confiance remontant à une autorité de certification racine) a renvoyé ces données précises à ce moment précis, et le prédicat suivant portant sur ces données est vrai ».

---

## Pourquoi c'est important pour la conformité

Pour les équipes qui travaillent dans des environnements fortement réglementés, zkTLS ouvre quelques possibilités concrètes qui sont aujourd'hui coûteuses ou impossibles :

**Des preuves d'audit sans octroi d'accès** : un fournisseur peut prouver que son portail de conformité affichait un état de contrôle précis à un moment précis, sans accorder à l'auditeur un accès direct au portail. La preuve est générée pendant la fenêtre d'audit et jointe au dossier de preuves.

**Surveillance automatisée des contrôles** : un système de surveillance peut générer en continu des preuves zkTLS attestant que le point de terminaison de configuration d'un service tiers renvoie les valeurs attendues, ce qui crée une piste d'audit vérifiable cryptographiquement sans que le fournisseur ait à créer une API d'attestation dédiée.

**Gestion du risque tiers sans partage de données** : une partie de confiance peut vérifier qu'une contrepartie détient certains justificatifs (SOC 2, statut de certification PCI, couverture d'assurance) à partir de l'interface web de la source faisant autorité, sans que la contrepartie ait à exporter ou partager le document sous-jacent.

Aucune de ces possibilités n'est aujourd'hui prête pour la production sous forme clé en main, mais le SDK de Reclaim s'en approche pour les cas simples portant sur le contenu des données, et les fondements cryptographiques sont solides.

---

## Synthèse

| | Proxy (Reclaim) | MPC-TLS (DECO/TLSNotary) | TEE |
|---|---|---|---|
| **Modèle de confiance** | Garantie économique de l'attestateur | MPC cryptographique | Fabricant du matériel |
| **Performances** | Rapide (<1 s) | Plus lent (3–15 s et plus) | Rapide |
| **Résistance à la falsification** | Économique | Cryptographique | Matériel + cryptographie |
| **Déploiement** | SDK, opérationnel | SDK, opérationnel | Dépend de l'implémentation |
| **Idéal pour** | Fintech grand public, identité | Forte valeur, confiance minimale | Contextes matériels spécifiques |

Le problème de la provenance TLS existe depuis que HTTPS est devenu le transport par défaut pour tout. zkTLS est la première tentative sérieuse de le résoudre sans exiger de modification côté serveur. L'approche par proxy est déployable dès maintenant ; l'approche MPC atteint progressivement des performances compatibles avec le déploiement. Le domaine évolue vite : les preuves de sécurité formelles sont solides et les implémentations rattrapent leur retard.

---

*Sources : Reclaim Protocol Whitepaper v2.0 (2025) ; DECO, Fan Zhang et al., ACM CCS 2020 (arXiv:1909.00938) ; TLSNotary Review, Kalka & Kirejczyk, vlayer Labs (arXiv:2409.17670) ; zkTLS Day, Devconnect 2025 ; Shoal Research zkTLS Overview (mars 2025) ; DiStefano Protocol, Brave Research (décembre 2024) ; zk-X509, Bak, Tokamak Network (arXiv:2603.25190, mars 2026) ; Singh et al., sécurité formelle de zkTLS (décembre 2025).*
