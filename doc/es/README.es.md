# VPN Monitor para Home Assistant

[![hacs][hacs-badge]][hacs]
[![release][release-badge]][release]

Siga los pares de sus servidores VPN en Home Assistant: quién está conectado,
desde cuándo, cuántos datos ha movido y desde qué dirección pública. Una
integración, una tarjeta Lovelace, varias tecnologías de VPN.

[🇬🇧 English](../../README.md) · [🇫🇷 Français](../fr/README.fr.md) ·
[🇩🇪 Deutsch](../de/README.de.md) · 🇪🇸 Español · [🇮🇹 Italiano](../it/README.it.md) ·
[🇳🇱 Nederlands](../nl/README.nl.md) · [🇵🇱 Polski](../pl/README.pl.md) ·
[🇵🇹 Português](../pt/README.pt.md)

## Servidores admitidos

| Conector | Lee | También puede |
| --- | --- | --- |
| **WireGuard**, mediante [WGDashboard] | todos los pares, conectados o no | iniciar y detener una interfaz, bloquear y permitir un par, poner sus contadores a cero, medir el caudal instantáneo |
| **OpenVPN**, interfaz de gestión | los clientes conectados | desconectar un cliente |
| **OpenVPN**, archivo de estado | los clientes conectados | — |

Las entidades se crean solo para lo que el conector sabe hacer de verdad: un
archivo de estado da sensores y nada que pretenda actuar sobre el servidor.

Añada una entrada por servidor: un Home Assistant con un servidor WireGuard y
dos servidores OpenVPN tiene tres entradas, y una misma tarjeta puede mostrar
cualquiera de ellos.

## Requisitos

- Home Assistant 2026.9.0 o posterior
- Para WireGuard: WGDashboard 4.x accesible desde Home Assistant (puerto `10086`
  por defecto) y una clave de API, creada en **Settings** → **API Keys**
- Para OpenVPN mediante la interfaz de gestión, en la configuración del servidor:

  ```
  # ligada a la dirección que alcanza Home Assistant, nunca a 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  El archivo contiene la contraseña en su primera línea. La interfaz de gestión
  permite controlar el servidor: manténgala en la red de confianza y defina esa
  contraseña.

- Para OpenVPN mediante el archivo de estado, en la configuración del servidor:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  El archivo debe ser legible por Home Assistant, así que ambos se ejecutan en
  la misma máquina o el archivo está compartido. En caso contrario, use la
  interfaz de gestión.

## Instalación

Por el Marketplace de Home Assistant (HACS): añada este repositorio como
repositorio personalizado de tipo *Integración*, descargue **VPN Monitor**,
reinicie Home Assistant y añada la integración desde **Ajustes → Dispositivos y
servicios**.

A mano: copie `custom_components/vpn_monitor` en su carpeta `config` y reinicie.
En un clon de desarrollo, construya primero la tarjeta con
`npm ci && npm run build` en `card/`; la integración la sirve ella misma, así
que no hay ningún recurso Lovelace que declarar.

## Configuración

El flujo pregunta de qué tipo de servidor se trata y luego cómo llegar a él.
Después, **Configurar** ofrece lo que el conector admite:

| Opción | Por defecto | Notas |
| --- | --- | --- |
| Túneles supervisados | todos los encontrados | solo WireGuard, que tiene varias interfaces |
| Intervalo de consulta | 60 s | de 10 s a 3600 s |
| Caudal instantáneo | desactivado | solo WireGuard; WGDashboard lo mide durante un segundo, por lo que cada consulta tarda un segundo más por túnel activo |

La dirección y las credenciales se cambian luego con **Reconfigurar**.

## Dispositivos y entidades

Tres niveles de dispositivos: el servidor, sus túneles (una interfaz WireGuard,
una instancia OpenVPN) y sus pares.

| Nivel | Entidades |
| --- | --- |
| Servidor | pares conectados, pares, túneles (diagnóstico), actualizar (configuración) |
| Túnel | interruptor de túnel, pares conectados, pares, recibido, enviado, descarga, subida, dirección y puerto de escucha (diagnóstico) |
| Par | conectado, conectado desde, recibido, enviado, interruptor de acceso, punto final y dirección (diagnóstico), poner contadores a cero y desconectar (configuración) |

Los contadores se expresan en GiB. Un par WireGuard se considera conectado
cuando su último handshake tiene menos de tres minutos, la regla que aplica
WGDashboard; un cliente OpenVPN lo está mientras figura en el estado.

Dos detalles:

- Un cliente OpenVPN que se desconecta **desaparece del estado**. Todo cliente
  visto una vez se conserva y se informa como desconectado, y los dispositivos
  de una ejecución anterior se releen al arrancar: la lista sobrevive a un
  reinicio.
- **Poner contadores a cero**, en WireGuard, hace que WGDashboard bloquee y
  vuelva a permitir el par, que se reconecta justo después. El botón está
  desactivado por defecto.

## La tarjeta

Añada la tarjeta **VPN Monitor** desde el selector de tarjetas y elija el
dispositivo de un servidor. En YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # el dispositivo del servidor
title: VPN
tunnels: [wg0]               # todos los túneles consultados si se omite
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # punto final público y direcciones
show_controls: true          # interruptores de túnel y de acceso
default_state: expanded      # expanded | collapsed
```

El encabezado lleva un icono de actualización que pulsa el botón de
actualización de la integración: el servidor se consulta de inmediato en lugar
de esperar al intervalo.

Un clic en el encabezado repliega la tarjeta; un clic en un par abre su entidad.
La tarjeta lee sus datos de los atributos `server`, `key`, `provider`, `tunnel`
y `peer` que la integración pone en cada entidad, así que no depende de los
identificadores de entidad ni del idioma de la interfaz.

## Privacidad

WGDashboard devuelve la fila completa de cada par, incluidas la clave privada
WireGuard y la clave precompartida. El cliente las elimina en cuanto llega la
respuesta: no llegan ni a los estados, ni a los registros de depuración, ni a
los diagnósticos. Los diagnósticos también ocultan las credenciales, los
identificadores y nombres de los pares, los puntos finales públicos y las notas.

## Desarrollo

```bash
pre-commit install            # los hooks gestionan sus propias dependencias
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # construye la tarjeta y la renderiza en un DOM
python scripts/generate_brand.py   # regenera las imágenes de marca
```

La cobertura debe mantenerse al 100 %; sus informes se escriben en `reports/`.
Añadir una tecnología de VPN cabe en un archivo dentro de
`custom_components/vpn_monitor/providers/`: dar a lo que dice el servidor la
forma de los modelos de `models.py`, declarar lo que sabe hacer en sus
capacidades, y las entidades, las opciones y la tarjeta siguen.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
[hacs]: https://github.com/hacs/integration
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[release]: https://github.com/Elwinmage/ha-vpn-monitor-component/releases
[release-badge]: https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component
