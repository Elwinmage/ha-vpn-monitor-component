# VPN Monitor para Home Assistant

[![hacs][hacs-badge]][hacs]
[![release][release-badge]][release]

Acompanhe os pares dos seus servidores VPN no Home Assistant: quem está ligado,
desde quando, que volume de dados transferiu e a partir de que endereço público.
Uma integração, um cartão Lovelace, várias tecnologias de VPN.

[🇬🇧 English](../../README.md) · [🇫🇷 Français](../fr/README.fr.md) ·
[🇩🇪 Deutsch](../de/README.de.md) · [🇪🇸 Español](../es/README.es.md) ·
[🇮🇹 Italiano](../it/README.it.md) · [🇳🇱 Nederlands](../nl/README.nl.md) ·
[🇵🇱 Polski](../pl/README.pl.md) · 🇵🇹 Português

## Servidores suportados

| Conector | Lê | Também pode |
| --- | --- | --- |
| **WireGuard**, através do [WGDashboard] | todos os pares, ligados ou não | iniciar e parar uma interface, bloquear e permitir um par, zerar os seus contadores, medir o débito instantâneo |
| **OpenVPN**, interface de gestão | os clientes ligados | desligar um cliente |
| **OpenVPN**, ficheiro de estado | os clientes ligados | — |

As entidades são criadas apenas para o que o conector sabe mesmo fazer: um
ficheiro de estado dá sensores e nada que finja agir sobre o servidor.

Adicione uma entrada por servidor: um Home Assistant com um servidor WireGuard e
dois servidores OpenVPN tem três entradas, e o mesmo cartão pode mostrar
qualquer um deles.

## Requisitos

- Home Assistant 2026.9.0 ou mais recente
- Para WireGuard: WGDashboard 4.x acessível a partir do Home Assistant (porta
  `10086` por omissão) e uma chave de API, criada em **Settings** → **API Keys**
- Para OpenVPN através da interface de gestão, na configuração do servidor:

  ```
  # ligada ao endereço que o Home Assistant alcança, nunca a 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  O ficheiro contém a palavra-passe na primeira linha. A interface de gestão
  permite controlar o servidor: mantenha-a na rede de confiança e defina essa
  palavra-passe.

- Para OpenVPN através do ficheiro de estado, na configuração do servidor:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  O ficheiro tem de ser legível pelo Home Assistant, pelo que ambos correm na
  mesma máquina ou o ficheiro está partilhado. Caso contrário, use a interface
  de gestão.

## Instalação

Pelo Marketplace do Home Assistant (HACS): adicione este repositório como
repositório personalizado do tipo *Integração*, descarregue **VPN Monitor**,
reinicie o Home Assistant e adicione a integração em **Definições → Dispositivos
e serviços**.

À mão: copie `custom_components/vpn_monitor` para a pasta `config` e reinicie.
Numa cópia de desenvolvimento, construa primeiro o cartão com
`npm ci && npm run build` em `card/`; a integração serve-o ela mesma, pelo que
não há nenhum recurso Lovelace a declarar.

## Configuração

O fluxo pergunta de que tipo de servidor se trata e depois como chegar a ele.
Em seguida, **Configurar** oferece o que o conector suporta:

| Opção | Por omissão | Notas |
| --- | --- | --- |
| Túneis monitorizados | todos os encontrados | só WireGuard, que tem várias interfaces |
| Intervalo de consulta | 60 s | de 10 s a 3600 s |
| Débito instantâneo | desativado | só WireGuard; o WGDashboard mede-o durante um segundo, pelo que cada consulta demora um segundo a mais por túnel ativo |

O endereço e as credenciais mudam-se depois com **Reconfigurar**.

## Dispositivos e entidades

Três níveis de dispositivos: o servidor, os seus túneis (uma interface
WireGuard, uma instância OpenVPN) e os seus pares.

| Nível | Entidades |
| --- | --- |
| Servidor | pares ligados, pares, túneis (diagnóstico), atualizar (configuração) |
| Túnel | interruptor de túnel, pares ligados, pares, recebido, enviado, descarga, envio, endereço e porta de escuta (diagnóstico) |
| Par | ligado, ligado desde, recebido, enviado, interruptor de acesso, ponto final e endereço (diagnóstico), zerar os contadores e desligar (configuração) |

Os contadores são indicados em GiB. Um par WireGuard conta como ligado quando o
seu último handshake tem menos de três minutos, a regra que o WGDashboard
aplica; um cliente OpenVPN conta como ligado enquanto consta do estado.

Dois detalhes:

- Um cliente OpenVPN que se desliga **desaparece do estado**. Todo o cliente
  visto uma vez é guardado e reportado como desligado, e os dispositivos de uma
  execução anterior são relidos no arranque: a lista sobrevive portanto a um
  reinício.
- **Zerar os contadores**, no WireGuard, leva o WGDashboard a bloquear e voltar
  a permitir o par, que se liga de novo logo a seguir. O botão está desativado
  por omissão.

## O cartão

Adicione o cartão **VPN Monitor** a partir do seletor de cartões e escolha o
dispositivo de um servidor. Em YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # o dispositivo do servidor
title: VPN
tunnels: [wg0]               # todos os túneis consultados se omitido
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # ponto final público e endereços
show_controls: true          # interruptores de túnel e de acesso
default_state: expanded      # expanded | collapsed
```

O cabeçalho tem um ícone de atualização que carrega no botão de atualização da
integração: o servidor é consultado de imediato em vez de esperar pelo intervalo.

Um clique no cabeçalho recolhe o cartão; um clique num par abre a sua entidade.
O cartão lê os dados dos atributos `server`, `key`, `provider`, `tunnel` e
`peer` que a integração coloca em cada entidade, pelo que não depende dos
identificadores de entidade nem do idioma da interface.

## Privacidade

O WGDashboard devolve a linha completa de cada par, incluindo a chave privada
WireGuard e a chave pré-partilhada. O cliente apaga ambas assim que a resposta
chega: não chegam aos estados, aos registos de depuração nem ao diagnóstico. O
diagnóstico oculta também as credenciais, os identificadores e nomes dos pares,
os pontos finais públicos e as notas.

## Desenvolvimento

```bash
pre-commit install            # os hooks gerem as suas próprias dependências
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # constrói o cartão e renderiza-o num DOM
python scripts/generate_brand.py   # regenera as imagens de marca
```

A cobertura deve manter-se a 100 %; os relatórios ficam em `reports/`.
Acrescentar uma tecnologia de VPN cabe num ficheiro em
`custom_components/vpn_monitor/providers/`: dar ao que o servidor diz a forma
dos modelos de `models.py`, declarar nas suas capacidades o que sabe fazer, e as
entidades, as opções e o cartão seguem.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
[hacs]: https://github.com/hacs/integration
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[release]: https://github.com/Elwinmage/ha-vpn-monitor-component/releases
[release-badge]: https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component
