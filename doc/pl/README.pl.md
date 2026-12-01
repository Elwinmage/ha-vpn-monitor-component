<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../custom_components/vpn_monitor/brand/dark_logo.png">
    <img src="../../custom_components/vpn_monitor/brand/logo.png" alt="VPN Monitor" width="420">
  </picture>
</p>

# VPN Monitor dla Home Assistant
> <a href="https://elwinmage.github.io/elwintech/pl/"><img src="https://raw.githubusercontent.com/Elwinmage/elwintech/main/assets/icones/ha-house-view-component.webp" height="24" align="absmiddle" alt="ElwinTech" /></a> Część [**ElwinTech**](https://elwinmage.github.io/elwintech/pl/) — cały dom w Home Assistant, z animowanym widokiem 3D: budynek, woda, akwarium, konserwacja i infrastruktura.

[![GH-release](https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/releases)
[![GH-last-commit](https://img.shields.io/github/last-commit/Elwinmage/ha-vpn-monitor-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component/commits/main)
[![tests](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/integration.yml?branch=main&style=flat-square&label=tests)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/integration.yml)
[![hassfest](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hassfest.yml?branch=main&style=flat-square&label=hassfest)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hassfest.yml)
[![HACS](https://img.shields.io/github/actions/workflow/status/Elwinmage/ha-vpn-monitor-component/hacs.yml?branch=main&style=flat-square&label=HACS)](https://github.com/Elwinmage/ha-vpn-monitor-component/actions/workflows/hacs.yml)
[![Marketplace Badge](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg?style=flat-square)](https://github.com/Elwinmage/ha-vpn-monitor-component)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

**Dostępne języki:**
[<img src="https://flagcdn.com/48x36/fr.png" width="24" height="18" alt="Français" />](../fr/README.fr.md)
[<img src="https://flagcdn.com/48x36/gb.png" width="24" height="18" alt="English" />](../../README.md)
[<img src="https://flagcdn.com/48x36/es.png" width="24" height="18" alt="Español" />](../es/README.es.md)
[<img src="https://flagcdn.com/48x36/de.png" width="24" height="18" alt="Deutsch" />](../de/README.de.md)
[<img src="https://flagcdn.com/48x36/pl.png" width="24" height="18" alt="Polski" />](README.pl.md)
[<img src="https://flagcdn.com/48x36/pt.png" width="24" height="18" alt="Português" />](../pt/README.pt.md)
[<img src="https://flagcdn.com/48x36/it.png" width="24" height="18" alt="Italiano" />](../it/README.it.md)
[<img src="https://flagcdn.com/48x36/nl.png" width="24" height="18" alt="Nederlands" />](../nl/README.nl.md)

Śledź peery swoich serwerów VPN w Home Assistant: kto jest połączony, od kiedy,
ile danych przesłał i z jakiego adresu publicznego. Jedna integracja, jedna
karta Lovelace, wiele technologii VPN.

<p align="center">
  <img src="../images/card.png" alt="Karta VPN Monitor: peery interfejsu WireGuard, dane demonstracyjne" width="548">
</p>

## Obsługiwane serwery

| Konektor | Czyta | Potrafi też |
| --- | --- | --- |
| **WireGuard**, przez [WGDashboard] | wszystkie peery, połączone i nie | włączyć i wyłączyć interfejs, zablokować i dopuścić peera, wyzerować jego liczniki, zmierzyć chwilową przepustowość |
| **OpenVPN**, interfejs zarządzania | połączonych klientów | rozłączyć klienta |
| **OpenVPN**, plik stanu | połączonych klientów | — |

Encje powstają tylko dla tego, co konektor naprawdę potrafi: plik stanu daje
czujniki i nic, co udawałoby sterowanie serwerem.

Dodaj po jednym wpisie na serwer: Home Assistant z jednym serwerem WireGuard i
dwoma serwerami OpenVPN ma trzy wpisy, a ta sama karta może pokazać każdy z nich.

## Wymagania

- Home Assistant 2026.9.0 lub nowszy
- Dla WireGuard: WGDashboard 4.x osiągalny z Home Assistant (domyślny port
  `10086`) oraz klucz API, utworzony w **Settings** → **API Keys**
- Dla OpenVPN przez interfejs zarządzania, w konfiguracji serwera:

  ```
  # związany z adresem, który osiąga Home Assistant, nigdy z 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  Plik zawiera hasło w pierwszym wierszu. Interfejs zarządzania pozwala
  sterować serwerem: trzymaj go w zaufanej sieci i ustaw to hasło.

- Dla OpenVPN przez plik stanu, w konfiguracji serwera:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  Plik musi być czytelny dla Home Assistant, więc oba działają na tej samej
  maszynie albo plik jest współdzielony. W przeciwnym razie użyj interfejsu
  zarządzania.

## Instalacja

Przez Marketplace Home Assistant (HACS): dodaj to repozytorium jako repozytorium
własne typu *Integracja*, pobierz **VPN Monitor**, zrestartuj Home Assistant i
dodaj integrację w **Ustawienia → Urządzenia oraz usługi**.

Ręcznie: skopiuj `custom_components/vpn_monitor` do katalogu `config` i
zrestartuj. W kopii rozwojowej zbuduj najpierw kartę poleceniem
`npm ci && npm run build` w `card/`; integracja sama ją udostępnia, nie trzeba
więc deklarować żadnego zasobu Lovelace.

## Konfiguracja

Kreator pyta, jaki to rodzaj serwera, a potem jak się z nim połączyć. Następnie
**Konfiguruj** oferuje to, co konektor obsługuje:

| Opcja | Domyślnie | Uwagi |
| --- | --- | --- |
| Monitorowane tunele | wszystkie znalezione | tylko WireGuard, który ma wiele interfejsów |
| Interwał odpytywania | 60 s | od 10 s do 3600 s |
| Chwilowa przepustowość | wyłączona | tylko WireGuard; WGDashboard mierzy ją przez sekundę, więc każde odpytanie trwa o sekundę dłużej na aktywny tunel |

Adres i dane logowania zmienisz później przez **Skonfiguruj ponownie**.

## Urządzenia i encje

Trzy poziomy urządzeń: serwer, jego tunele (interfejs WireGuard, instancja
OpenVPN) i ich peery.

| Poziom | Encje |
| --- | --- |
| Serwer | połączone peery, peery, tunele (diagnostyka), odśwież (konfiguracja) |
| Tunel | przełącznik tunelu, połączone peery, peery, odebrane, wysłane, pobieranie, wysyłanie, adres i port nasłuchu (diagnostyka) |
| Peer | połączony, połączony od, odebrane, wysłane, przełącznik dostępu, punkt końcowy i adres (diagnostyka), wyzerowanie liczników i rozłączenie (konfiguracja) |

Liczniki podawane są w GiB. Peer WireGuard jest uznawany za połączonego, gdy
jego ostatni handshake jest młodszy niż trzy minuty — tę zasadę stosuje
WGDashboard; klient OpenVPN jest połączony, dopóki figuruje w stanie.

Dwa szczegóły:

- Klient OpenVPN, który się rozłącza, **znika ze stanu**. Każdy raz widziany
  klient jest zachowywany i raportowany jako rozłączony, a urządzenia z
  poprzedniego uruchomienia są odczytywane przy starcie: lista przetrwa więc
  restart.
- **Wyzeruj liczniki** w WireGuard sprawia, że WGDashboard blokuje i ponownie
  dopuszcza peera, który łączy się zaraz potem. Przycisk jest domyślnie
  wyłączony.

## Karta

Dodaj kartę **VPN Monitor** z listy kart i wybierz urządzenie serwera. W YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # urządzenie serwera
title: VPN
tunnels: [wg0]               # wszystkie odpytywane tunele, gdy pominięte
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # publiczny punkt końcowy i adresy
show_controls: true          # przełączniki tunelu i dostępu
default_state: expanded      # expanded | collapsed
```

W nagłówku jest ikona odświeżania, która naciska przycisk odświeżania
integracji: serwer jest odpytywany natychmiast, a nie dopiero po upływie
interwału.

Kliknięcie nagłówka zwija kartę, kliknięcie peera otwiera jego encję. Karta
czyta dane z atrybutów `server`, `key`, `provider`, `tunnel` i `peer`, które
integracja umieszcza na każdej encji, więc nie zależy ani od identyfikatorów
encji, ani od języka interfejsu.

## Prywatność

WGDashboard zwraca cały wiersz każdego peera, wraz z kluczem prywatnym
WireGuard i kluczem współdzielonym. Klient usuwa oba zaraz po otrzymaniu
odpowiedzi: nie trafiają ani do stanów, ani do logów debugowania, ani do
diagnostyki. Diagnostyka ukrywa też dane logowania, identyfikatory i nazwy
peerów, publiczne punkty końcowe oraz notatki.

## Rozwój

```bash
pre-commit install            # hooki same instalują swoje zależności
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # buduje kartę i renderuje ją w DOM
python scripts/generate_brand.py   # ponowne wygenerowanie obrazów marki
```

Pokrycie testami musi pozostać na 100 %; raporty trafiają do `reports/`. Dodanie
kolejnej technologii VPN mieści się w jednym pliku w
`custom_components/vpn_monitor/providers/`: nadaj temu, co mówi serwer, kształt
modeli z `models.py`, zadeklaruj w capabilities, co potrafi, a encje, opcje i
karta pójdą za tym.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
