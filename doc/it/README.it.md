# VPN Monitor per Home Assistant

[![hacs][hacs-badge]][hacs]
[![release][release-badge]][release]

Segui i peer dei tuoi server VPN in Home Assistant: chi è connesso, da quando,
quanti dati ha scambiato e da quale indirizzo pubblico. Un'integrazione, una
card Lovelace, più tecnologie di VPN.

[🇬🇧 English](../../README.md) · [🇫🇷 Français](../fr/README.fr.md) ·
[🇩🇪 Deutsch](../de/README.de.md) · [🇪🇸 Español](../es/README.es.md) · 🇮🇹 Italiano ·
[🇳🇱 Nederlands](../nl/README.nl.md) · [🇵🇱 Polski](../pl/README.pl.md) ·
[🇵🇹 Português](../pt/README.pt.md)

## Server supportati

| Connettore | Legge | Può anche |
| --- | --- | --- |
| **WireGuard**, tramite [WGDashboard] | tutti i peer, connessi o no | avviare e arrestare un'interfaccia, bloccare e riabilitare un peer, azzerare i suoi contatori, misurare la velocità istantanea |
| **OpenVPN**, interfaccia di management | i client connessi | disconnettere un client |
| **OpenVPN**, file di stato | i client connessi | — |

Le entità nascono solo per ciò che il connettore sa davvero fare: un file di
stato dà sensori e nulla che finga di agire sul server.

Aggiungi una voce per server: un Home Assistant con un server WireGuard e due
server OpenVPN ha tre voci, e una stessa card può mostrarne uno qualsiasi.

## Prerequisiti

- Home Assistant 2026.9.0 o successivo
- Per WireGuard: WGDashboard 4.x raggiungibile da Home Assistant (porta `10086`
  predefinita) e una chiave API, creata in **Settings** → **API Keys**
- Per OpenVPN tramite l'interfaccia di management, nella configurazione del server:

  ```
  # legata all'indirizzo che Home Assistant raggiunge, mai a 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  Il file contiene la password sulla prima riga. L'interfaccia di management
  permette di pilotare il server: tienila sulla rete fidata e imposta quella
  password.

- Per OpenVPN tramite il file di stato, nella configurazione del server:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  Il file deve essere leggibile da Home Assistant, quindi entrambi girano sulla
  stessa macchina oppure il file è condiviso. Altrimenti usa l'interfaccia di
  management.

## Installazione

Dal Marketplace di Home Assistant (HACS): aggiungi questo repository come
repository personalizzato di tipo *Integrazione*, scarica **VPN Monitor**,
riavvia Home Assistant e aggiungi l'integrazione da **Impostazioni →
Dispositivi e servizi**.

A mano: copia `custom_components/vpn_monitor` nella cartella `config` e riavvia.
In un clone di sviluppo, costruisci prima la card con `npm ci && npm run build`
in `card/`; l'integrazione la serve da sé, quindi non c'è nessuna risorsa
Lovelace da dichiarare.

## Configurazione

Il flusso chiede di che tipo di server si tratta e poi come raggiungerlo. Dopo,
**Configura** offre ciò che il connettore supporta:

| Opzione | Predefinito | Note |
| --- | --- | --- |
| Tunnel monitorati | tutti quelli trovati | solo WireGuard, che ha più interfacce |
| Intervallo di interrogazione | 60 s | da 10 s a 3600 s |
| Velocità istantanea | disattivata | solo WireGuard; WGDashboard la misura su un secondo, quindi ogni interrogazione richiede un secondo in più per tunnel attivo |

Indirizzo e credenziali si cambiano poi con **Riconfigura**.

## Dispositivi ed entità

Tre livelli di dispositivi: il server, i suoi tunnel (un'interfaccia WireGuard,
un'istanza OpenVPN) e i loro peer.

| Livello | Entità |
| --- | --- |
| Server | peer connessi, peer, tunnel (diagnostica), aggiorna (configurazione) |
| Tunnel | interruttore del tunnel, peer connessi, peer, ricevuti, inviati, download, upload, indirizzo e porta di ascolto (diagnostica) |
| Peer | connesso, connesso da, ricevuti, inviati, interruttore di accesso, endpoint e indirizzo (diagnostica), azzeramento dei contatori e disconnessione (configurazione) |

I contatori sono espressi in GiB. Un peer WireGuard è considerato connesso
quando il suo ultimo handshake ha meno di tre minuti, la regola applicata da
WGDashboard; un client OpenVPN lo è finché compare nello stato.

Due dettagli:

- Un client OpenVPN che si disconnette **sparisce dallo stato**. Ogni client
  visto una volta viene conservato e segnalato come disconnesso, e i dispositivi
  di un'esecuzione precedente vengono riletti all'avvio: l'elenco sopravvive
  quindi a un riavvio.
- **Azzera i contatori**, su WireGuard, fa sì che WGDashboard blocchi e
  riabiliti il peer, che si riconnette subito dopo. Il pulsante è disattivato
  per impostazione predefinita.

## La card

Aggiungi la card **VPN Monitor** dal selettore di card e scegli il dispositivo
di un server. In YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # il dispositivo del server
title: VPN
tunnels: [wg0]               # tutti i tunnel interrogati se assente
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # endpoint pubblico e indirizzi
show_controls: true          # interruttori di tunnel e di accesso
default_state: expanded      # expanded | collapsed
```

L'intestazione porta un'icona di aggiornamento che preme il pulsante di
aggiornamento dell'integrazione: il server viene interrogato subito invece di
attendere l'intervallo.

Un clic sull'intestazione comprime la card; un clic su un peer apre la sua
entità. La card legge i dati dagli attributi `server`, `key`, `provider`,
`tunnel` e `peer` che l'integrazione mette su ogni entità, quindi non dipende né
dagli identificatori delle entità né dalla lingua dell'interfaccia.

## Riservatezza

WGDashboard restituisce l'intera riga di ogni peer, chiave privata WireGuard e
chiave precondivisa incluse. Il client le elimina appena arriva la risposta: non
raggiungono né gli stati, né i log di debug, né la diagnostica. La diagnostica
oscura anche le credenziali, gli identificatori e i nomi dei peer, gli endpoint
pubblici e le note.

## Sviluppo

```bash
pre-commit install            # gli hook gestiscono le proprie dipendenze
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # costruisce la card e la renderizza in un DOM
python scripts/generate_brand.py   # rigenera le immagini del marchio
```

La copertura deve restare al 100 %; i rapporti finiscono in `reports/`.
Aggiungere una tecnologia di VPN sta in un file dentro
`custom_components/vpn_monitor/providers/`: dare a ciò che dice il server la
forma dei modelli di `models.py`, dichiarare che cosa sa fare nelle sue
capacità, e le entità, le opzioni e la card seguono.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
[hacs]: https://github.com/hacs/integration
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[release]: https://github.com/Elwinmage/ha-vpn-monitor-component/releases
[release-badge]: https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component
