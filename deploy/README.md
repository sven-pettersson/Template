# Deploy till en extern server

Stacken deployas till en vanlig Linux-server med Docker. Det fungerar likadant hos **Hetzner, GCP, AWS** och alla andra leverantörer som ger dig en VM med SSH. Leverantören spelar bara roll när servern skapas, och deployen är densamma överallt.

```
feature → test → staging ──────────────► Deploy-workflow ──► staging-servern
                    │                         │
                    └─► main + tagg vX.Y.Z ──►│──────────────► produktionsservern
                                              │
                    GitHub Actions bygger images → ghcr.io → servern hämtar dem via SSH
```

| Händelse | Miljö | Image-tagg |
|---|---|---|
| Push till `staging` (merge av `/promote staging`) | staging | `sha-<commit>` |
| Push av tagg `vX.Y.Z` (release på `main`) | production | `vX.Y.Z` |
| "Run workflow" på Actions-fliken, eller `/deploy` | valfri | ny build, eller en befintlig tagg (rollback) |

## Filerna

| Fil | Vad |
|---|---|
| `deploy/docker-compose.prod.yml` | Produktionsstacken: `db`, `backend`, `frontend` och `caddy`. Bara Caddy publicerar portar (80 och 443). Databasen nås inte utifrån |
| `deploy/Caddyfile` | HTTPS med automatiskt Let's Encrypt-certifikat för `DOMAIN` |
| `deploy/deploy.sh` | Körs på servern: backup, pull, start och väntan på att backend är healthy |
| `deploy/server-setup.sh` | Körs en gång på en ny server: Docker, användaren `deploy`, brandvägg och säkerhetsuppdateringar |
| `.github/workflows/deploy.yml` | Bygger images, pushar till ghcr.io och deployar via SSH |
| `.env.production.example` | Mall för `.env` på servern |

## 1. Skapa servern

Krav: Ubuntu 24.04 eller Debian 12, minst 2 GB RAM och en publik IP-adress. Tillåt inkommande trafik på portarna **22, 80 och 443**.

- **Hetzner Cloud:** Console → *Add Server* → Ubuntu 24.04, till exempel CX22. Lägg till din SSH-nyckel. Under *Firewalls* skapar du regler för TCP 22, 80 och 443.
- **GCP Compute Engine:** *Create instance* → e2-small eller större, Ubuntu 24.04. Kryssa i *Allow HTTP/HTTPS traffic*. Reservera en statisk extern IP under *VPC network → IP addresses*.
- **AWS:** EC2 → *Launch instance* → Ubuntu 24.04, t3.small eller större. Security group med 22, 80 och 443, och en Elastic IP. Lightsail fungerar också: ta en Ubuntu-instans och öppna 80 och 443 under *Networking*.
- **Annan leverantör** (DigitalOcean, Azure, Linode, egen hårdvara): samma sak, en VM med en av operativsystemen ovan, öppna portar och en fast IP.

Peka domänen på serverns IP med ett **DNS A-record** (till exempel `app.example.com`, och `staging.example.com` för staging). Det behövs för HTTPS-certifikatet.

## 2. Förbered servern (en gång)

Skapa först ett nyckelpar som bara används för deploy. Kör det på din egen dator:

```bash
ssh-keygen -t ed25519 -N "" -C github-actions-deploy -f deploy_key
```

Kopiera sedan skriptet till servern och kör det som root med den **publika** nyckeln:

```bash
scp deploy/server-setup.sh root@<server-ip>:
ssh root@<server-ip> "bash server-setup.sh '$(cat deploy_key.pub)'"
```

På GCP och AWS loggar du in som `ubuntu` eller ditt eget konto och kör skriptet med `sudo bash server-setup.sh '...'`.

Skapa till sist `.env` på servern:

```bash
scp .env.production.example deploy@<server-ip>:/opt/app/.env
ssh deploy@<server-ip> "nano /opt/app/.env"
```

Fyll i alla `replace-me`-värden och sätt `DOMAIN`. För staging sätter du `APP_ENV=staging`. Compose vägrar starta om `APP_ENV`, `POSTGRES_PASSWORD`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` eller `DOMAIN` saknas.

## 3. Koppla GitHub (en gång per miljö)

Gå till repot på GitHub → *Settings → Environments* och skapa `staging` och `production`.

| Typ | Namn | Värde |
|---|---|---|
| Secret | `SSH_HOST` | Serverns IP eller värdnamn |
| Secret | `SSH_USER` | `deploy` |
| Secret | `SSH_PRIVATE_KEY` | Innehållet i `deploy_key`, alltså den privata nyckeln |
| Secret | `SSH_KNOWN_HOSTS` | Utdata från `ssh-keyscan -t ed25519 <server-ip>` |
| Variabel (valfri) | `PUBLIC_URL` | Till exempel `https://app.example.com`. Används för en sista hälsokontroll |
| Variabel (valfri) | `APP_DIR` | Om appen inte ligger i `/opt/app` |

**Rekommenderat:** under `production` kryssar du i *Required reviewers*, så att en produktionsdeploy måste godkännas.

Images hamnar som paket i ghcr.io under ditt konto. Deployen loggar in på servern med jobbets tillfälliga token och loggar ut efteråt, så servern behöver ingen egen token.

## 4. Deploya

- **Staging:** merga PR:en från `/promote staging`.
- **Produktion:** merga PR:en från `/promote main` och pusha taggen, till exempel `git tag -a v0.2.0 origin/main -m "Release v0.2.0" && git push origin v0.2.0`.
- **Manuellt:** *Actions → Deploy → Run workflow*, eller `/deploy staging` i Claude Code.

Så går en deploy till på servern (`deploy.sh`):

1. `pg_dump` till `/opt/app/backups/`. De 10 senaste sparas.
2. Nya images hämtas och startas.
3. Skriptet väntar högst 120 s på att backend är healthy. Annars visas loggarna och jobbet misslyckas.
4. `image.env` och `.deployed-tag` uppdateras, men först när den nya versionen är healthy.

## Rollback

Kör *Run workflow* med samma miljö och sätt **image_tag** till den version du vill tillbaka till, till exempel `v0.1.1` eller `sha-abc1234`. Inget byggs om.

Har en deploy misslyckats direkt på servern pekar `image.env` fortfarande på den senast fungerande versionen:

```bash
cd /opt/app
docker compose -f docker-compose.prod.yml --env-file .env --env-file image.env up -d
```

## Backup och återställning

```bash
cd /opt/app
ls backups/
gunzip -c backups/<fil>.sql.gz | docker compose -f docker-compose.prod.yml --env-file .env --env-file image.env \
  exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Backuperna ligger på samma server. Kopiera dem regelbundet någon annanstans, till exempel med leverantörens snapshots eller `rsync` till en annan maskin.

## Felsökning på servern

```bash
cd /opt/app
cat .deployed-tag                                    # vilken version som kör
alias dc='docker compose -f docker-compose.prod.yml --env-file .env --env-file image.env'
dc ps                                                # status
dc logs --tail 100 backend                           # loggar
dc logs caddy                                        # certifikatproblem (DNS, port 80 stängd)
```

| Problem | Trolig orsak |
|---|---|
| `Secret SSH_HOST is missing` | Secrets saknas i GitHub-miljön, se steg 3 |
| `Host key verification failed` | `SSH_KNOWN_HOSTS` saknas, eller servern har bytts ut. Kör `ssh-keyscan` igen |
| `.env is missing` | Steg 2 är inte gjort |
| `set APP_ENV in .env` och liknande | En obligatorisk variabel saknas i `.env` |
| Inget HTTPS-certifikat | DNS pekar inte på servern ännu, eller port 80 är stängd |
| `denied` vid pull | Workflowen saknar `packages: read`, eller paketet i ghcr.io tillhör ett annat repo |

**Obs om brandväggen:** Docker öppnar publicerade portar förbi `ufw`. Bara Caddy publicerar portar (80 och 443), så databasen och backend är ändå stängda utåt. Lägg inte till `ports:` på `db` eller `backend`.
