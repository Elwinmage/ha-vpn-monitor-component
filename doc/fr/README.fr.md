<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../custom_components/vpn_monitor/brand/dark_logo.png">
    <img src="../../custom_components/vpn_monitor/brand/logo.png" alt="VPN Monitor" width="420">
  </picture>
</p>

# VPN Monitor pour Home Assistant
> <a href="https://elwinmage.github.io/elwintech/"><img src="https://raw.githubusercontent.com/Elwinmage/elwintech/main/assets/icones/ha-house-view-component.webp" height="24" align="absmiddle" alt="ElwinTech" /></a> Fait partie d'[**ElwinTech**](https://elwinmage.github.io/elwintech/) — toute la maison dans Home Assistant, avec sa vue 3D animée : bâtiment, eau, aquarium, entretien et infrastructure.

[![GH-release](https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/releases)
[![GH-last-commit](https://img.shields.io/github/last-commit/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/commits/main)
[![tests](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/integration.yml?branch=main&style=flat-square&label=tests)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/integration.yml)
[![hassfest](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hassfest.yml?branch=main&style=flat-square&label=hassfest)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hassfest.yml)
[![HACS](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hacs.yml?branch=main&style=flat-square&label=HACS)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hacs.yml)
[![Marketplace Badge](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

**Langues disponibles :**
[<img src="https://flagcdn.com/48x36/fr.png" width="24" height="18" alt="Français" />](README.fr.md)
[<img src="https://flagcdn.com/48x36/gb.png" width="24" height="18" alt="English" />](../../README.md)
[<img src="https://flagcdn.com/48x36/es.png" width="24" height="18" alt="Español" />](../es/README.es.md)
[<img src="https://flagcdn.com/48x36/de.png" width="24" height="18" alt="Deutsch" />](../de/README.de.md)
[<img src="https://flagcdn.com/48x36/pl.png" width="24" height="18" alt="Polski" />](../pl/README.pl.md)
[<img src="https://flagcdn.com/48x36/pt.png" width="24" height="18" alt="Português" />](../pt/README.pt.md)
[<img src="https://flagcdn.com/48x36/it.png" width="24" height="18" alt="Italiano" />](../it/README.it.md)
[<img src="https://flagcdn.com/48x36/nl.png" width="24" height="18" alt="Nederlands" />](../nl/README.nl.md)

Suivez les pairs de vos serveurs VPN dans Home Assistant : qui est connecté,
depuis quand, quel volume de données a transité et depuis quelle adresse
publique. Une intégration, une carte Lovelace, plusieurs technologies de VPN.

<p align="center">
  <img src="../images/card_fr.png" alt="La carte VPN Monitor : les pairs d'une interface WireGuard, avec des données de démonstration" width="548">
</p>

## Serveurs pris en charge

| Connecteur | Lit | Peut aussi |
| --- | --- | --- |
| **WireGuard**, via [WGDashboard] | tous les pairs, connectés ou non | démarrer et arrêter une interface, restreindre et autoriser un pair, remettre ses compteurs à zéro, mesurer le débit instantané |
| **OpenVPN**, interface de management | les clients connectés | déconnecter un client |
| **OpenVPN**, fichier de statut | les clients connectés | — |

Les entités ne sont créées que pour ce que le connecteur sait réellement faire :
un fichier de statut donne des capteurs, et rien qui prétende agir sur le
serveur.

Ajoutez une entrée par serveur : un Home Assistant avec un serveur WireGuard et
deux serveurs OpenVPN compte trois entrées, et une même carte peut afficher
n'importe lequel.

## Prérequis

- Home Assistant 2026.9.0 ou plus récent
- Pour WireGuard : WGDashboard 4.x joignable depuis Home Assistant (port `10086`
  par défaut) et une clé d'API, créée dans **Settings** → **API Keys**
- Pour OpenVPN par l'interface de management, dans la configuration du serveur :

  ```
  # liée à l'adresse que Home Assistant joint, jamais à 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  Le fichier contient le mot de passe sur sa première ligne. L'interface de
  management permet de piloter le serveur : gardez-la sur le réseau de confiance
  et définissez ce mot de passe.

- Pour OpenVPN par le fichier de statut, dans la configuration du serveur :

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  Le fichier doit être lisible par Home Assistant, donc les deux tournent sur la
  même machine ou le fichier est partagé. Sinon, utilisez l'interface de
  management.

## Installation

Par le Marketplace de Home Assistant (HACS) : ajoutez ce dépôt en dépôt
personnalisé de type *Intégration*, téléchargez **VPN Monitor**, redémarrez Home
Assistant, puis ajoutez l'intégration depuis **Paramètres → Appareils et
services**.

À la main : copiez `custom_components/vpn_monitor` dans votre dossier `config`
et redémarrez. Sur un clone de développement, construisez d'abord la carte avec
`npm ci && npm run build` dans `card/` ; l'intégration la sert elle-même, il n'y
a donc aucune ressource Lovelace à déclarer.

## Configuration

Le flux demande de quel type de serveur il s'agit, puis comment le joindre.
Ensuite, **Configurer** propose ce que le connecteur prend en charge :

| Option | Défaut | Remarques |
| --- | --- | --- |
| Tunnels surveillés | tous ceux trouvés | WireGuard seulement, qui a plusieurs interfaces |
| Intervalle d'interrogation | 60 s | de 10 s à 3600 s |
| Débit instantané | désactivé | WireGuard seulement ; WGDashboard le mesure sur une seconde, chaque interrogation prend donc une seconde de plus par tunnel démarré |

L'adresse et les identifiants se changent ensuite par **Reconfigurer**.

## Appareils et entités

Trois niveaux d'appareils : le serveur, ses tunnels (une interface WireGuard,
une instance OpenVPN) et leurs pairs.

| Niveau | Entités |
| --- | --- |
| Serveur | pairs connectés, pairs, tunnels (diagnostic), actualiser (configuration) |
| Tunnel | interrupteur de tunnel, pairs connectés, pairs, reçu, émis, descendant, montant, adresse et port d'écoute (diagnostic) |
| Pair | connecté, connecté depuis, reçu, émis, interrupteur d'accès, point de terminaison et adresse (diagnostic), remise à zéro des compteurs et déconnexion (configuration) |

Les compteurs sont exprimés en GiB. Un pair WireGuard est considéré connecté
quand son dernier handshake a moins de trois minutes, la règle qu'applique
WGDashboard lui-même ; un client OpenVPN l'est tant qu'il figure dans le statut.

Deux détails à connaître :

- Un client OpenVPN qui se déconnecte **disparaît du statut**. Tout client vu
  une fois est conservé et rapporté comme déconnecté, et les appareils d'une
  exécution précédente sont relus au démarrage : la liste survit donc à un
  redémarrage.
- **Remettre les compteurs à zéro**, sur WireGuard, amène WGDashboard à
  restreindre puis réautoriser le pair : celui-ci se reconnecte juste après. Le
  bouton est désactivé par défaut.

## La carte

Ajoutez la carte **VPN Monitor** depuis le sélecteur de cartes et choisissez
l'appareil d'un serveur. En YAML :

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # l'appareil du serveur
title: VPN
tunnels: [wg0]               # tous les tunnels interrogés si absent
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # point de terminaison public et adresses
show_controls: true          # interrupteurs de tunnel et d'accès
default_state: expanded      # expanded | collapsed
```

L'en-tête porte une icône d'actualisation qui presse le bouton d'actualisation
de l'intégration : le serveur est interrogé tout de suite au lieu d'attendre
l'intervalle.

Un clic sur l'en-tête replie la carte ; un clic sur un pair ouvre sa fiche
d'entité. La carte lit ses données dans les attributs `server`, `key`,
`provider`, `tunnel` et `peer` que l'intégration pose sur chaque entité : elle
ne dépend donc ni des identifiants d'entités ni de la langue de l'interface.

## Confidentialité

WGDashboard renvoie la ligne complète de chaque pair, clé privée WireGuard et
clé pré-partagée incluses. Le client les supprime dès l'arrivée de la réponse :
elles n'atteignent ni les états, ni les journaux de debug, ni les diagnostics.
Les diagnostics masquent aussi les identifiants de connexion, les identifiants
et noms des pairs, les points de terminaison publics et les notes.

## Développement

```bash
pre-commit install            # les hooks gèrent leurs propres dépendances
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # construit la carte, puis la rend dans un DOM
python scripts/generate_brand.py   # régénère les images de marque
```

La couverture doit rester à 100 % ; ses rapports sont écrits dans `reports/`.
Ajouter une technologie de VPN tient en un fichier dans
`custom_components/vpn_monitor/providers/` : mettre ce que dit le serveur à la
forme des modèles de `models.py`, déclarer ce qu'il sait faire dans ses
capacités, et les entités, les options et la carte suivent.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
