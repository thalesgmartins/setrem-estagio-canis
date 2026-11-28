# Laika — Gestão Operacional (ONG Patas e Pelos)

Sistema web integrado para gestão de animais acolhidos, lares temporários, adoções, estoque de suprimentos (ração, higiene e acessórios), controle financeiro e catálogo público de adoção da ONG Patas e Pelos.

## Arquitetura e Stack

- **Backend**: Python 3.12+, FastAPI (roteadores modulares em `api/routes/`), SQLAlchemy 2.0, Alembic
- **Banco de Dados**: PostgreSQL 17 (produção/Docker) ou SQLite (desenvolvimento local)
- **Autenticação**: JWT em cookie HTTP-only (`COOKIE_SECURE` automático em HTTPS) + Google OAuth 2.0 (com aprovação de usuários por administrador)
- **Frontend**: Jinja2 + HTMX + Tailwind CSS + Material Design Icons + Cropper 1:1 local (**100% locais em `static/`, sem CDN**)
- **Conteinerização**: Docker multi-stage com `uv` (usuário non-root `laika`, UID 1000) + `HEALTHCHECK` (`/health`)

### Módulos Principais

- **`/` (Visão Geral)**: KPIs operacionais calculados via agregações SQL (animais acolhidos, disponíveis p/ adoção, em lar temporário e saldo em caixa) e alertas de estoque baixo e contas pendentes.
- **`/animais` e `/animais/{id}`**: cadastro com recorte quadrado interativo (1:1 em `1080×1080` WebP), busca/filtro HTMX, edição completa vinculada a lares temporários via FK, galeria de fotos, histórico de consultas em clínicas parceiras e emissão de termo de adoção imprimível (`/termo-adocao/{id}`).
- **`/lares`**: cadastro, edição e exclusão de lares temporários voluntários + efetivação rápida de adoção a partir do lar + edição/exclusão de adoções concluídas.
- **`/estoque`**: controle de ração, higiene e acessórios com imagem opcional (`512×512` WebP), edição/exclusão de itens e movimentação de entrada/saída.
- **`/financeiro`**: controle de entradas e saídas com datas nativas (`Date`), vínculo opcional por animal, marcação de contas pagas e exportação CSV sanitizada (`/financeiro/exportar-csv`).
- **`/adocao` (Público — sem login)**: catálogo público exibindo apenas animais com status `Disponível para Adoção`, com filtros HTMX, modal de galeria e contato via WhatsApp.
- **`/admin/usuarios` (Somente Admin)**: aprovação de contas Google pendentes, pré-cadastro de e-mails autorizados, avatares e ativação/desativação de usuários.
- **`/configuracoes`**: alteração de nome, foto de perfil com recorte 1:1 (`384×384` WebP), tema (`Escuro` / `Claro`) e painel de backups (admins).
- **`/health`**: endpoint leve de verificação de saúde do banco de dados para Docker Swarm e Traefik.

---

## Configuração do Ambiente (`.env`)

```bash
cp .env.example .env
```

Principais variáveis:

| Variável | Descrição |
| :--- | :--- |
| `DATABASE_URL` | String SQLAlchemy (`postgresql+psycopg://postgres:postgres@postgres:5432/laika` no Docker ou `sqlite:///./laika.db` local) |
| `SECRET_KEY` | Chave secreta usada para assinar tokens JWT (troque obrigatoriamente em produção) |
| `COOKIE_SECURE` | `true`/`false` (por padrão infere `true` quando `GOOGLE_REDIRECT_URI` usa `https://`) |
| `UPLOAD_DIR` | Diretório de fotos e avatares (`/tmp/uploads/laika` — montado no volume `laika_uploads` no Docker) |
| `ADMIN_EMAILS` | Lista de e-mails (separados por vírgula) que entram automaticamente como `admin` no login Google |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Credenciais OAuth 2.0 do Google Cloud |
| `GOOGLE_REDIRECT_URI` | URL de callback (`http://localhost:8000/auth/google/callback`) |
| `ONG_WHATSAPP` | Telefone WhatsApp usado no catálogo público `/adocao` |
| `SEED_DEMO_DATA` | `false` (padrão — banco 100% limpo) ou `true` para popular com dados de exemplo |

---

## Execução com Docker (Recomendado)

```bash
cp .env.example .env
cp docker-compose.yml.example docker-compose.yml
cp docker-compose.override.yml.example docker-compose.override.yml

docker compose up --build
```

> **Permissões em bind mounts (Docker Swarm / Linux):** a imagem roda com o usuário não-root `laika` (`UID 1000` / `GID 1000`). Caso utilize diretórios do host montados como bind mount (ex.: `/server/laika/uploads` e `/server/laika/backups`), ajuste a propriedade uma única vez no servidor:
> ```bash
> chown -R 1000:1000 /server/laika/uploads /server/laika/backups
> ```

### Resetar para um banco 100% em branco

Com `SEED_DEMO_DATA=false` no `.env`:

```bash
# Docker + PostgreSQL:
docker compose down -v
docker compose up -d --build

# Local com SQLite:
rm -f laika.db
```

As migrações do Alembic são aplicadas automaticamente na inicialização da aplicação (`alembic upgrade head`).

---

## Execução Local (sem Docker)

```bash
uv sync
uv run uvicorn setrem_estagio_canis.main:app --reload --port 8000
```

Acesse:
- Painel interno: `http://localhost:8000`
- Catálogo público de adoção: `http://localhost:8000/adocao`

---

## Build Local de Assets (Tailwind CSS, HTMX e MDI)

Os assets estáticos ficam versionados em `setrem_estagio_canis/static/`:
- `static/css/tailwind.min.css` (gerado localmente)
- `static/css/materialdesignicons.min.css` + `static/fonts/materialdesignicons-webfont.woff2`
- `static/js/htmx.min.js` e `static/js/image-cropper.js`
- `static/laika-logo.svg` e `static/favicon.svg`

Sempre que adicionar novas classes Tailwind nos templates HTML ou no JS, recompile o CSS local com:

```bash
npx tailwindcss@3 -i ./setrem_estagio_canis/static/css/input.css -o ./setrem_estagio_canis/static/css/tailwind.min.css --minify
```

---

## Testes e Qualidade de Código

```bash
uv run pytest
uv run mypy setrem_estagio_canis tests
uv run ruff check .
uv run ruff format --check .
```

---

## Rotina Automatizada de Backups (Local + Google Drive)

O Laika possui um módulo dedicado (`setrem_estagio_canis.core.backup`) que gera pacotes compactados `.tar.gz` com escrita atômica e lock de concorrência (`flock`), contendo:
- Dump consistente do banco de dados (`pg_dump --format=custom` para PostgreSQL ou snapshot atômico via API `sqlite3.backup` para SQLite);
- Todas as fotos enviadas em `UPLOAD_DIR` (animais, estoque e avatares);
- `manifest.json` com metadados, versão e checksum SHA-256 do dump.

### Execução manual ou agendada

```bash
# Backup único (manual / cron):
uv run python -m setrem_estagio_canis.core.backup

# Modo serviço (usado no container `backup` do Docker / Swarm):
uv run python -m setrem_estagio_canis.core.backup --daemon
```

Administradores também podem gerar e baixar backups diretamente pela aba **Configurações** (`/configuracoes`), com sincronização para a nuvem disparada em segundo plano.

### Configurar envio automático para o Google Drive (`rclone`)

1. No computador local (com navegador), gere a configuração OAuth do `rclone`:
   ```bash
   mkdir -p rclone
   rclone config --config ./rclone/rclone.conf
   # Escolha: n (new remote) -> nome: gdrive -> storage: drive -> siga a autorização Google
   ```
2. Defina no `.env`:
   ```env
   BACKUP_RCLONE_REMOTE=gdrive:laika-backups
   BACKUP_RETENTION_DAYS=30
   BACKUP_INTERVAL_HOURS=24
   BACKUP_SUBPROCESS_TIMEOUT=600
   ```
3. No `docker-compose.yml` (ou stack do Docker Swarm), descomente o volume `./rclone:/home/laika/.config/rclone:ro` no serviço `backup` (e opcionalmente no `laika`) e reinicie o stack. A pasta `rclone/` já está no `.gitignore` para nunca expor credenciais.

### Restauração de um backup PostgreSQL

```bash
tar -xzf laika_backup_YYYYMMDD_HHMMSS.tar.gz -C /tmp/restore
docker compose exec -T postgres pg_restore --clean --if-exists -U postgres -d laika < /tmp/restore/database.dump
```
