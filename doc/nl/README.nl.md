<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../custom_components/vpn_monitor/brand/dark_logo.png">
    <img src="../../custom_components/vpn_monitor/brand/logo.png" alt="VPN Monitor" width="420">
  </picture>
</p>

# VPN Monitor voor Home Assistant
> <a href="https://elwinmage.github.io/elwintech/nl/"><img src="https://raw.githubusercontent.com/Elwinmage/elwintech/main/assets/icones/ha-house-view-component.webp" height="24" align="absmiddle" alt="ElwinTech" /></a> Onderdeel van [**ElwinTech**](https://elwinmage.github.io/elwintech/nl/) — het hele huis in Home Assistant, met zijn geanimeerde 3D-weergave: gebouw, water, aquarium, onderhoud en infrastructuur.

[![GH-release](https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/releases)
[![GH-last-commit](https://img.shields.io/github/last-commit/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/commits/main)
[![tests](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/integration.yml?branch=main&style=flat-square&label=tests)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/integration.yml)
[![hassfest](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hassfest.yml?branch=main&style=flat-square&label=hassfest)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hassfest.yml)
[![HACS](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hacs.yml?branch=main&style=flat-square&label=HACS)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hacs.yml)
[![Marketplace Badge](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

**Beschikbare talen:**
[<img src="https://flagcdn.com/48x36/fr.png" width="24" height="18" alt="Français" />](../fr/README.fr.md)
[<img src="https://flagcdn.com/48x36/gb.png" width="24" height="18" alt="English" />](../../README.md)
[<img src="https://flagcdn.com/48x36/es.png" width="24" height="18" alt="Español" />](../es/README.es.md)
[<img src="https://flagcdn.com/48x36/de.png" width="24" height="18" alt="Deutsch" />](../de/README.de.md)
[<img src="https://flagcdn.com/48x36/pl.png" width="24" height="18" alt="Polski" />](../pl/README.pl.md)
[<img src="https://flagcdn.com/48x36/pt.png" width="24" height="18" alt="Português" />](../pt/README.pt.md)
[<img src="https://flagcdn.com/48x36/it.png" width="24" height="18" alt="Italiano" />](../it/README.it.md)
[<img src="https://flagcdn.com/48x36/nl.png" width="24" height="18" alt="Nederlands" />](README.nl.md)

Volg de peers van je VPN-servers in Home Assistant: wie verbonden is, sinds
wanneer, hoeveel data er is verplaatst en vanaf welk openbaar adres. Eén
integratie, één Lovelace-kaart, meerdere VPN-technieken.

<p align="center">
  <img src="../images/card.png" alt="De VPN Monitor-kaart: de peers van een WireGuard-interface, met demonstratiegegevens" width="548">
</p>

## Ondersteunde servers

| Connector | Leest | Kan ook |
| --- | --- | --- |
| **WireGuard**, via [WGDashboard] | alle peers, verbonden of niet | een interface starten en stoppen, een peer blokkeren en toestaan, zijn tellers op nul zetten, de momentane doorvoer meten |
| **OpenVPN**, management-interface | de verbonden clients | een client verbreken |
| **OpenVPN**, statusbestand | de verbonden clients | — |

Entiteiten ontstaan alleen voor wat een connector echt kan: een statusbestand
levert sensoren en niets dat doet alsof het de server aanstuurt.

Voeg één invoer per server toe: een Home Assistant met één WireGuard-server en
twee OpenVPN-servers heeft drie invoeren, en dezelfde kaart kan elk ervan tonen.

## Vereisten

- Home Assistant 2026.9.0 of nieuwer
- Voor WireGuard: WGDashboard 4.x bereikbaar vanuit Home Assistant
  (standaardpoort `10086`) en een API-sleutel, aangemaakt in **Settings** →
  **API Keys**
- Voor OpenVPN via de management-interface, in de serverconfiguratie:

  ```
  # gebonden aan het adres dat Home Assistant bereikt, nooit aan 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  Het bestand bevat het wachtwoord op de eerste regel. Via de
  management-interface is de server te besturen: houd die op het vertrouwde
  netwerk en stel dat wachtwoord in.

- Voor OpenVPN via het statusbestand, in de serverconfiguratie:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  Het bestand moet leesbaar zijn voor Home Assistant, dus beide draaien op
  dezelfde machine of het bestand is gedeeld. Gebruik anders de
  management-interface.

## Installatie

Via de Home Assistant Marketplace (HACS): voeg deze repository toe als
aangepaste repository van het type *Integratie*, download **VPN Monitor**,
herstart Home Assistant en voeg de integratie toe via **Instellingen →
Apparaten en diensten**.

Handmatig: kopieer `custom_components/vpn_monitor` naar je `config`-map en
herstart. Bouw in een ontwikkelcheckout eerst de kaart met
`npm ci && npm run build` in `card/`; de integratie levert die zelf uit, dus er
is geen Lovelace-resource om te declareren.

## Configuratie

De stroom vraagt om wat voor soort server het gaat en daarna hoe die bereikt
wordt. Daarna biedt **Configureren** wat de connector ondersteunt:

| Optie | Standaard | Opmerkingen |
| --- | --- | --- |
| Gevolgde tunnels | alle gevonden | alleen WireGuard, dat meerdere interfaces heeft |
| Opvraaginterval | 60 s | 10 s tot 3600 s |
| Momentane doorvoer | uit | alleen WireGuard; WGDashboard meet die over één seconde, dus elke opvraag duurt per actieve tunnel één seconde langer |

Adres en gegevens wijzig je later met **Opnieuw configureren**.

## Apparaten en entiteiten

Drie apparaatniveaus: de server, zijn tunnels (een WireGuard-interface, een
OpenVPN-instantie) en hun peers.

| Niveau | Entiteiten |
| --- | --- |
| Server | verbonden peers, peers, tunnels (diagnostiek), vernieuwen (configuratie) |
| Tunnel | tunnelschakelaar, verbonden peers, peers, ontvangen, verzonden, download, upload, adres en luisterpoort (diagnostiek) |
| Peer | verbonden, verbonden sinds, ontvangen, verzonden, toegangsschakelaar, eindpunt en adres (diagnostiek), tellers op nul zetten en verbreken (configuratie) |

De tellers staan in GiB. Een WireGuard-peer geldt als verbonden wanneer zijn
laatste handshake minder dan drie minuten oud is — de regel die WGDashboard
toepast; een OpenVPN-client geldt als verbonden zolang die in de status staat.

Twee details:

- Een OpenVPN-client die de verbinding verbreekt **verdwijnt uit de status**.
  Elke eenmaal geziene client blijft bewaard en wordt als niet verbonden
  gemeld, en de apparaten van een eerdere run worden bij het starten weer
  ingelezen: de lijst overleeft dus een herstart.
- **Tellers op nul zetten** laat WGDashboard de peer blokkeren en weer
  toestaan, waarna die zich direct opnieuw verbindt. De knop staat standaard
  uit.

## De kaart

Voeg de kaart **VPN Monitor** toe via de kaartkiezer en kies het apparaat van
een server. In YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # het server-apparaat
title: VPN
tunnels: [wg0]               # alle opgevraagde tunnels indien afwezig
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # openbaar eindpunt en adressen
show_controls: true          # tunnel- en toegangsschakelaars
default_state: expanded      # expanded | collapsed
```

De kop draagt een vernieuwknop die op de vernieuwknop van de integratie drukt:
de server wordt meteen opgevraagd in plaats van bij het volgende interval.

Een klik op de kop vouwt de kaart in; een klik op een peer opent zijn entiteit.
De kaart leest haar gegevens uit de attributen `server`, `key`, `provider`,
`tunnel` en `peer` die de integratie op elke entiteit zet, en hangt dus niet af
van entiteits-id's of van de taal van de interface.

## Privacy

WGDashboard geeft de volledige rij van elke peer terug, inclusief de
WireGuard-privésleutel en de preshared key. De client verwijdert beide zodra het
antwoord binnenkomt: ze bereiken de toestanden, de debuglogs en de diagnostiek
niet. De diagnostiek maskeert ook de inloggegevens, de kenmerken en namen van de
peers, de publieke eindpunten en de notities.

## Ontwikkeling

```bash
pre-commit install            # de hooks regelen hun eigen afhankelijkheden
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # bouwt de kaart en rendert die in een DOM
python scripts/generate_brand.py   # de merkafbeeldingen opnieuw genereren
```

De dekking moet op 100 % blijven; de rapporten komen in `reports/`. Een extra
VPN-techniek past in één bestand in
`custom_components/vpn_monitor/providers/`: geef wat de server meldt de vorm van
de modellen uit `models.py`, verklaar in de capabilities wat hij kan, en de
entiteiten, de opties en de kaart volgen.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
