<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../custom_components/vpn_monitor/brand/dark_logo.png">
    <img src="../../custom_components/vpn_monitor/brand/logo.png" alt="VPN Monitor" width="420">
  </picture>
</p>

# VPN Monitor für Home Assistant
> <a href="https://elwinmage.github.io/elwintech/de/"><img src="https://raw.githubusercontent.com/Elwinmage/elwintech/main/assets/icones/ha-house-view-component.webp" height="24" align="absmiddle" alt="ElwinTech" /></a> Teil von [**ElwinTech**](https://elwinmage.github.io/elwintech/de/) — das ganze Haus in Home Assistant, mit seiner animierten 3D-Ansicht: Gebäude, Wasser, Aquarium, Wartung und Infrastruktur.

[![GH-release](https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/releases)
[![GH-last-commit](https://img.shields.io/github/last-commit/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/commits/main)
[![tests](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/integration.yml?branch=main&style=flat-square&label=tests)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/integration.yml)
[![hassfest](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hassfest.yml?branch=main&style=flat-square&label=hassfest)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hassfest.yml)
[![HACS](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hacs.yml?branch=main&style=flat-square&label=HACS)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hacs.yml)
[![Marketplace Badge](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

**Verfügbare Sprachen:**
[<img src="https://flagcdn.com/48x36/fr.png" width="24" height="18" alt="Français" />](../fr/README.fr.md)
[<img src="https://flagcdn.com/48x36/gb.png" width="24" height="18" alt="English" />](../../README.md)
[<img src="https://flagcdn.com/48x36/es.png" width="24" height="18" alt="Español" />](../es/README.es.md)
[<img src="https://flagcdn.com/48x36/de.png" width="24" height="18" alt="Deutsch" />](README.de.md)
[<img src="https://flagcdn.com/48x36/pl.png" width="24" height="18" alt="Polski" />](../pl/README.pl.md)
[<img src="https://flagcdn.com/48x36/pt.png" width="24" height="18" alt="Português" />](../pt/README.pt.md)
[<img src="https://flagcdn.com/48x36/it.png" width="24" height="18" alt="Italiano" />](../it/README.it.md)
[<img src="https://flagcdn.com/48x36/nl.png" width="24" height="18" alt="Nederlands" />](../nl/README.nl.md)

Verfolgen Sie die Peers Ihrer VPN-Server in Home Assistant: wer verbunden ist,
seit wann, wie viele Daten übertragen wurden und von welcher öffentlichen
Adresse. Eine Integration, eine Lovelace-Karte, mehrere VPN-Technologien.

<p align="center">
  <img src="../images/card.png" alt="Die VPN-Monitor-Karte: die Peers einer WireGuard-Schnittstelle, mit Demonstrationsdaten" width="548">
</p>

## Unterstützte Server

| Konnektor | Liest | Kann außerdem |
| --- | --- | --- |
| **WireGuard**, über [WGDashboard] | alle Peers, verbunden oder nicht | eine Schnittstelle starten und stoppen, einen Peer sperren und freigeben, seine Zähler zurücksetzen, den momentanen Durchsatz messen |
| **OpenVPN**, Management-Schnittstelle | die verbundenen Clients | einen Client trennen |
| **OpenVPN**, Statusdatei | die verbundenen Clients | — |

Entitäten entstehen nur für das, was ein Konnektor wirklich kann: eine
Statusdatei liefert Sensoren und nichts, was vorgibt, den Server zu steuern.

Legen Sie einen Eintrag pro Server an: ein Home Assistant mit einem
WireGuard-Server und zwei OpenVPN-Servern hat drei Einträge, und eine Karte kann
jeden davon zeigen.

## Voraussetzungen

- Home Assistant 2026.9.0 oder neuer
- Für WireGuard: WGDashboard 4.x, von Home Assistant erreichbar (Standardport
  `10086`), und ein API-Schlüssel, erstellt unter **Settings** → **API Keys**
- Für OpenVPN über die Management-Schnittstelle, in der Serverkonfiguration:

  ```
  # an die Adresse gebunden, die Home Assistant erreicht, niemals an 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  Die Datei enthält das Passwort in der ersten Zeile. Über die
  Management-Schnittstelle lässt sich der Server steuern: Halten Sie sie im
  vertrauenswürdigen Netz und setzen Sie dieses Passwort.

- Für OpenVPN über die Statusdatei, in der Serverkonfiguration:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  Die Datei muss für Home Assistant lesbar sein, beide laufen also auf derselben
  Maschine oder die Datei ist freigegeben. Andernfalls nehmen Sie die
  Management-Schnittstelle.

## Installation

Über den Home Assistant Marketplace (HACS): dieses Repository als
benutzerdefiniertes Repository vom Typ *Integration* hinzufügen, **VPN Monitor**
herunterladen, Home Assistant neu starten und die Integration unter
**Einstellungen → Geräte & Dienste** hinzufügen.

Manuell: `custom_components/vpn_monitor` in den Ordner `config` kopieren und neu
starten. In einem Entwicklungs-Checkout zuerst die Karte mit
`npm ci && npm run build` in `card/` bauen; die Integration liefert sie selbst
aus, es ist also keine Lovelace-Ressource zu deklarieren.

## Konfiguration

Der Dialog fragt, um welche Art von Server es sich handelt, und dann, wie er
erreicht wird. Danach bietet **Konfigurieren**, was der Konnektor unterstützt:

| Option | Standard | Hinweise |
| --- | --- | --- |
| Überwachte Tunnel | alle gefundenen | nur WireGuard, das mehrere Schnittstellen hat |
| Abfrageintervall | 60 s | 10 s bis 3600 s |
| Momentaner Durchsatz | aus | nur WireGuard; WGDashboard misst ihn über eine Sekunde, jede Abfrage dauert daher pro laufendem Tunnel eine Sekunde länger |

Adresse und Zugangsdaten lassen sich später über **Neu konfigurieren** ändern.

## Geräte und Entitäten

Drei Geräteebenen: der Server, seine Tunnel (eine WireGuard-Schnittstelle, eine
OpenVPN-Instanz) und deren Peers.

| Ebene | Entitäten |
| --- | --- |
| Server | verbundene Peers, Peers, Tunnel (Diagnose), Aktualisieren (Konfiguration) |
| Tunnel | Tunnel-Schalter, verbundene Peers, Peers, empfangen, gesendet, Download, Upload, Adresse und Listen-Port (Diagnose) |
| Peer | verbunden, verbunden seit, empfangen, gesendet, Zugangs-Schalter, Endpunkt und Adresse (Diagnose), Zähler zurücksetzen und Trennen (Konfiguration) |

Die Zähler werden in GiB angegeben. Ein WireGuard-Peer gilt als verbunden, wenn
sein letzter Handshake weniger als drei Minuten alt ist — dieselbe Regel, die
WGDashboard anwendet; ein OpenVPN-Client gilt als verbunden, solange er im
Status steht.

Zwei Details:

- Ein OpenVPN-Client, der sich trennt, **verschwindet aus dem Status**. Jeder
  einmal gesehene Client bleibt erhalten und wird als getrennt gemeldet, und die
  Geräte eines früheren Laufs werden beim Start wieder eingelesen: die Liste
  übersteht also einen Neustart.
- **Zähler zurücksetzen** lässt WGDashboard den Peer sperren und wieder
  freigeben, er verbindet sich also unmittelbar danach neu. Die Schaltfläche ist
  standardmäßig deaktiviert.

## Die Karte

Fügen Sie die Karte **VPN Monitor** aus der Kartenauswahl hinzu und wählen Sie
das Gerät eines Servers. In YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # das Server-Gerät
title: VPN
tunnels: [wg0]               # alle abgefragten Tunnel, wenn weggelassen
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # öffentlicher Endpunkt und Adressen
show_controls: true          # Tunnel- und Zugangs-Schalter
default_state: expanded      # expanded | collapsed
```

In der Kopfzeile sitzt eine Aktualisieren-Schaltfläche, die die entsprechende
Schaltfläche der Integration drückt: der Server wird sofort abgefragt statt erst
beim nächsten Intervall.

Ein Klick auf die Kopfzeile klappt die Karte ein, ein Klick auf einen Peer
öffnet dessen Entität. Die Karte liest ihre Daten aus den Attributen `server`,
`key`, `provider`, `tunnel` und `peer`, die die Integration an jede Entität
hängt; sie hängt damit weder von Entitäts-IDs noch von der Sprache der
Oberfläche ab.

## Datenschutz

WGDashboard liefert den gesamten Peer-Datensatz zurück, einschließlich des
privaten WireGuard-Schlüssels und des Preshared Keys. Der Client entfernt beide
sofort beim Eintreffen der Antwort: sie erreichen weder die Zustände noch die
Debug-Protokolle noch die Diagnose. Die Diagnose maskiert außerdem die
Zugangsdaten, die Kennungen und Namen der Peers, die öffentlichen Endpunkte und
die Notizen.

## Entwicklung

```bash
pre-commit install            # die Hooks bringen ihre Abhängigkeiten selbst mit
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # baut die Karte und rendert sie in einem DOM
python scripts/generate_brand.py   # Markenbilder neu erzeugen
```

Die Testabdeckung muss bei 100 % bleiben; die Berichte landen in `reports/`.
Eine weitere VPN-Technologie bedeutet eine Datei in
`custom_components/vpn_monitor/providers/`: bringen Sie das, was der Server
meldet, in die Form der Modelle aus `models.py`, erklären Sie in den
Capabilities, was er kann, und Entitäten, Optionen und Karte folgen.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
