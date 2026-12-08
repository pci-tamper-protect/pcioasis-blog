---
title: "Migración de Cloud Build a GitHub Actions con Workload Identity Federation"
slug: migrating-cloud-build-gha-wif
date: 2026-06-23
category: secure-devops
series: wif-gcp-cicd
series_part: 3
tags: [github-actions, workload-identity-federation, gcp, cloud-run, ci-cd, security, pci-dss]
author: Aya Ibrahim Mehjez
---

# Migración de Cloud Build a GitHub Actions con Workload Identity Federation

Este artículo documenta la migración del CI/CD de `pcioasis-payments` de Cloud Build a GitHub Actions mediante Workload Identity Federation (WIF). Es un registro de una implementación concreta (identificadores de proyecto específicos, nombres de scripts y las decisiones exactas de orden que tomamos), no un tutorial general.

Si desea el contexto conceptual sobre WIF, lea primero la [Parte 1](./2026-04-15-replacing-gcp-credentials-in-cicd-with-wif.md). Este artículo da por supuesto que usted entiende qué hace WIF y se centra en cómo lo aplicamos.

---

## Por qué dejamos Cloud Build

Cloud Build tiene una ventaja importante cuando su pipeline reside por completo dentro de GCP: el runner es un recurso de GCP, por lo que tiene una identidad nativa de GCP sin necesidad de negociar credenciales. Para un equipo pequeño que despliega un único servicio, esa simplicidad es real.

El problema es que los triggers de Cloud Build se configuran en la consola de GCP, no en el repositorio. Cuando quiere saber qué se ejecuta al hacer push a `main`, tiene que mirar en dos sitios: el código del workflow en el repositorio y la configuración del trigger en la consola. Esas dos fuentes de verdad se desalinean. Tuvimos casos en los que el trigger de la consola apuntaba a una rama que ya no existía, y casos en los que se actualizó un `cloudbuild.yaml` en el repositorio sin que nadie actualizara las variables de sustitución del trigger.

GitHub Actions resuelve esto al colocar toda la definición del pipeline (triggers, pasos, variables de entorno, puertas de aprobación) en el repositorio. Una única fuente de verdad, revisada en los PR y visible en el mismo `git blame` que el código de la aplicación. Para un sistema dentro del alcance de PCI, esta diferencia en la auditabilidad importa.

El coste de pasar a GHA es que los runners están fuera de GCP, por lo que se pierde la identidad nativa. Se necesita un mecanismo para autenticarlos. La respuesta equivocada es una clave de cuenta de servicio almacenada. La respuesta correcta es WIF.

---

## Lo que teníamos antes

Antes de esta migración, `pcioasis-payments` se desplegaba mediante un trigger de Cloud Build en cada proyecto de GCP (`payments-pcioasis-stg` y `payments-pcioasis-prd`). La cuenta de servicio de Cloud Build tenía los permisos necesarios para subir imágenes a Artifact Registry y desplegar en Cloud Run. No había credenciales en GitHub: la identidad nativa de GCP de Cloud Build se encargaba de todo.

Las carencias eran:

- **Sin puerta de aprobación en producción.** Los triggers de Cloud Build se activan inmediatamente con el push. No había ningún punto de control humano antes de que un commit llegara a `payments-pcioasis-prd`.
- **Configuración del pipeline repartida entre dos sistemas.** El `cloudbuild.yaml` del repositorio y la configuración del trigger en la consola eran artefactos separados.
- **Sin control de concurrencia.** Dos push rápidos a `main` podían producir dos ejecuciones simultáneas de Cloud Build desplegando imágenes distintas en el mismo servicio de Cloud Run.

---

## La arquitectura que adoptamos

### Dos cuentas de servicio por entorno

El diseño usa dos identidades distintas por entorno, una para el pipeline de CI/CD y otra para el servicio en ejecución:

**Cuenta de servicio de despliegue** (`github-cloudrun-deploy@<project>.iam.gserviceaccount.com`): la usa GitHub Actions durante una ejecución de despliegue. Tiene exactamente los permisos que necesita un despliegue y nada más:
- `roles/secretmanager.secretAccessor`: para obtener el secreto `.env` durante la compilación
- `roles/artifactregistry.writer`: para subir imágenes Docker a Artifact Registry
- `roles/run.admin`: para desplegar en Cloud Run

**Cuenta de servicio de runtime** (`cloudrun-runtime@<project>.iam.gserviceaccount.com`): asociada al propio servicio de Cloud Run. Solo tiene los permisos que necesita la aplicación en ejecución, sin permisos de despliegue. La cuenta de servicio de despliegue nunca se asocia al servicio en producción.

Esta separación implica que una credencial de despliegue comprometida no puede usarse para escalar permisos en tiempo de ejecución, y que una credencial de runtime comprometida no puede usarse para subir nuevas imágenes ni lanzar despliegues.

### Un único pool de WIF, compartido por todos los proyectos

El Workload Identity Pool reside en un proyecto compartido dedicado, `wif-pcioasis-global`, y no en el proyecto de stg ni en el de prd. Todas las cuentas de servicio de todos los proyectos hacen referencia al mismo pool y al mismo proveedor. Añadir a WIF la cuenta de servicio de despliegue de un servicio nuevo no requiere crear nueva infraestructura de pool.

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

La vinculación de WIF de cada cuenta de servicio de despliegue está limitada tanto al repositorio (`pci-tamper-protect/pcioasis-payments`) como al entorno de GitHub (`stg` o `prd`). Un job que se ejecuta en el entorno `stg` no puede suplantar a la cuenta de servicio de despliegue de prd: la condición de atributo no coincide.

---

## Los scripts de configuración

La configuración se orquesta mediante un pequeño conjunto de scripts de shell numerados en `deploy/`. Estos delegan en scripts de WIF compartidos del repositorio `pcioasis-ops`, que contienen la lógica de infraestructura genérica y reutilizable. Los scripts numerados aportan la configuración específica de cada servicio.

### `01-setup-env.sh`

Se ejecuta una vez por entorno para aprovisionar toda la infraestructura de GCP:

```bash
./01-setup-env.sh --env stg
./01-setup-env.sh --env prd
```

Internamente, ejecuta dos pasos en orden.

**Paso A**: crea la cuenta de servicio de despliegue y configura su vinculación de WIF:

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

**Paso B**: crea el repositorio de Artifact Registry, la cuenta de servicio de runtime y las vinculaciones de IAM restantes:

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

El Paso A debe completarse antes del Paso B. El script de infraestructura concede a la cuenta de servicio de despliegue `iam.serviceAccountUser` sobre la cuenta de servicio de runtime (necesario para `gcloud run deploy --service-account`), y esa concesión falla si la cuenta de servicio de despliegue todavía no existe.

### `03-set-github-vars.sh`

Establece el nombre del recurso del proveedor de WIF como variable de GitHub Actions a nivel de repositorio:

```bash
gh variable set WIF_PROVIDER \
  --body "projects/915700598355/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc" \
  --repo "pci-tamper-protect/pcioasis-payments"
```

`WIF_PROVIDER` es una *variable* de GitHub, no un secreto. El nombre del recurso del proveedor no es sensible: es un identificador público, y tratarlo como secreto agrega fricción sin aportar seguridad. Tanto `deploy-stg.yml` como `deploy-prd.yml` lo leen de `vars.WIF_PROVIDER`, de modo que una sola variable sirve para ambos entornos.

### `05-switch-runtime-sa.sh`

Cambia el servicio de Cloud Run en producción para que use la cuenta de servicio de runtime dedicada:

```bash
./05-switch-runtime-sa.sh --env stg
./05-switch-runtime-sa.sh --env prd
```

Este script está separado deliberadamente de `01-setup-env.sh` y solo se ejecuta después de que el nuevo workflow de GHA haya completado un despliegue completo satisfactorio. Ejecutarlo antes de la validación dejaría el servicio funcionando con la nueva cuenta de servicio de runtime pero sin una vía de despliegue confirmada: si el primer despliegue de GHA fallara, la recuperación exigiría volver a cambiar la cuenta de servicio manualmente.

---

## Los workflows

Tanto `deploy-stg.yml` como `deploy-prd.yml` siguen la misma estructura. Las diferencias son las ramas que los activan, los identificadores de proyecto, el nombre del entorno y el nombre del secreto.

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

Producción (`deploy-prd.yml`) es idéntico salvo por lo siguiente:
- Trigger: solo `push` a `main`, sin trigger `pull_request`
- `environment: prd`: este entorno está configurado en GitHub para requerir aprobación manual antes de que se ejecute el job
- Nombre del secreto: `ENV_PRD`
- Todos los nombres de recursos usan `payments-pcioasis-prd`

**Decisiones clave en el diseño del workflow:**

`id-token: write` en los permisos del job es innegociable: GitHub no emitirá un token OIDC para un job que no lo declare.

`cancel-in-progress: false` en la concurrencia significa que un despliegue en curso siempre termina. No queremos que un push más reciente cancele un despliegue que está a mitad de subir una imagen a Artifact Registry o a mitad de un `gcloud run deploy`.

El paso de despliegue usa `${{ github.sha }}` como etiqueta de la imagen, no `latest`. El servicio en ejecución queda fijado a un commit concreto y auditable. `latest` se sube como etiqueta de conveniencia, pero nunca se usa en el propio comando de despliegue.

---

## Dificultades

### Dificultad 1: el orden de aprovisionamiento

El script de configuración de infraestructura (`03-setup-cloudrun-infra.sh`) concede a la cuenta de servicio de despliegue `iam.serviceAccountUser` sobre la cuenta de servicio de runtime. Esto falla si la cuenta de servicio de despliegue no existe cuando se ejecuta el script. El error de `gcloud` no deja clara la causa a primera vista: informa de un fallo al actualizar la política de IAM en lugar de "SA not found".

La solución está en el diseño de los scripts: el Paso A y el Paso B se invocan en secuencia dentro de `01-setup-env.sh`, y el Paso A siempre termina antes de que empiece el Paso B. Si ejecuta el Paso B de forma aislada contra un proyecto recién creado (sin cuenta de servicio de despliegue), fallará. La convención de scripts numerados hace explícito el orden.

### Dificultad 2: el momento de cambiar la cuenta de servicio de runtime

Aprovisionamos la cuenta de servicio de runtime como parte del Paso B, pero al principio no la asociamos de inmediato al servicio en producción. El servicio de Cloud Run en ejecución seguía usando la identidad de la cuenta de servicio de Cloud Build.

El script `05-switch-runtime-sa.sh` existe precisamente para gestionar este traspaso en el momento adecuado. Los comentarios del script son directos sobre el riesgo: cambiar el servicio a la nueva cuenta de servicio de runtime antes de que el workflow de GHA haya completado un despliegue completo satisfactorio abre una ventana en la que el servicio funciona con una identidad nueva pero no hay una vía probada para volver a desplegarlo si hay que cambiar algo. Primero validamos el workflow de principio a fin en staging, confirmamos un despliegue satisfactorio y solo entonces ejecutamos `05-switch-runtime-sa.sh --env stg`. La misma secuencia para producción.

### Dificultad 3: `WIF_PROVIDER` es el mismo para ambos entornos

Como el pool reside en `wif-pcioasis-global` y no en el proyecto de ninguno de los entornos, el nombre completo del recurso del proveedor es idéntico para staging y producción:

```
projects/915700598355/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc
```

Esto es correcto por diseño (el pool es compartido), pero resulta algo contraintuitivo. El aislamiento de seguridad entre stg y prd no está en el valor del proveedor. Está en la condición de la vinculación de WIF de cada cuenta de servicio (limitada a `environment:stg` o `environment:prd`) y en la declaración `environment:` del job de GHA. Establecer `WIF_PROVIDER` una sola vez a nivel de repositorio, en lugar de por entorno, lo refuerza: el proveedor es infraestructura compartida y la limitación por entorno se impone en el lado de GCP.

---

## Lo que tenemos ahora

El estado completo tras la migración:

| | Antes (Cloud Build) | Después (GHA + WIF) |
|---|---|---|
| Credenciales almacenadas en GitHub | Ninguna (Cloud Build era nativo de GCP) | Ninguna |
| Ubicación de la definición del pipeline | `cloudbuild.yaml` + trigger en la consola de GCP | Solo `.github/workflows/` |
| Puerta de aprobación en producción | No | Sí (entorno de GitHub) |
| Control de concurrencia | No | Sí (`cancel-in-progress: false`) |
| Aislamiento de la cuenta de servicio de despliegue | Cuenta de servicio de Cloud Build (compartida) | Por entorno y por repositorio |
| Cuenta de servicio de runtime | Cuenta de servicio de Cloud Build (la misma que la de despliegue) | Separada, con mínimo privilegio |
| Duración de las credenciales | N/A (identidad nativa) | 1 hora por ejecución de workflow |

No hay claves de cuenta de servicio en los secretos de GitHub. No hay credenciales de larga duración de ningún tipo. La variable `WIF_PROVIDER` no es sensible. Cada despliegue se autentica demostrando qué es (un job de workflow de un repositorio concreto que se ejecuta en un entorno de GitHub concreto) y recibe credenciales que caducan cuando termina el job.

La cuenta de servicio de despliegue y la de runtime son identidades distintas. Un compromiso de la vía de despliegue no puede usarse para escalar permisos en tiempo de ejecución, y un compromiso de la identidad de runtime no puede usarse para subir nuevas imágenes ni lanzar despliegues.

Cada despliegue en producción requiere una aprobación humana registrada en el registro de auditoría del entorno de GitHub: marca de tiempo, SHA del commit e identidad del aprobador. Ese registro está a disposición de los auditores sin ninguna instrumentación adicional.

---

## Lecciones aprendidas

Esta migración llevó más tiempo del que esperaba cuando la examiné por primera vez. WIF, cuentas de servicio, vinculaciones de IAM, entornos de GitHub: nada de ello me resultaba familiar cuando empecé. Tuve que leer las mismas páginas de la documentación de GCP varias veces antes de que las piezas encajaran.

Algunas cosas que me habría gustado saber al principio:

**El orden importa más que los comandos.** Lo más difícil no fue escribir los scripts, sino entender por qué el Paso A tenía que ejecutarse antes del Paso B y por qué el cambio de la cuenta de servicio de runtime tenía que hacerse después de un despliegue validado. Una vez que entendí la cadena de dependencias, los scripts cobraron sentido. Antes, eran solo comandos que ejecutaba esperando que funcionaran.

**Los errores son información.** Cuando el script de infraestructura falló porque la cuenta de servicio de despliegue todavía no existía, el mensaje de error no dejaba clara la causa. Aprender a leer los errores de IAM, y a rastrearlos hasta un recurso que falta o un orden incorrecto, es una habilidad en sí misma. Cada fallo me enseñó algo sobre cómo funciona realmente GCP por dentro.

**La infraestructura es simplemente código con consecuencias.** Yo venía del frontend y del código de aplicaciones. La infraestructura se sentía distinta: más permanente, más difícil de deshacer. Pero se aplica la misma disciplina: entender qué hace cada línea antes de ejecutarla, revisar los cambios antes de que lleguen a producción y probar primero en staging. Las herramientas son distintas; la forma de pensar es la misma.

**Se va aclarando sobre la marcha.** La primera vez que leí sobre WIF, no entendía por qué era mejor que una clave de cuenta de servicio. Al final de esta migración, podía explicarle el modelo de amenazas a otra persona. Ese cambio, de "ejecutar comandos" a "entender por qué", es lo que hizo que mereciera la pena el tiempo invertido.

La tarea era más difícil al principio de lo que parecía. Siempre lo es. Pero cada pieza de infraestructura que no entendía al principio es algo que ahora entiendo. Es un buen intercambio.

---

*PCI Oasis publica contenido de ingeniería para equipos que construyen y operan sistemas que cumplen con PCI. Los artículos reflejan decisiones de implementación reales, no marcos de cumplimiento teóricos.*
