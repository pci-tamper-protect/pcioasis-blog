---
title: "zkTLS: prueba criptográfica de que los datos web son reales"
slug: zktls-proof-of-provenance
date: 2026-05-09
category: cryptography
tags: [zktls, tls, zero-knowledge-proofs, mpc, reclaim-protocol, tlsnotary, compliance, identity, web3]
author: Kesten Broughton
---

# zkTLS: prueba criptográfica de que los datos web son reales

Se puede hacer una captura de pantalla de un extracto bancario. Se puede exportar un CSV desde el proveedor de nóminas. Se puede copiar texto de cualquier página HTTPS a la que se tenga acceso. Lo que no se podía hacer hasta hace poco era demostrar a un tercero que los datos proceden de donde se afirma sin entregarle también las credenciales, pasar por una pasarela de KYC centralizada o pedir la cooperación del servidor original.

zkTLS cambia eso. Permite que un usuario demuestre, con solidez criptográfica, que un dato concreto apareció en una respuesta HTTPS concreta, sin revelar nada más: ni la clave de sesión, ni la respuesta completa, ni las credenciales de inicio de sesión del usuario.

Este artículo explica qué es zkTLS, cómo funcionan las tres principales familias de protocolos, quién está desarrollando en este ámbito y por qué el enfoque es relevante para los casos de uso de cumplimiento normativo e identidad.

{{< figure src="zktls-flow-animation.gif" caption="Verificación de ingresos de extremo a extremo con zkTLS mediante Reclaim Protocol. Fase 1: el navegador obtiene la página de solicitud de alquiler. Fase 2: la sesión TLS se enruta a través del attestor de Reclaim hasta el servidor de nóminas de ADP. Fase 3: la prueba ZK se envía directamente a apartments.com; el salario nunca sale del navegador." >}}

---

## El problema de la procedencia en TLS

HTTPS proporciona confidencialidad e integridad entre un cliente y un servidor. No proporciona una *prueba exportable* de lo que dijo el servidor.

Cuando usted carga el saldo de su cuenta en `https://bank.com/account`, TLS garantiza que nadie en medio ha manipulado la respuesta. Pero, una vez que esa respuesta llega a su navegador, la prueba se desvanece. El MAC que autenticó cada registro se calculó con su clave de sesión, un secreto que usted comparte con el banco y con nadie más. Puede reenviar los bytes a un tercero, pero este no tiene forma de saber que usted no los ha inventado. El banco podría confirmar los datos de forma independiente, pero para ello tendría que crear y mantener una API solo con ese fin, algo que la mayoría de las instituciones no hará.

Esta brecha importa en una cantidad sorprendente de contextos:

- **Evaluación de riesgo financiero**: demostrar los ingresos o el historial de depósitos a un prestamista sin screen scraping (que exige entregar las credenciales de inicio de sesión)
- **Evidencias de cumplimiento**: demostrar que el portal de configuración de un proveedor mostraba un estado de control concreto en el momento de la auditoría
- **Identidad entre plataformas**: demostrar que se tiene una cuenta en la plataforma A al registrarse en la plataforma B, sin la cooperación OAuth de la plataforma A
- **Verificación de credenciales**: mostrar un estado de KYC, una licencia profesional o una certificación a partir de una fuente autorizada existente sin que esa fuente tenga que crear un endpoint de prueba dedicado

El problema de fondo es que TLS se diseñó para la seguridad del transporte, no para la atestación. zkTLS incorpora la atestación a la infraestructura TLS existente sin requerir ningún cambio en el servidor.

---

## Tres familias de protocolos

El sector ha convergido en tres enfoques distintos, cada uno con diferentes contrapartidas en cuanto a confianza, rendimiento y despliegue.

### Basado en proxy (Reclaim Protocol)

La arquitectura más sencilla. El usuario enruta su solicitud HTTPS a través de un attestor, un tercero de confianza parcial que actúa como proxy transparente. El attestor ve el tráfico TLS cifrado y firma conjuntamente un compromiso sobre la respuesta, y el usuario genera una prueba de conocimiento cero de que una subcadena concreta de la respuesta cumple cierto predicado (por ejemplo, "saldo ≥ US$10,000") sin revelar la respuesta completa ni la clave de sesión.

Reclaim Protocol implementa este enfoque. La seguridad económica proviene de un mercado descentralizado de attestors: los attestors depositan una garantía (stake) y un mecanismo honeypot crea incentivos adversariales para detectar atestaciones falsas. El usuario selecciona un attestor de este grupo mediante una subasta. Un attestor y un usuario confabulados pueden fabricar una prueba, pero el honeypot los atrapa si lo intentan.

**Contrapartidas**: más sencillo y rápido que los enfoques basados en MPC. Requiere confiar en que el attestor no se confabule con el usuario. Adecuado para casos de uso en los que la confabulación del attestor es económicamente irracional dado lo que tiene en juego.

{{< figure src="diagram-page1.png" caption="Visión general: el navegador del inquilino obtiene la solicitud de alquiler (①②), enruta una sesión TLS a través del attestor de Reclaim hasta el servidor de nóminas de ADP (③–⑥) y envía una prueba ZK de ingresos directamente a apartments.com (⑧⑨); la cifra del salario nunca sale del navegador." >}}

{{< figure src="diagram-page2.png" caption="Detalle 2: lo que ve el inquilino en la ventana modal de ADP. Estos datos en texto claro son visibles localmente en el navegador, pero viajan cifrados y nunca se envían al backend del sitio de alquiler." >}}

{{< figure src="diagram-page3.png" caption="Detalle 3: la vista del attestor. El attestor firma conjuntamente un compromiso sobre la respuesta TLS cifrada sin poder leer la cifra del salario. El mecanismo honeypot hace que la fabricación sea económicamente irracional." >}}

{{< figure src="diagram-page4.png" caption="Detalle 4: generación de la prueba ZK en el navegador. El circuito WASM descifra la respuesta localmente, comprueba el predicado sobre el salario y descarta el texto claro. Solo se envían los bytes de la prueba." >}}

### MPC-TLS (DECO, TLSNotary)

El enfoque académicamente riguroso. En lugar de enrutar el tráfico a través de un attestor, el cliente y un verificador ejecutan conjuntamente el handshake TLS mediante computación multipartita (MPC). El verificador deriva conjuntamente la clave MAC de TLS sin verla completa, de modo que ninguna de las partes puede falsificar lo que dijo el servidor.

**DECO** (Cornell Tech / IC3, ACM CCS 2020) es el artículo fundacional. Introduce el handshake de tres partes (3PH): el probador posee la clave TLS, pero el MAC se calcula conjuntamente con el verificador mediante 2PC. La participación del verificador en el cálculo del MAC es lo que hace que las respuestas del servidor sean infalsificables, incluso para el probador. DECO introduce también la apertura selectiva: pruebas ZK eficientes sobre subcadenas que aprovechan la estructura CBC-HMAC y requieren unas 3 invocaciones de AES en lugar de las 1024 de un enfoque ingenuo.

**TLSNotary** es la implementación en producción del enfoque MPC-TLS. El artículo de revisión de 2024 del equipo de vlayer (arXiv:2409.17670) es el tratamiento más completo, en cuanto a diagramas, de cómo funciona realmente el protocolo: los circuitos garbled se encargan del cálculo del MAC por 2PC, las extensiones OT lo mantienen eficiente y el protocolo DEAP (Dual Execution with Asymmetric Privacy) se ocupa de la fase de divulgación selectiva.

**Contrapartidas**: confianza minimizada; el verificador nunca tiene la clave de sesión, por lo que los ataques por confabulación son más difíciles. Pero la MPC es computacionalmente costosa. Las pruebas de rendimiento de DECO muestran un handshake de tres partes de 2.85 s sobre WAN más 3–13 s para la generación de la prueba ZK, antes de cualquier lógica de aplicación. El enfoque de proxy de Reclaim se completa en menos de un segundo.

### Basado en TEE

Un tercer enfoque utiliza entornos de ejecución de confianza (TEE: Intel SGX, AMD SEV) para atestiguar que un cliente TLS se ejecutó sin modificaciones dentro de un enclave de hardware. La atestación proviene de la raíz de confianza del fabricante del hardware y no de una MPC criptográfica. Es más rápido de implementar y a menudo más rápido en ejecución, pero hereda el modelo de amenazas de los TEE: las vulnerabilidades de hardware (Spectre, ataques de canal lateral contra SGX) pueden romper las garantías de atestación. No se trata en profundidad aquí: los enfoques de MPC y proxy tienen fundamentos criptográficos más sólidos.

---

## Implementaciones principales

### Reclaim Protocol

La pila zkTLS más desplegada en 2026. El whitepaper (v2.0, septiembre de 2025) describe un sistema en producción que gestiona atestaciones financieras reales. Reclaim publicó un tutorial práctico en Devconnect 2025 Buenos Aires y cuenta con un SDK para desarrolladores activo. La red descentralizada de attestors está operativa. El sistema de pruebas utiliza PLONK/Groth16 para la capa ZK.

La arquitectura de proxy se adapta bien a casos de uso de alto volumen en los que el supuesto de honestidad de los attestors está bien fundamentado económicamente, lo que abarca la mayoría de los casos de uso de fintech de consumo e identidad.

### TLSNotary + vlayer

TLSNotary es la implementación de referencia de MPC-TLS. vlayer es el principal desarrollador en producción que construye sobre ella: su demo GitHub Contribution Verifier (presentada en Devconnect 2025) muestra una atestación on-chain en vivo de un registro de contribución de GitHub mediante pruebas de TLSNotary. El exhaustivo artículo de revisión del equipo de vlayer es el mejor documento individual para entender qué hace realmente el protocolo a nivel de circuito.

### Brave DiStefano

El enfoque de Brave Research (diciembre de 2024) aborda el problema desde el lado del navegador. DiStefano (Designated-Commitment TLS / DCTLS) amplía el handshake TLS para que los compromisos sobre los datos de la sesión se generen en el propio navegador para un verificador designado. Esto evita la necesidad de cualquier SDK o proxy: la capacidad de prueba está integrada en el propio navegador. Está en una fase temprana, pero es el único enfoque orientado a un zkTLS nativo del navegador sin un cliente independiente.

### Primus Labs

Se centra en la capa de eficiencia criptográfica, concretamente en Ferret OT (Oblivious Transfer, transferencia inconsciente) y QuickSilver para la generación de pruebas ZK, que son relevantes para que MPC-TLS sea lo bastante rápido para su uso real. Se presentó en zkTLS Day 2025.

---

## El panorama competitivo

La conferencia zkTLS Day en Devconnect 2025 (Buenos Aires, 19 de noviembre) reunió por primera vez, como un sector coordinado, a los cuatro principales equipos de protocolos: vlayer, Primus Labs, Reclaim y TLSNotary. La tensión clave en este ámbito es el equilibrio entre proxy y MPC: Reclaim optimiza el rendimiento y la sencillez de despliegue; TLSNotary optimiza la solidez criptográfica.

Ambos enfoques resuelven el mismo problema del usuario. El panorama de Shoal Research (marzo de 2025) describe con claridad el abanico de casos de uso: Nike verificando la participación en un maratón a partir de una aplicación de running, Uber Eats verificando el historial de compras en una plataforma de restaurantes para ofrecer incentivos entre aplicaciones. El valor es siempre el mismo: un usuario demuestra algo sobre sus datos de Web2 a una parte que confía en ellos en Web3 (o Web2), sin que esa parte necesite una relación de API con la fuente de datos original.

Un artículo de 2025 (Singh et al.) ofrece el tratamiento formal de la seguridad: si un adversario puede falsificar pruebas zkTLS, debe romper la seguridad de la PRF de TLS, la solidez del SNARK o la clave de firma del notario. Los tres supuestos de dificultad son independientes, por lo que la falsificación exige romper varios fundamentos criptográficos a la vez.

---

## Frontera de la investigación: del contenido de los datos a la identidad del certificado

El sector está pasando de demostrar *lo que dijo un servidor* a demostrar *quién es el servidor*. El artículo zk-X509 (Tokamak Network, marzo de 2026, arXiv:2603.25190) propone pruebas de conocimiento cero sobre la PKI X.509 existente (4000 millones de certificados activos en todo el mundo) para una identidad on-chain descentralizada sin KYC centralizado, escáneres NFC ni nueva infraestructura de DID.

Es una extensión natural: si zkTLS demuestra el contenido de una respuesta, zk-X509 demuestra la identidad del servidor que la produjo. Combinar ambos permite afirmaciones demostrables de extremo a extremo: "el servidor `bank.com` (verificado mediante la cadena de confianza desde una CA raíz) devolvió estos datos concretos en este momento, y el siguiente predicado sobre esos datos es verdadero".

---

## Por qué es importante para el trabajo de cumplimiento

Para los equipos que trabajan en entornos con fuertes exigencias de cumplimiento, zkTLS abre algunas posibilidades prácticas que hoy son costosas o imposibles:

**Evidencias de auditoría sin conceder acceso**: un proveedor puede demostrar que su portal de cumplimiento mostraba un estado de control concreto en un momento concreto sin conceder al auditor acceso directo al portal. La prueba se genera durante el periodo de auditoría y se adjunta al paquete de evidencias.

**Supervisión automatizada de controles**: un sistema de supervisión puede generar pruebas zkTLS continuas de que el endpoint de configuración de un servicio de terceros devuelve los valores esperados, lo que crea un registro de auditoría verificable criptográficamente sin que el proveedor tenga que crear una API de atestación dedicada.

**Riesgo de terceros sin compartir datos**: una parte que confía puede verificar que una contraparte posee determinadas credenciales (SOC 2, estado de certificación PCI, cobertura de seguros) a partir de la interfaz web de la fuente autorizada, sin que la contraparte tenga que exportar ni compartir el documento subyacente.

Ninguna de estas posibilidades está hoy lista para producción como solución llave en mano, pero el SDK de Reclaim se acerca para los casos sencillos de contenido de datos, y los fundamentos criptográficos son sólidos.

---

## Resumen

| | Proxy (Reclaim) | MPC-TLS (DECO/TLSNotary) | TEE |
|---|---|---|---|
| **Modelo de confianza** | Garantía económica del attestor | MPC criptográfica | Fabricante del hardware |
| **Rendimiento** | Rápido (<1 s) | Más lento (3–15 s o más) | Rápido |
| **Resistencia a la falsificación** | Económica | Criptográfica | Hardware + criptografía |
| **Despliegue** | SDK, operativo | SDK, operativo | Depende de la implementación |
| **Ideal para** | Fintech de consumo, identidad | Alto valor, confianza minimizada | Contextos de hardware específicos |

El problema de la procedencia en TLS existe desde que HTTPS se convirtió en el transporte por defecto para todo. zkTLS es el primer intento serio de resolverlo sin requerir cambios en el lado del servidor. El enfoque de proxy se puede desplegar ya; el enfoque de MPC se acerca a un rendimiento desplegable. El sector avanza rápido: las pruebas formales de seguridad son sólidas y las implementaciones se están poniendo al día.

---

*Fuentes: Reclaim Protocol Whitepaper v2.0 (2025); DECO — Fan Zhang et al., ACM CCS 2020 (arXiv:1909.00938); TLSNotary Review — Kalka & Kirejczyk, vlayer Labs (arXiv:2409.17670); zkTLS Day, Devconnect 2025; Shoal Research zkTLS Overview (marzo de 2025); DiStefano Protocol, Brave Research (diciembre de 2024); zk-X509 — Bak, Tokamak Network (arXiv:2603.25190, marzo de 2026); Singh et al., zkTLS formal security (diciembre de 2025).*
