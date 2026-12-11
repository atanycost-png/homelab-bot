"""Configuração lida do arquivo .env."""

import datetime
import os
from zoneinfo import ZoneInfo


def _int(nome, padrao=None):
    valor = os.environ.get(nome)
    return int(valor) if valor else padrao


# Discord
TOKEN = os.environ["DISCORD_TOKEN"]
GUILD_ID = int(os.environ["GUILD_ID"])
CHANNEL_ID = int(os.environ["CHANNEL_ID"])
OWNER_ID = _int("OWNER_ID")  # só esse usuário pode usar /reiniciar

# Serviços do homelab
PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://127.0.0.1:9090")
DOCKER_URL = os.environ.get("DOCKER_URL", "http://127.0.0.1:2375")
ADGUARD_URL = os.environ.get("ADGUARD_URL", "http://127.0.0.1:80")
ADGUARD_USER = os.environ.get("ADGUARD_USER", "")
ADGUARD_PASS = os.environ.get("ADGUARD_PASS", "")
IMMICH_URL = os.environ.get("IMMICH_URL", "http://127.0.0.1:2283")
IMMICH_API_KEY = os.environ.get("IMMICH_API_KEY", "")
BACKUP_LOG = os.environ.get("BACKUP_LOG", "/logs/backup-nuvem.log")

# Horários
FUSO = ZoneInfo("America/Sao_Paulo")
HORA_RELATORIO = datetime.time(hour=7, minute=0, tzinfo=FUSO)
HORA_SEMANAL = datetime.time(hour=20, minute=0, tzinfo=FUSO)
DIA_SEMANAL = 6  # 0 = segunda ... 6 = domingo

# Limites dos alertas automáticos
LIMITE_DISCO = _int("LIMITE_DISCO", 85)   # % de uso
LIMITE_TEMP = _int("LIMITE_TEMP", 75)     # °C
LIMITE_RAM = _int("LIMITE_RAM", 90)       # % média em 15 min
LIMITE_CPU = _int("LIMITE_CPU", 90)       # % média em 15 min
MINUTOS_ALERTAS = _int("MINUTOS_ALERTAS", 5)

# job do Prometheus -> nome que aparece no Discord
SERVIDORES = {"nuc": "NUC", "vps": "VPS Hermes"}

# containers que o /reiniciar não mexe
PROTEGIDOS = {"socket-proxy"}
