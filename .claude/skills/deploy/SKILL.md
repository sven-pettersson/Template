---
name: deploy
description: Startar Deploy-workflowen (.github/workflows/deploy.yml) i GitHub Actions för staging eller production med gh, valfritt med en befintlig image-tagg för rollback, och följer körningen. Kör aldrig SSH mot servrarna själv. Production kräver uttryckligt ja. Använd när användaren kör /deploy, vill deploya, släppa till en server eller rulla tillbaka en version.
---

# /deploy staging|production [image_tag]

Deployen sker i GitHub Actions (`.github/workflows/deploy.yml`). Se `deploy/README.md`. Skillen startar och följer bara workflowen.

1. **Argument:**
   - Miljö `staging` eller `production`. Saknas den: fråga.
   - `image_tag` är valfri. Med tagg sker en rollback eller omdeploy av en befintlig image, utan bygge.
2. **Förutsättningar:**
   - `gh auth status` måste fungera.
   - Workflowen måste finnas på GitHub: `gh workflow view deploy.yml`. Saknas den har den inte mergats ännu.
3. **Vad deployas?**
   - Utan `image_tag` byggs den valda refen: `staging` för staging, och för production den senaste taggen (`git describe --tags --abbrev=0 origin/main`).
   - Visa ref, commit och vad som kör i dag om det går att se, till exempel senaste lyckade körningen med `gh run list --workflow deploy.yml --limit 5`.
4. **Production:** visa vad som ska deployas och fråga uttryckligen innan du startar. Deploya aldrig production utan ett ja i den här konversationen.
5. **Starta:**
   ```bash
   gh workflow run deploy.yml --ref <ref> -f environment=<miljö> [-f image_tag=<tagg>]
   ```
6. **Följ:** hämta körningens id med `gh run list --workflow deploy.yml --limit 1 --json databaseId -q '.[0].databaseId'` och kör `gh run watch <id> --exit-status`. Kräver miljön godkännande (*Required reviewers*), så säg att den väntar på godkännande på GitHub.
7. **Rapportera:** lyckat eller misslyckat, image-taggen och `PUBLIC_URL` om den finns. Vid fel: visa de relevanta raderna ur `gh run view <id> --log-failed` och föreslå en åtgärd utifrån felsökningstabellen i `deploy/README.md`.

Kör aldrig `ssh`, `scp` eller `deploy.sh` mot en server själv, och ändra inga secrets.
