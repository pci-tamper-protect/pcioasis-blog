---
title: "Cómo configurar Workload Identity Federation: un despliegue asistido por agentes"
slug: replacing-gcp-credentials-cicd-wif-setup
date: 2026-04-15
category: secure-devops
series: wif-gcp-cicd
series_part: 2
tags: [gcp, workload-identity-federation, github-actions, iam, service-accounts, claude-code, ai-agents, pci-dss]
author: Kesten Broughton
---

# Cómo configurar Workload Identity Federation: un despliegue asistido por agentes

*Parte 2 de 2: implementación*

La [Parte 1](./2026-04-15-replacing-gcp-credentials-in-cicd-with-wif.md) explicó los conceptos y las tres decisiones que debe tomar: dónde reside el pool de WIF, si usar condiciones de rama o de entorno y quién aprueba los despliegues en producción.

Este artículo recorre el despliegue real con un agente de programación con IA (Claude Code) que examina su infraestructura existente, propone un plan y lo ejecuta paso a paso, mientras usted revisa y aprueba en cada punto de decisión. El agente se encarga del trabajo mecánico. Usted toma las decisiones de seguridad.

---

## ¿Por qué usar un agente en lugar de ejecutar scripts directamente?

Los scripts codifican un procedimiento fijo. Los agentes pueden examinar lo que realmente existe antes de proponer qué hacer.

En un despliegue de WIF, la estructura actual de su organización en GCP lo determina casi todo: dónde debe residir el pool, qué proyectos necesitan cuentas de servicio, cómo son las políticas de IAM actuales y qué podría romperse si las modifica. Ejecutar un script sin comprender el estado actual es la forma de generar desviaciones de IAM (IAM drift).

El enfoque que seguimos:
1. **Examinar**: el agente lee su organización, sus proyectos y su IAM actuales en GCP
2. **Planificar**: el agente propone una configuración de WIF basada en lo que encontró
3. **Revisar**: usted lee el plan y corrige cualquier suposición errónea
4. **Ejecutar**: el agente ejecuta los comandos paso a paso y se detiene en los críticos

Los pasos críticos (las vinculaciones de IAM y la configuración de GitHub Environments) son aquellos en los que usted debe leer exactamente lo que se va a establecer antes de que ocurra.

---

## Requisitos previos

Antes de empezar, confirme que dispone de:

- La CLI `gcloud` autenticada: `gcloud auth list`
- La CLI `gh` autenticada: `gh auth status`
- Permisos de IAM de GCP a nivel de organización o de carpeta (para crear el pool de WIF)
- Acceso de administrador en GitHub a los repositorios que va a migrar

Si `gcloud auth list` no muestra ninguna cuenta, ejecute:
```
gcloud auth login
gcloud auth application-default login
```

---

## Fase 1: Examinar la infraestructura existente

Dé al agente este prompt para inventariar lo que tiene antes de proponer cambios.

> **Prompt para el agente: Fase 1, examinar**
>
> Quiero configurar Workload Identity Federation (WIF) para GitHub Actions en toda nuestra organización de GCP, en sustitución de los despliegues de Firebase basados en FIREBASE_TOKEN.
>
> Antes de proponer nada, examina nuestra infraestructura existente:
>
> 1. Ejecuta `gcloud organizations list` y `gcloud resource-manager folders list --organization=ORG_ID` para trazar la jerarquía de carpetas
> 2. Ejecuta `gcloud projects list --format="table(projectId,parent.id,parent.type)"` para ver todos los proyectos y a qué carpeta pertenecen
> 3. En el proyecto de operaciones/compartido (busca uno con un nombre del tipo `ops-*` o `*-global`), comprueba si ya existe un pool de WIF: `gcloud iam workload-identity-pools list --location=global --project=OPS_PROJECT`
> 4. En cada proyecto que tenga recursos de Firebase (busca `ui-firebase-*` o similar), revisa las cuentas de servicio existentes: `gcloud iam service-accounts list --project=PROJECT_ID`
> 5. Revisa nuestros workflows de GitHub Actions: lee todos los archivos `.github/workflows/*.yml` del repositorio actual e identifica cuáles usan `FIREBASE_TOKEN` o `GCP_SA_KEY`
>
> Informa de:
> - La jerarquía de carpetas en forma de árbol
> - Qué proyectos existen y su finalidad (dedúcela de los nombres)
> - Si ya existe un pool de WIF en algún lugar
> - Qué workflows hay que migrar y en qué proyectos de GCP despliegan
> - Las cuentas de servicio existentes que podrían reutilizarse
>
> No hagas ningún cambio todavía. Esto es un inventario de solo lectura.

**Qué buscar en el informe del agente:**

Lea con atención el árbol de carpetas. El pool de WIF debe residir en el proyecto que ya funciona como centro de su infraestructura compartida. Si el agente identifica un proyecto con un nombre del tipo `ops-*-global`, casi con seguridad es la ubicación adecuada. Si varios proyectos podrían alojar el pool, pida al agente que explique las ventajas e inconvenientes antes de decidir.

---

## Fase 2: Proponer un plan

Una vez que tenga el inventario, dé al agente este prompt.

> **Prompt para el agente: Fase 2, planificar**
>
> A partir del inventario de la infraestructura, propón un plan de configuración de WIF. El plan debe:
>
> 1. Identificar qué proyecto de GCP alojará el único pool de WIF compartido y explicar por qué
> 2. Enumerar cada terna (repositorio de GitHub, proyecto de GCP, entorno) que necesita una cuenta de servicio y una vinculación de IAM, en formato de tabla
> 3. Para cada vinculación, escribir la condición de atributo exacta que se establecerá (con GitHub Environments, no condiciones de rama: queremos puertas de aprobación en prd)
> 4. Enumerar los roles de IAM mínimos que necesita cada cuenta de servicio para desplegar Firebase Functions
> 5. Enumerar en qué repositorios de GitHub hay que crear los entornos `stg` y `prd`
> 6. Identificar las cuentas de servicio o vinculaciones existentes que entrarían en conflicto con esta configuración o que esta sustituiría
>
> Presenta el plan como pasos numerados con los comandos `gcloud` y `gh` exactos que se ejecutarán en cada paso. Para cada comando, incluye una explicación de una frase sobre qué hace y por qué es necesario.
>
> No ejecutes ningún comando todavía.

**Qué revisar en el plan:**

Las dos secciones que requieren su revisión cuidadosa antes de continuar:

**Tabla de vinculaciones de IAM.** Cada fila debe mostrar: el correo electrónico de la cuenta de servicio, la condición de atributo y lo que significa esa condición en lenguaje llano. Por ejemplo:

```
SA: github-deployer@ui-firebase-pcioasis-prd.iam.gserviceaccount.com
Condition: google.subject == "repo:pci-tamper-protect/e-skimming-app:environment:prd"
Meaning: only a GitHub Actions job that declares 'environment: prd'
         in the pci-tamper-protect/e-skimming-app repo can use this SA
```

Si alguna condición es más amplia de lo que pretende (por ejemplo, si le falta el ámbito `repository` y cualquier repositorio de su organización podría activarla), corrija el plan antes de continuar.

**Lista de roles.** El despliegue de Firebase Functions requiere un conjunto concreto de roles. El plan no debe incluir `roles/editor` ni `roles/owner`. Si ve alguno de ellos, rechácelo y pida los roles mínimos necesarios.

---

## Fase 3: Ajustar el plan

Aquí es donde usted toma el control. Ajustes habituales:

**Si el proyecto del pool es incorrecto:**
> El inventario muestra `ops-pcioasis-global-470710` como el proyecto de operaciones compartido. Úsalo para el pool de WIF, no `pcioasis-operations`.

**Si los roles son demasiado amplios:**
> Elimina `roles/editor`. La cuenta de servicio solo necesita desplegar Firebase Functions. Averigua los roles mínimos necesarios para `firebase deploy --only functions` y usa esos.

**Si un repositorio despliega en varios proyectos:**
> El repositorio `e-skimming-app` despliega tanto en `ui-firebase-pcioasis-stg` como en `ui-firebase-pcioasis-prd`. Asegúrate de que el plan crea cuentas de servicio separadas en cada proyecto con vinculaciones separadas, y no una sola cuenta de servicio con acceso a ambos.

**Si quiere añadir un revisor para prd:**
> Añade `kesten.broughton@pcioasis.com` como revisor obligatorio en el GitHub Environment de prd. Establece `prevent_self_review: true`.

Pida al agente que revise el plan hasta que refleje con exactitud su intención. Este intercambio es la parte más valiosa del proceso: saca a la luz las suposiciones antes de que se modifique nada.

---

## Fase 4: Ejecutar, con usted a los mandos

Una vez aprobado el plan, ejecútelo por etapas. No pida al agente que lo ejecute todo de una vez.

### Etapa A: Crear el pool de WIF (se ejecuta una vez, riesgo bajo)

> **Prompt para el agente: Etapa A**
>
> Ejecuta el Paso 1 del plan: crea el pool de WIF y el proveedor OIDC de GitHub en `ops-pcioasis-global-470710`.
>
> Antes de ejecutar cada comando, muéstralo junto con su explicación. Después de ejecutarlo, muestra la salida y confirma qué se ha creado.
>
> Si algún comando falla, detente y explica el motivo antes de intentar cualquier otra cosa.

Crear el pool es de bajo riesgo: es un recurso nuevo del que todavía no depende nada. Si algo sale mal, lo elimina y vuelve a intentarlo.

Tras esta etapa, el agente debe mostrar el nombre completo del recurso del proveedor. **Guarde esta cadena.** La necesitará en cada archivo de workflow que actualice. Tiene este aspecto:

```
projects/123456789/locations/global/workloadIdentityPools/github-actions-pool/providers/github-oidc
```

### Etapa B: Crear cuentas de servicio y vinculaciones de IAM (un repositorio cada vez)

> **Prompt para el agente: Etapa B (un repositorio)**
>
> Ejecuta los pasos de cuenta de servicio y vinculación de IAM solo para el repositorio `e-skimming-app`.
>
> Para cada comando de vinculación de IAM, muestra el comando completo y la expresión de condición que se establecerá. Detente y pídeme confirmación antes de ejecutar la vinculación: quiero verificar que la condición es correcta antes de que surta efecto.
>
> Una vez creada la vinculación, ejecuta `gcloud iam service-accounts get-iam-policy SA_EMAIL` y muéstrame el resultado para que pueda verificar que la vinculación se estableció correctamente.

**¿Por qué detenerse en la vinculación?** La condición de atributo es la pieza crítica para la seguridad. Si la establece de forma incorrecta (demasiado amplia, con un formato de subject erróneo o con el repositorio equivocado), un workflow que no debería tener acceso a una cuenta de servicio podría obtenerlo. Leer la condición exacta antes de aplicarla compensa los 30 segundos adicionales.

La salida que debería ver tras una vinculación de prd correcta:

```yaml
bindings:
- condition:
    expression: google.subject == "repo:pci-tamper-protect/e-skimming-app:environment:prd"
    title: github-env-prd
  members:
  - principalSet://iam.googleapis.com/projects/.../workloadIdentityPools/github-actions-pool/attribute.repository/pci-tamper-protect/e-skimming-app
  role: roles/iam.workloadIdentityUser
```

Si la expresión de la condición no coincide exactamente con lo que pretendía, corríjala antes de pasar al siguiente repositorio.

### Etapa C: Crear GitHub Environments

> **Prompt para el agente: Etapa C**
>
> Para el repositorio `pci-tamper-protect/e-skimming-app`, crea los GitHub Environments `stg` y `prd` con la CLI `gh`.
>
> - stg: sin aprobación obligatoria, restringido a la rama `stg`
> - prd: requiere la aprobación de kbroughton, restringido a la rama `main`, con la prevención de autorrevisión activada
>
> Muestra cada llamada a `gh api` antes de ejecutarla. Después de crear cada entorno, recupéralo con `gh api repos/pci-tamper-protect/e-skimming-app/environments/ENVIRONMENT_NAME` y muéstrame la configuración para que pueda verificar que coincide con lo previsto.

Tras esta etapa, verifíquelo en la interfaz de GitHub: `https://github.com/pci-tamper-protect/e-skimming-app/settings/environments`. El entorno prd debe mostrar el revisor obligatorio y la restricción a la rama `main`. Verlo en la interfaz es la confirmación.

### Etapa D: Actualizar el archivo de workflow

> **Prompt para el agente: Etapa D**
>
> Actualiza `.github/workflows/deploy-functions-stg.yml` para que use WIF en lugar de `FIREBASE_TOKEN`.
>
> Los cambios necesarios:
> - Agregar `id-token: write` al bloque `permissions` del job (necesario para WIF)
> - Agregar `environment: stg` al job
> - Sustituir el paso de despliegue por dos pasos: un paso `google-github-actions/auth@v2` que use el proveedor de WIF y la cuenta de servicio de stg, y después el paso de despliegue de firebase (sin `FIREBASE_TOKEN` en env)
>
> Muéstrame el diff antes de escribir el archivo. Usa estos valores:
> - Proveedor de WIF: [pegue el nombre del recurso del proveedor de la Etapa A]
> - Cuenta de servicio: github-deployer@ui-firebase-pcioasis-stg.iam.gserviceaccount.com

Revise el diff. Los puntos clave que debe confirmar:
- `id-token: write` está en `permissions`: sin esto, GitHub no emitirá un token OIDC para el job
- `environment: stg` está en el job, no en el paso: esto controla el subject de OIDC
- No hay `FIREBASE_TOKEN` en el workflow actualizado
- El paso `google-github-actions/auth@v2` usa `v2`, no una versión anterior

Una vez revisado el diff, indique al agente que lo aplique. Después, haga push de la rama y observe la ejecución del workflow en GitHub Actions. El paso de autenticación debe completarse sin ningún secreto almacenado.

---

## Fase 5: Validar antes de eliminar la credencial antigua

No elimine `FIREBASE_TOKEN` de sus secretos de GitHub hasta haber confirmado que el workflow basado en WIF funciona de principio a fin.

Ejecute el workflow actualizado en `stg` y verifique:

1. El paso "Authenticate to GCP (WIF)" se completa correctamente
2. El paso `firebase deploy` se completa correctamente
3. El despliegue aparece en la consola de Firebase
4. No hay errores en los registros del workflow que hagan referencia a `FIREBASE_TOKEN` o a la autenticación

Solo después de una ejecución completa satisfactoria debe eliminar `FIREBASE_TOKEN` de `Settings → Secrets and variables → Actions`.

---

## Despliegue en varios repositorios

Una vez que funcione en un repositorio, el patrón se repite. Para cada repositorio adicional, ejecute las Etapas B, C y D; la Etapa A (el pool) ya está hecha.

> **Prompt para el agente: despliegue por lotes**
>
> Tengo WIF configurado para `e-skimming-app`. Ahora extiéndelo a estos repositorios adicionales:
> [lista de repositorios]
>
> Para cada repositorio, sigue el mismo proceso: crea las cuentas de servicio, establece las vinculaciones de IAM (detente para que confirme cada vinculación), crea los GitHub Environments y muéstrame el diff del workflow antes de escribirlo.
>
> Procesa un repositorio cada vez. No pases al siguiente hasta que confirme que el actual funciona.

La disciplina de "un repositorio cada vez, confirmar antes de seguir" importa cuando se despliega en 20 repositorios. Un error en una vinculación de IAM que detecta en el repositorio 2 es mucho más fácil de corregir que uno que no advierte hasta el repositorio 15.

---

## Lo que tiene ahora

Tras el despliegue completo:

- **Cero credenciales almacenadas** para los despliegues de Firebase: ni `FIREBASE_TOKEN` ni claves de cuenta de servicio en los secretos de GitHub
- **Aislamiento criptográfico** entre stg y prd, impuesto por el plano de control de GCP y no por código de workflow que cualquiera puede editar
- **Puertas de aprobación humana** en cada despliegue en producción, con un registro de auditoría con marca de tiempo
- **Un solo pool que mantener**, independientemente de cuántos repositorios y proyectos añada

El agente hizo el trabajo mecánico. Usted tomó las decisiones de seguridad. Ese es el reparto de tareas adecuado.

---

*PCI Oasis publica contenido de ingeniería para equipos que construyen y operan sistemas que cumplen con PCI. Los artículos reflejan decisiones de implementación reales, no marcos de cumplimiento teóricos.*
