# 🚀 Nasazení VLNY_AUTOMAT na Raspberry Pi (Docker)

Tento návod vás provede nasazením aplikace na Raspberry Pi pomocí Dockeru.

## 1. Příprava Raspberry Pi

Ujistěte se, že máte nainstalovaný Docker a Docker Compose.

```bash
# Aktualizace systému
sudo apt-get update && sudo apt-get upgrade -y

# Instalace Dockeru (pokud nemáte)
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Přidání uživatele do skupiny docker (aby nebylo nutné sudo)
sudo usermod -aG docker $USER
newgrp docker

# Instalace Docker Compose (většinou už je v pluginu, ověřte:)
docker compose version
```

## 2. Přenos souborů

Z vašeho počítače zkopírujte projekt na RPi. (Nahraďte `user` a `ip-adresa` vašimi údaji).
Použijeme `rsync` pro přenos, vynecháme nepotřebné věci.

```bash
# Z lokálního terminálu (v složce VLNY_AUTOMAT):
rsync -avz --exclude 'venv' --exclude '__pycache__' --exclude '.git' --exclude 'uploads/*' . user@192.168.x.x:~/vlny_automat
```

## 3. Spuštění aplikace

Připojte se na RPi přes SSH a spusťte aplikaci.

```bash
ssh user@192.168.x.x
cd vlny_automat

# Vytvořte .env soubor (pokud se nepřenesl nebo chcete jiné ENV na produkci)
nano .env
# Vložte:
# CONTEMBER_TOKEN=...
# CONTEMBER_URL=...
# GOOGLE_API_KEY=...
# DEEPGRAM_API_KEY=...

# Spuštění (build + start na pozadí)
docker compose up -d --build
```

## 4. Správa

- **Logy**: `docker compose logs -f`
- **Restart**: `docker compose restart`
- **Stop**: `docker compose down`
- **Status**: `docker compose ps`

Aplikace poběží na `http://<IP-ADRESA-RPI>:8000`.

## 5. Nastavení domény (Volitelné - Caddy/Nginx)

Pokud chcete HTTPS a doménu (např. `automat.mojedoma.cz`), doporučuji použít **Caddy** jako reverzní proxy.

```bash
# Příklad Caddyfile
automat.mojedoma.cz {
    reverse_proxy localhost:8000
}
```
