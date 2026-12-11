# Homelab Bot

Bot de Discord que monitora e administra o meu homelab: um mini PC Intel NUC com Debian 13 e uma VPS na nuvem, ligados por Tailscale.

## O que ele faz

| Comando | Função |
| --- | --- |
| `/status` | CPU, RAM, disco, temperatura e tempo ligado do NUC e da VPS (via Prometheus) |
| `/containers` | Todos os containers Docker do NUC, com estado e memória usada |
| `/reiniciar <app>` | Reinicia um container, com confirmação por botão e restrito ao dono do bot |
| `/backup` | Resultado do último backup criptografado na nuvem (restic) |
| `/adguard` | Consultas DNS, bloqueios e domínios mais bloqueados do AdGuard Home |
| `/fotos` | Fotos, vídeos e espaço usado por pessoa no Immich |

Tarefas automáticas:

- **A cada 5 minutos:** alertas quando disco, temperatura, RAM ou CPU passam do limite, e aviso quando normalizam (com histerese para não gerar spam).
- **Todo dia às 07:00:** relatório com o backup da madrugada e o status dos servidores.
- **Domingo às 20:00:** resumo da semana (disponibilidade, CPU média e pico, RAM, disco, backups, AdGuard e Immich).

## Arquitetura

```
Discord  <──>  homelab-bot (Python, discord.py)
                 ├── Prometheus  ──> node-exporter (NUC) e node-exporter (VPS, via Tailscale)
                 ├── socket-proxy ──> Docker (só listar, ver uso e reiniciar)
                 ├── AdGuard Home API
                 ├── Immich API
                 └── log do restic (somente leitura)
```

**Segurança**

- O bot não recebe o socket do Docker diretamente. Um [socket-proxy](https://github.com/linuxserver/docker-socket-proxy) libera só a listagem de containers e o reinício; criar, apagar ou parar containers fica bloqueado.
- `/reiniciar` só funciona para o ID de usuário configurado em `OWNER_ID`.
- Tokens e senhas ficam no `.env`, que não vai para o Git.
- As APIs consultadas escutam só em `127.0.0.1` ou no IP do Tailscale; nada fica exposto na internet.

## Tecnologias

Python 3.12 · discord.py · aiohttp · Docker / Docker Compose · Prometheus · node-exporter · Grafana · AdGuard Home · Immich · restic · Tailscale · Debian 13

## Estrutura

| Arquivo | Conteúdo |
| --- | --- |
| `bot.py` | Comandos, botões de confirmação e tarefas agendadas |
| `servicos.py` | Chamadas às APIs (Prometheus, Docker, AdGuard, Immich) e leitura do log de backup |
| `mensagens.py` | Montagem das mensagens (embeds) do Discord |
| `alertas.py` | Regras e estado dos alertas automáticos |
| `config.py` | Configuração lida do `.env` |

## Como rodar

1. Crie uma aplicação e um bot em <https://discord.com/developers/applications> e convide o bot para o servidor com os escopos `bot` e `applications.commands`.
2. Copie `.env.example` para `.env` e preencha:
   - `DISCORD_TOKEN`, `GUILD_ID`, `CHANNEL_ID`, `OWNER_ID`
   - `ADGUARD_USER` e `ADGUARD_PASS`
   - `IMMICH_API_KEY` (chave com a permissão `server.statistics`)
3. Suba:
   ```
   docker compose up -d --build
   docker logs homelab-bot
   ```

Os limites dos alertas podem ser ajustados no `.env` (`LIMITE_DISCO`, `LIMITE_TEMP`, `LIMITE_RAM`, `LIMITE_CPU`).
