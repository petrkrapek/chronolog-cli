# chronolog

Lokální CLI nástroj pro sledování času stráveného na projektech a úkolech s perzistencí v SQLite a **nulovými externími runtime závislostmi** (pouze standardní knihovna Pythonu 3.11+).

## Funkce

- **Měření času v reálném čase**: `start`, `stop`, `status` včetně přepínání rozpracované session (`--switch`)
- **Ruční záznamy**: `add` s lidsky čitelným formátem trvání (`1h30m`, `45m`, `2.5h`, `90s`, `1d 2h`)
- **Filtrovatelná historie**: `log` s filtrem podle projektu, tagu, data (`--since`, `--until`) a limitu
- **Přehledné reporty s ASCII grafem**: `report` pro období `day`, `week`, `month`, `all` a seskupení podle `project`, `tag` nebo `day`
- **Export dat**: `export` do `json`, `csv` nebo `markdown` (na stdout nebo do souboru `--output`)
- **Správa projektů a záznamů**: `projects`, `delete`
- **Konfigurovatelná databáze**: `--db PATH` → proměnná `CHRONOLOG_DB` → výchozí `~/.local/share/chronolog/chronolog.db`

## Instalace

Vyžaduje Python 3.11+.

```bash
git clone https://github.com/petrkrapek/chronolog-cli.git
cd chronolog-cli
pip install -e .
```

Po instalaci je dostupný příkaz `chronolog` (případně lze spouštět přímo jako `python -m chronolog`).

## Příklady použití

```bash
# Spuštění měření na projektu s poznámkou a tagy
chronolog start backend -m "Implementace API" -t python -t api

# Stav aktuálně běžící session
chronolog status

# Přepnutí na jiný projekt (automaticky zastaví předchozí session)
chronolog start frontend -m "Oprava formuláře" --switch

# Zastavení měření
chronolog stop

# Ruční záznam hotové práce
chronolog add backend 1h30m -m "Code review" -t review
chronolog add docs 45m --at 2026-12-13T16:00:00+00:00

# Výpis posledních záznamů
chronolog log --limit 10
chronolog log --project backend --since 2026-12-01 --until 2026-12-31

# Report za aktuální týden s ASCII grafem
chronolog report --period week --group-by project
chronolog report --period month --group-by tag

# Export do JSON / CSV / Markdown
chronolog export --format json
chronolog export --format csv --output report.csv
chronolog export --format markdown --project backend

# Přehled projektů a smazání záznamu
chronolog projects
chronolog delete 3
```

Všechny časy jsou ukládány a vyhodnocovány v **UTC**.

## Vývoj a testy

```bash
ruff check src tests
ruff format --check src tests
mypy --strict src tests
pytest -v
```

## Licence

MIT — viz [LICENSE](LICENSE).
