---
title: "Cómo reemplazar las credenciales estáticas de GCP en CI/CD con Workload Identity Federation"
slug: replacing-gcp-credentials-cicd-workload-identity
date: 2026-04-15
category: secure-devops
series: wif-gcp-cicd
series_part: 1
tags: [gcp, workload-identity-federation, github-actions, ci-cd, iam, service-accounts, pci-dss]
author: Kesten Broughton
---

# Cómo reemplazar las credenciales estáticas de GCP en CI/CD con Workload Identity Federation

*Parte 1 de 2: conceptos y arquitectura*

Si sus flujos de trabajo (workflows) de GitHub Actions se autentican en GCP con un secreto almacenado, ya sea un JSON de clave de cuenta de servicio, un `FIREBASE_TOKEN` o cualquier otra credencial de larga duración, usted tiene un problema de credenciales estáticas. No importa el formato de la credencial. El problema es que existe en reposo, en GitHub, y la generó una persona que quizá ya no trabaja en la organización.

Este artículo explica cómo reemplazar todas las credenciales estáticas de GCP de sus pipelines de CI/CD con **Workload Identity Federation (WIF)**: un enfoque en el que no se almacena ninguna credencial y cada ejecución de un workflow se autentica con un token de corta duración que caduca automáticamente. La Parte 1 cubre los conceptos y las tres decisiones de arquitectura que debe tomar antes de tocar cualquier CLI. La Parte 2 recorre la configuración real mediante un despliegue asistido por agentes.

---

## Principios rectores

Antes de entrar en la mecánica, conviene enunciar los principios que el diseño pretende hacer cumplir. Cada decisión de arquitectura de este artículo se deriva de uno de ellos.

**1. Separación estricta entre stg y prd.**
Stg y prd son dominios de seguridad distintos. Una credencial que funciona en stg no debe funcionar en prd, y viceversa. Esto se impone técnicamente (proyectos de GCP separados, cuentas de servicio separadas, GitHub Environments separados) y no solo mediante convenciones o procesos.

**2. Los desarrolladores tienen acceso amplio a stg.**
Los desarrolladores pueden hacer push a stg, lanzar workflows de stg e iterar libremente. El entorno stg existe para detectar problemas pronto. La fricción en stg ralentiza el desarrollo sin mejorar la seguridad.

**3. Solo CI/CD accede habitualmente a prd.**
Producción se modifica a través del pipeline automatizado. Los desarrolladores conservan la *capacidad* de acceder a prd para la respuesta a incidentes y tareas de administración, pero la vía normal pasa por CI/CD con una puerta de aprobación. La aprobación la gestiona el equipo de CODEOWNERS (`frontend-eng`): al menos un miembro que no sea el autor debe dar su visto bueno antes de que continúe un despliegue en prd.

**4. Los secretos siguen al entorno al que pertenecen.**
Un secreto que solo se necesita en stg reside en el ámbito del entorno `stg`. Un secreto que solo se necesita en prd reside en `prd`. Los secretos a nivel de repositorio se reservan para valores que son realmente iguales en todos los entornos. Un secreto de prd es físicamente inaccesible para un workflow que se ejecuta en el entorno stg, no por convención, sino porque GitHub no lo inyecta.

**5. La credencial es la última línea de defensa, no la primera.**
Las protecciones de rama, las puertas de aprobación de entorno y las condiciones de atributo de WIF se aplican antes de que se emita una credencial. Cuando una identidad de CI/CD se autentica en GCP, varios controles independientes ya han verificado que debe estar ejecutándose.

---

## El patrón habitual y por qué falla

Los workflows de GitHub Actions que interactúan con GCP suelen hacer dos cosas: leer secretos de Secret Manager y desplegar algo (Cloud Run, Firebase Functions, imágenes de Artifact Registry, etc.). Ambas operaciones requieren una identidad de GCP.

La forma habitual en que los equipos lo configuran:

1. Crear una cuenta de servicio de GCP con los permisos necesarios
2. Generar una clave JSON para esa cuenta de servicio
3. Codificarla en Base64 y almacenarla como secreto de GitHub (`GCP_SA_KEY`, `GOOGLE_CREDENTIALS` o similar)
4. En el workflow, decodificarla y activarla: `gcloud auth activate-service-account --key-file`

Algunos equipos usan `FIREBASE_TOKEN` (un token de actualización OAuth2 personal) específicamente para los despliegues de Firebase. Formato distinto, mismo problema.

**Lo que tienen en común estas credenciales:**

- **De larga duración**: las claves de cuenta de servicio no caducan a menos que se roten explícitamente. Los tokens de Firebase son válidos hasta que se revocan.
- **Vinculadas a una persona o a un proceso manual**: alguien generó la clave, alguien la almacenó, alguien tiene que acordarse de rotarla.
- **Estáticas**: permanecen en reposo en los secretos de GitHub, accesibles para cualquier persona con acceso de administrador al repositorio o para cualquier workflow que pueda leer secretos.
- **Amplias**: las claves de cuenta de servicio suelen tener más permisos de los necesarios ("dale Editor por ahora, ya lo restringiremos después").

Para el cumplimiento de PCI DSS, esto crea brechas concretas en tres requisitos:

- **Requisito 7** (restringir el acceso): una clave de cuenta de servicio almacenada concede acceso persistente a recursos de GCP, no un acceso limitado a una ejecución concreta de un workflow
- **Requisito 8** (identificar y autenticar): los sistemas automatizados deben usar identidades de máquina con ciclos de vida definidos, no claves vinculadas a personas o generadas de forma improvisada
- **Requisito 10** (registrar y supervisar): cuando varios workflows comparten una credencial o usan un token personal, los registros de auditoría pierden la atribución; se ve el correo electrónico de la cuenta de servicio, no qué desencadenó la acción

---

## Qué hace diferente Workload Identity Federation

En lugar de almacenar una credencial, WIF permite que un runner de GitHub Actions *demuestre qué es* ante GCP en tiempo real, mediante un token firmado que GitHub emite para cada ejecución de un workflow.

Este es el flujo completo:

**1. El workflow inicia un job.**

GitHub genera un JSON Web Token (JWT) OIDC de corta duración para esta ejecución concreta. El token está firmado con la clave privada de GitHub y contiene claims sobre la ejecución:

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

Este token no se puede falsificar: GCP puede verificarlo con las claves públicas de GitHub publicadas en una URL conocida.

**2. El paso `google-github-actions/auth` presenta este JWT a GCP.**

Llama al Security Token Service (STS) de GCP: "Tengo este JWT de GitHub. Quiero credenciales para la cuenta de servicio vinculada a mi identidad".

**3. GCP valida el JWT y comprueba la condición de atributo.**

El Workload Identity Pool confía en los tokens de `token.actions.githubusercontent.com`. GCP verifica la firma, comprueba la caducidad y evalúa la condición de la vinculación de IAM de la cuenta de servicio. Por ejemplo:

```
google.subject == "repo:your-org/your-repo:environment:prd"
```

Si la condición se cumple, GCP emite credenciales de corta duración (válidas durante 1 hora) para esa cuenta de servicio.

**4. El workflow se ejecuta con Application Default Credentials (ADC).**

`google-github-actions/auth` escribe las credenciales de corta duración en el entorno. Todas las herramientas de GCP (`gcloud`, Firebase CLI, el despliegue de Cloud Run, el SDK de Secret Manager) las recogen automáticamente. Sin archivo de clave. Sin `FIREBASE_TOKEN`. Sin el flag `--key-file`.

**El resultado:** credenciales que existen durante una hora, para una ejecución de workflow, para un repositorio y un entorno concretos. Nada que almacenar. Nada que rotar. Nada que exfiltrar.

---

## Una identidad por pipeline de CI/CD y por entorno

La unidad natural de la configuración de WIF es: una cuenta de servicio por cada par (proyecto de GCP, entorno). El pipeline de CI/CD de cada repositorio recibe dos identidades, una para staging y otra para producción, cada una con los permisos mínimos que ese pipeline realmente necesita.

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

Los permisos de cada cuenta de servicio dependen de lo que haga el pipeline. Un repositorio que despliega Firebase Functions necesita roles distintos que uno que sube imágenes Docker a Artifact Registry y despliega en Cloud Run. La fase de examen (Parte 2) determina qué hace realmente cada workflow antes de asignar roles.

---

## Las tres decisiones que debe tomar

### Decisión 1: ¿Dónde reside el WIF Pool?

La única función del pool es establecer la confianza en el emisor OIDC de GitHub. Se crea una vez, en un proyecto, y todas las cuentas de servicio de todos sus proyectos pueden hacer referencia a él.

**Cree un único pool en su proyecto de operaciones compartido.** Para una organización con 20 repositorios y 40 proyectos de GCP, un enfoque de un pool por proyecto implica mantener 40 configuraciones idénticas. Un único pool implica mantener una.

### Decisión 2: ¿Condiciones de rama o GitHub Environments?

La condición de la vinculación de IAM de cada cuenta de servicio determina qué identidad de GitHub puede usarla. Hay dos opciones:

**Basada en ramas:** `attribute.ref == "refs/heads/main"`: solo los workflows lanzados en `main` pueden usar la cuenta de servicio de prd. Sencillo, sin configuración adicional en GitHub.

**GitHub Environments:** `google.subject == "repo:org/repo:environment:prd"`: solo un job de workflow que declare `environment: prd` puede usar la cuenta de servicio de prd. Requiere configurar GitHub Environments en cada repositorio, pero añade puertas de aprobación.

**Para sistemas PCI, use GitHub Environments.** Las puertas de aprobación crean un punto de control humano documentado antes de cada cambio en producción. El registro de auditoría de entornos de GitHub registra quién aprobó cada despliegue, y esa es evidencia visible para el auditor.

### Decisión 3: ¿Qué permisos necesita cada cuenta de servicio?

Esto lo determina lo que hace realmente el workflow. Patrones habituales:

| Tipo de workflow | Roles mínimos |
|---|---|
| Leer secretos de Secret Manager | `roles/secretmanager.secretAccessor` |
| Desplegar Firebase Functions | `roles/firebase.admin`, `roles/cloudfunctions.developer`, `roles/iam.serviceAccountUser` |
| Subir a Artifact Registry + desplegar Cloud Run | `roles/artifactregistry.writer`, `roles/run.developer`, `roles/iam.serviceAccountUser` |
| Todo lo anterior | Combine lo anterior; sigue sin `roles/editor` |

La fase de examen determina qué hace cada workflow antes de que usted asigne roles. No asigne `roles/editor` como atajo: concede acceso de escritura a casi todos los servicios de GCP y no superará una revisión PCI.

---

## Cómo se impone el aislamiento

La vinculación de IAM de cada cuenta de servicio tiene una condición de atributo:

```
google.subject == "repo:pci-tamper-protect/project-foo:environment:prd"
```

Cuando un job de workflow solicita credenciales, GCP comprueba esta condición con los claims del token OIDC. Si el job se ejecuta en el entorno `stg` (o en cualquier otro entorno, o sin entorno), la condición no coincide y se deniegan las credenciales. No hay forma de eludir esto desde dentro de un workflow: modificar las vinculaciones de IAM requiere permisos de IAM de GCP que el workflow no tiene.

La cuenta de servicio de stg de un repositorio no puede usarla otro repositorio. La cuenta de servicio de prd de un repositorio no puede usarla un workflow de stg del mismo repositorio. Cada identidad tiene un alcance preciso.

---

## Lo que ve un auditor PCI

Con el patrón de credenciales estáticas, el auditor pregunta cómo garantiza usted que solo el personal autorizado despliega en producción. La respuesta describe un proceso humano: alguien generó una clave, alguien la almacenó, alguien tiene que acordarse de rotarla.

Con WIF y GitHub Environments:

- **Req. 7**: cada cuenta de servicio tiene los permisos mínimos para su workflow concreto, no un acceso amplio a nivel de proyecto
- **Req. 8**: identidades de máquina con un alcance definido y cero credenciales almacenadas sustituyen a los tokens personales improvisados y a las claves de cuenta de servicio compartidas
- **Req. 10**: cada despliegue en producción queda registrado en la auditoría de entornos de GitHub con marca de tiempo, commit y aprobador

El control es técnico y demostrable, no procedimental.

---

## Parte 2

La [Parte 2 →]({{< relref "2026-04-15-credential-free-firebase-deployments-setup.md" >}}) cubre el despliegue asistido por agentes: examinar qué credenciales de GCP existen en sus repositorios, asignar a cada workflow los permisos que requiere y ejecutar la configuración repositorio por repositorio, con revisión humana en cada vinculación de IAM.

---

*PCI Oasis publica contenido de ingeniería para equipos que construyen y operan sistemas que cumplen con PCI.*
