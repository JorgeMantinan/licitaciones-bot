> 🇬🇧 English · 🇪🇸 [Español](README.md)

# Software Public Tenders Bot (PLACSP)

[![Python >=3.10](https://img.shields.io/badge/Python-%3E%3D3.10-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Repositorio](https://img.shields.io/badge/GitHub-JorgeMantinan%2Flicitaciones--bot-181717)](https://github.com/JorgeMantinan/licitaciones-bot)

**Local** collector and filter of public software tenders in Spain.
It consumes the **official Atom feeds** of the *Plataforma de Contratación del
Sector Público* (PLACSP) and, optionally, the **TED Search API** (EU notices),
filters tenders that are **active/open** and related to IT services and software
development, and saves the results in **JSON**, **CSV** and a self-contained
**HTML report**, also showing a console table with `rich` and a Windows
**desktop notification** with `plyer`.

It does not read the PLACSP web search (that page is just the JSF form menu); it
uses the **same data** through its official channel: open data syndication and
the TED API. It sends nothing to any server: it only downloads feeds and writes
local files.

## Features

- **Several official sources**, enabled via flags:

  | Source | Content | Flag |
  |---|---|---|
  | Tenders (`sindicacion_643`) | Buyer profile (main one) | by default |
  | Regional platforms (`sindicacion_1044`) | Aggregated tenders | `--incluir-agregadas` |
  | Small contracts (`sindicacion_1143`) | Minor contracts (published already awarded) | `--incluir-menores` |
  | Preliminary consultations (`sindicacion_1403`) | Pre-tender notices | `--incluir-consultas` |
  | TED (`api.ted.europa.eu`) | Spain's open calls in the EU | `--incluir-ted` |

- **Filtering by CPV and keywords**: CPV `720*`/`722*` (IT and programming)
  plus keyword lists in Spanish and English, with configurable logic
  (`cpv-y-palabras` by default, the most precise one) and a noise blacklist
  (Microsoft licenses, hardware, printers, furniture...).
- **Freelancer profile** (`--perfil autonomo`): discards tenders requiring
  turnover, staffing, experience or certifications, and caps the amount
  (75,000 EUR by default, adjustable). See *Freelancer profile* below.
- **Outputs**: `licitaciones_encontradas.json` and `.csv` (`;` separator, UTF-8
  with BOM for Excel), `licitaciones_encontradas.html` (visual report with a
  search box, source filters, sorting, deadlines countdown and light/dark
  theme) and `licitaciones_bot.log` with the detail of each run.
- **Robustness**: network retry (3 attempts with increasing backoff), backup
  URLs in case PLACSP returns 404, and a run that does not block if one source
  fails (e.g. TED).
- **Desktop notification** when finished (can be disabled) and opening the HTML
  report in Google Chrome (it locates `chrome.exe` in the registry; if it does
  not exist, it falls back to the default browser).
- **No server dependencies or cost**: public, reusable feeds from the Spanish
  Central Government.

## Stack

- **Python 3.10+** (single script, no framework)
- `feedparser` (Atom feeds), `requests` (HTTP and TED API),
  `beautifulsoup4` (cleaning of the tender text), `rich` (table and console
  logging), `plyer` (Windows desktop notification)
- Windows launchers: `ejecutar_bot.bat`, `ejecutar_silencioso.vbs`,
  `abrir_resultados.bat`

## Structure

| File | Description |
|---|---|
| `bot_licitaciones.py` | Main script (download, parsing, filtering, outputs and notification). |
| `requirements.txt` | Python dependencies. |
| `ejecutar_bot.bat` | Batch launcher for Windows (uses `.venv` if present, otherwise the system Python). |
| `ejecutar_silencioso.vbs` | Runs the `.bat` without a CMD window (for Task Scheduler). |
| `abrir_resultados.bat` | Opens the HTML report in the browser on double click (accepts a prefix: `abrir_resultados.bat licitaciones_hoy`). |
| `README.md` | This document. |
| `licitaciones_encontradas.json` / `.csv` / `.html` | Results (generated when run). |
| `licitaciones_bot.log` | Run log (generated when run). |

## Requirements

- Windows 10/11 (it also works on Linux/macOS, except the desktop notification
  and the `.bat` files).
- **Python 3.10 or newer** ([download](https://www.python.org/downloads/)),
  installed with the *Add Python to PATH* option.
- Internet connection (the main feed is ~13 MB per page).

## Getting started

### Installation (once)

Open a terminal in the project folder (`C:\web2026\licitaciones_bot`):

```bat
:: 1) (Recomendado) Entorno virtual aislado
python -m venv .venv

:: 2) Activarlo
.venv\Scripts\activate

:: 3) Instalar dependencias
pip install -r requirements.txt
```

Without a virtual environment, install directly with
`pip install -r requirements.txt`. `ejecutar_bot.bat` prefers
`.venv\Scripts\python.exe` and, if it does not exist, uses the system `python`.

### Manual run

```bat
python bot_licitaciones.py
```

or, equivalently, `ejecutar_bot.bat` (by default it already runs **all**
sources: the `set "BOT_ARGS=..."` line in the `.bat` has aggregated, small
contracts, consultations, TED, the freelancer profile and the HTML report
opening enabled). The arguments you pass are **added** to `BOT_ARGS`, they never
replace them:

```bat
ejecutar_bot.bat --coincidencia cpv-o-palabras --paginas 2
```

When it finishes you will see the table (or one card per entry in narrow
windows) with the tenders found, and a desktop notification will appear with
the number of contracts found.

> If you edit `ejecutar_bot.bat`, keep it **pure ASCII** (no accents) and with
> **CRLF** line endings: `cmd.exe` breaks the file if it has UTF-8 accents
> after the `chcp 65001`.

### Command line options

| Option | Default value | Description |
|---|---|---|
| `--paginas N` | `1` | Pages to download **from each feed** (500 entries per page; max 10). |
| `--estados LISTA` | `PUB` | Active CODICE states, e.g. `--estados PUB,EV`. |
| `--estados-menores LISTA` | `RES,PUB` | Accepted states for small contracts (published already awarded). |
| `--incluir-menores` | disabled | Adds the small contracts feed (`sindicacion_1143`). |
| `--incluir-agregadas` | disabled | Adds tenders from regional platforms (`sindicacion_1044`). |
| `--incluir-consultas` | disabled | Adds preliminary market consultations (`sindicacion_1403`). |
| `--incluir-ted` | disabled | Adds Spain's calls from TED (CPV 720/722), EU notices. |
| `--ted-dias N` | `7` | How many days back TED is queried. |
| `--coincidencia MODO` | `cpv-y-palabras` | `cpv-y-palabras` (maximum precision), `cpv-o-palabras`, `solo-cpv`, `solo-palabras`. |
| `--perfil PERFIL` | `general` | `general` = any tender; `autonomo` = only those an individual professional can substantiate (see §5.1). Affects the JSON/CSV and the notification; the HTML report always contains the full listing. |
| `--importe-max EUR` | `None` (75000 with `--perfil autonomo`) | Maximum budget; `0` = no limit. |
| `--incluir-caducadas` | disabled | Includes tenders whose bid deadline has already passed. |
| `--prefijo TEXTO` | `licitaciones_encontradas` | Name of the output files (e.g. `licitaciones_hoy`). |
| `--formato LISTA` | `json,csv,html` | Output formats (`html` = visual report). |
| `--abrir-html` | disabled | Opens the visual report in the browser when finished. |
| `--directorio RUTA` | script folder | Where to save the results. |
| `--solo-listado` | disabled | Creates no files, only shows the table. |
| `--sin-notificacion` | disabled | Does not send the desktop notification. |
| `--verbose` | disabled | Debug logging (the log is always written to `licitaciones_bot.log`). |

Examples:

```bat
:: Resultados del día con el nombre licitaciones_hoy.json / .csv
python bot_licitaciones.py --prefijo licitaciones_hoy

:: Ampliar el alcance (más resultados, algo más de ruido)
python bot_licitaciones.py --coincidencia cpv-o-palabras

:: Sumar contratos menores de software
python bot_licitaciones.py --incluir-menores

:: Solo licitaciones accesibles para un autónomo
python bot_licitaciones.py --perfil autonomo
python bot_licitaciones.py --perfil autonomo --importe-max 150000
python bot_licitaciones.py --perfil autonomo --importe-max 0   :: sin límite

:: Todas las fuentes oficiales (PLACSP + agregadas + menores + consultas + TED)
python bot_licitaciones.py --incluir-agregadas --incluir-menores --incluir-consultas --incluir-ted

:: Ampliar la búsqueda a las 3 primeras páginas de cada feed
python bot_licitaciones.py --paginas 3
```

### Filtering criteria

1. **State**: only active/open tenders.

   | Code | Meaning | Included by default |
   |---|---|---|
   | `PUB` | Open | yes |
   | `PRE` | Prior notice | no |
   | `EV` | Pending award | no (can be enabled with `--estados PUB,EV`) |
   | `ADJ` | Awarded | no |
   | `RES` | Resolved | no |
   | `ANUL` | Cancelled | no |

2. **Key CPV codes**: any code starting with **`722`** (IT and programming
   services) or **`720`** (computer services).
3. **Keywords** in the contract title or description (case- and
   accent-insensitive), defined in the `PALABRAS_CLAVE` constant of the script:

   | Group | Terms |
   |---|---|
   | Core | `software`, `desarrollo`, `desarrollo de software`, `programación`, `programador`, `aplicación`, `aplicaciones`, `app`, `web`, `sistema`, `sistemas`, `mantenimiento de sistemas`, `digitalización` |
   | Languages/platforms | `python`, `javascript`, `typescript`, `java`, `php`, `sql`, `mysql`, `postgresql`, `html`, `angular`, `react`, `node`, `django`, `laravel`, `wordpress` |
   | Architecture/deployment | `api`, `api rest`, `backend`, `frontend`, `full stack`, `microservicios`, `devops`, `docker`, `kubernetes`, `cloud`, `saas` |
   | Data and AI | `bases de datos`, `big data`, `inteligencia artificial`, `erp`, `crm` |
   | IT in Spanish | `informatica`, `informaticas`, `servicios informaticos`, `sistemas de informacion` |
   | Other | `móvil`, `móviles`, `interfaz`, `migración de datos` |

   **Generic** words (`sistema`, `sistemas`, `web`, `móvil`, `móviles`,
   `interfaz`, `desarrollo`, `programación`) only count if **there is also** CPV
   720/722: this avoids noise such as «programación cultural» (cultural
   programming) or «sistema de incendios» (fire system).

   In the sources **without CPV** (small contracts and consultations) the
   strict list `PALABRAS_CLAVE_ESTRECHAS` is used = full list − generic −
   ambiguous (`api`, which appears in urban planning codes, and
   `mantenimiento de sistemas`, which appears in machinery). The masculine
   `informatico(s)` was left out on purpose: in titles it usually means
   hardware purchasing («equipos informáticos» = computer equipment).

4. **Exclusions (noise blacklist)**: matches of `licencia de uso microsoft`,
   `licencia microsoft`, `licencias microsoft`, `office365`, `office 365`,
   `microsoft 365`, `compra de impresoras`, `impresora(s)`, `suministro de
   toner`, `toner`, `hardware`, `limpieza`, `mobiliario` are discarded.
5. **Expiry**: tenders whose submission deadline has already passed are
   ignored (unless `--incluir-caducadas`). This does not apply to small
   contracts (published already awarded) or to consultations (they carry no
   date).
6. **Duplicates**: by `origen` + file reference. On TED, by `origen` + title,
   because the same call is republished with a new notice number whenever it
   is modified.

The lists are edited in the *CONFIGURACIÓN GENERAL* section of
`bot_licitaciones.py` (constants `PREFIJOS_CPV`, `PALABRAS_CLAVE`,
`PALABRAS_GENERICAS`, `PALABRAS_EXCLUIDAS_ESTRECHA`, `EXCLUSIONES`).

### Freelancer profile (`--perfil autonomo`)

Designed for bidding **as a freelancer**: no company, no staff and no
consolidated turnover figure. The bot discards three types of barriers:

| Barrier | How it is detected |
|---|---|
| **High budget** | `--importe-max` (75,000 EUR by default). Above that, tenders usually require economic solvency that a recent freelancer cannot substantiate. |
| **Minimum turnover required** | It reads the tender text from the feed and discards those mentioning «volumen anual de negocios» (annual turnover), «cifra de negocios» (turnover figure), «fondo de circulante» (working capital) or «patrimonio neto» (net assets). |
| **Staffing, experience or certifications** | It also discards «plantilla/personal mínimo» (minimum staff), «X años de experiencia» (X years of experience), «contratos similares» (similar contracts), «ISO 9001/27001/14001» and «Esquema Nacional de Seguridad» (National Security Scheme). |
| **TED notices (EU)** | TED only publishes contracts **above the EU thresholds**: large by definition, so they are discarded entirely. |

**What is kept**: small contracts, preliminary consultations, small tenders and
anything without those requirements. Measured on the real feed: 1 in 3 tender
documents mentions turnover and the median budget is 85,000 EUR (only 46 % is
below 75,000 EUR), which is why the filter shrinks the listing quite a bit. In
the console summary you will see the discards `por importe` (by amount) and
`por requisitos de solvencia` (by solvency requirements); in the HTML report,
the requirement chips in red and a purple header notice with the active profile.

> **Important notice**: the feed summarizes the tender document; the **full
> PCAP (PDF)** may additionally require technical solvency, certified
> experience, subcontracting or social clauses. Before bidding, always read
> the tender document from the official link of the tender.

**Also in the web report**: the first time you open
`licitaciones_encontradas.html` the **«Autónomo (programador)»**
(Freelancer (developer)) profile is created with these same criteria
(≤ 75,000 EUR, no solvency barriers, no TED), so the fields appear pre-filled
and you see the same thing as in the JSON. Anyone can delete it and create
their own profiles: see *Search profiles* in the visual report section.

### Rules per source

| Source | Accepted state | CPV required | Keyword list | Expiry |
|---|---|---|---|---|
| Tenders (`643`) | `PUB` (`--estados`) | Yes (depending on `--coincidencia`) | Full | Yes |
| Aggregated (`1044`) | `PUB` | Yes (depending on `--coincidencia`) | Full | Yes |
| Small contracts (`1143`) | `RES,PUB` (`--estados-menores`) | No (CPV **or** keyword) | Strict | No |
| Consultations (`1403`) | `PUB` | No (CPV **or** keyword) | Strict | No (they carry no date) |
| TED (EU) | Calls `cn-*` | No (the API query already filters by CPV) | Full | Yes |

- **Small contracts**: they are published already awarded (hence `RES,PUB`),
  they rarely carry a CPV, so CPV **or** keyword is enough; they are filtered
  with the strict list. If the feed is unavailable a warning is logged and the
  run continues.
- **Preliminary consultations**: notices where the administration consults the
  market **before** tendering (a good early indicator of opportunities). They
  carry neither CPV nor a deadline; they are filtered only with the strict
  list and usually have long titles, which makes them the source with the most
  matches.
- **TED**: public and **anonymous** European Union API (no keys). Query:
  Spanish buyer (`ESP`) + CPV `720*`/`722*` + published within the last
  `--ted-dias` days, with `scope=ACTIVE`. Only **open calls** (`cn-*`) are
  kept; prior notices (`pin-*`), awards (`can-*`) and EU institutions
  (`buyer-legal-type = eu-*`) are discarded. Every notice links to
  `ted.europa.eu/es/notice/-/detail/…`.

### Main source: tenders feed

The historical endpoint
`…/sourcing/licitaciones/PerfilContratante/perfilesContratantes.atom`
currently returns **HTTP 404**. The script keeps the `URLS_FEED` list and, if
the first source does not respond, automatically tries the **official backup
URLs** of the same syndication channel (`sindicacion_643`) published by the
Ministry of Finance:

```
https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom
https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom
```

If PLACSP restores the original URL it will be used again without touching
anything. The other sources (`sindicacion_1044`, `1143`, `1403`) follow the
same pattern with their pair of domains. Each feed is updated **daily** with
the changes from the previous day and splits the entries into pages of 500
(`rel="next"`).

### Outputs

**`licitaciones_encontradas.json` and `.csv`** — one element per tender with
these fields:

| Field | Content |
|---|---|
| `id_expediente` | Identifier of the tender in the PLACSP. |
| `origen` | Source: `licitaciones`, `licitaciones agregadas`, `contratos menores`, `consultas preliminares` or `TED (UE)`. |
| `titulo` | Contract title. |
| `descripcion` | Subject of the contract (project/lots). |
| `organo_contratacion` | Contracting authority (City Council, Ministry, etc.). |
| `importe_estimado_eur` | Estimated total contract amount. |
| `presupuesto_base_eur` | Base budget excluding VAT. |
| `fecha_limite_oferta` | Bid submission deadline (`YYYY-MM-DD HH:MM`). |
| `fecha_actualizacion` | Last update of the entry in the feed. |
| `estado` | CODICE state code (`PUB`, `EV`, …). |
| `cpv` | List of CPV codes of the file. |
| `requisitos` | Requirements detected in the tender document (e.g. «facturación mínima (volumen/cifra de negocios)» = minimum turnover). |
| `criterios` | Reason for the match (CPV / keyword). |
| `enlace` | Direct link to the tender on the PLACSP. |

The **CSV** uses `;` as separator and UTF-8 with BOM (Spanish Excel opens it
with the correct accents); the **JSON** is UTF-8 without escaping accents.

**`licitaciones_bot.log`** — log with the date and time of each run: sources
tried, network errors, pages read, files saved and unexpected errors. It is
the first place to look when the scheduled task finds nothing.

**Visual report (`licitaciones_encontradas.html`)** — self-contained file (no
internet, no server) opened by double click (or with `abrir_resultados.bat`,
which launches it with Google Chrome). It contains **all the results** of the
run (not only those of the bot's profile), so that everyone can filter their
own way:

- **Search box** by title, authority, CPV, criterion or requirement (without
  distinguishing case or accents).
- **Pills per source** (tenders, aggregated, small contracts, consultations,
  TED) to enable or disable each source on the fly.
- **Filters**:
  | Filter | Options |
  |---|---|
  | Amount | minimum – maximum in euros |
  | Deadline | any · open · closes in ≤7 days · ≤30 days · no date · already expired |
  | Updated | any date · today · last 3 days · last 7 days |
  | State | all CODICE states present (Open, Resolved…) |
  | CPV | free text (`722`, `720`, `72224000`…) |
  | Tender requirements | all · no barriers (suitable for freelancers) · no requirements at all · with requirements |
  | Precision | "CPV + keyword only" checkbox |
  | Sort | recommended / deadline / amount / most recent / title, with ↑ ascending or ↓ descending |
- **Search profiles** (see below).
- **Cards** with amount, deadline countdown (red if expired, amber if it
  closes in 10 days or less), CPV, match criteria, tender requirements in red
  and a button to the official link (PLACSP or TED).
- Header with the summary (total, strict matches, open deadlines, closing
  within 7 days) and, if the bot runs with `--perfil autonomo`, the purple
  notice with the applied threshold.
- Automatic light/dark theme and mobile-friendly design.

#### Search profiles (stored in your browser)

Filters can be saved as **named profiles** and reused:

- **The first time** the **«Autónomo (programador)»** (Freelancer (developer))
  profile is created automatically with the bot's configuration
  (`--perfil autonomo`): amount up to €75,000, no solvency barriers and no TED.
  Its fields appear pre-filled.
- **＋ Nuevo** (New) — saves the current filters as a new profile.
- **💾 Guardar** (Save) — updates the selected profile (also, changes to any
  filter are saved automatically while a profile is selected).
- **🗑 Borrar** (Delete) — removes the profile (the current filters stay on
  screen).
- **🧹 Limpiar filtros** (Clear filters) — returns to the default state and
  deselects the profile.
- Everything is stored with `localStorage`: **in your browser, without leaving
  the PC**, and remembered the next day. If you open the HTML in another
  browser or computer, you will have to create your profiles again.

> Difference with the bot: `--perfil` decides what is saved in **JSON/CSV** and
> what the notification announces; the **HTML always carries the full listing**
> so you can explore and create your own profiles.

The HTML is regenerated on every run: it is a snapshot of the day; for history
keep copies of the JSON or use `--prefijo licitaciones_hoy` and rename them by
date.

### Troubleshooting

| Problem | Solution |
|---|---|
| `No se encontró Python` (Python not found) | Install Python 3.10+ with *Add to PATH*, or create the virtual environment: `python -m venv .venv`. |
| `ModuleNotFoundError: ...` | Missing dependencies: `pip install -r requirements.txt` (or activate `.venv\Scripts\activate` first). |
| No notification appears | On Windows 10/11 enable *Settings → System → Notifications*. The task must run "only when the user is logged on". |
| It opens in Opera/Edge instead of Chrome | The bot looks for `chrome.exe` in the registry and in the typical folders; check that Chrome is installed and look in the log for the line «Abriendo el informe con Google Chrome». |
| The task does nothing | Look at `licitaciones_bot.log`; check the path of the `.vbs` in *Actions* and that `ejecutar_bot.bat` is in the same folder. |
| `HTTP 404` on the feed | This is the expected behaviour: the official backup URL is used automatically. |
| TED API error | It retries 3 times; if it fails, TED is skipped and the other sources keep working (see the log). |
| Network error / timeout | The script retries 3 times with increasing backoff and, if it still fails, logs it and raises an error notification without blocking the run. |
| Weird characters in the console | The `.bat` already runs `chcp 65001`; in your own terminal use Windows Terminal or switch the font to *Consolas* / *Cascadia Mono*. |
| I only want CPV + keywords | `python bot_licitaciones.py --coincidencia cpv-y-palabras` |

## Deployment

- **100 % local run**: no server, no database, no cloud deployment; everything
  runs on the PC and only writes files to its own folder.
- The way to "deploy" it for daily production is the **Windows Task
  Scheduler**: `Task Scheduler → ejecutar_silencioso.vbs → ejecutar_bot.bat →
  bot_licitaciones.py`, with no popping windows.

  1. Manual test first: `ejecutar_bot.bat` must show the table and create
     `licitaciones_encontradas.json/.csv`. (On double click the window stays
     open waiting for a key press; that does not happen from the `.vbs`.)
  2. In Task Scheduler, *Create Task…* (not "Basic Task"):
     - *General*: name `Bot Licitaciones Software`; "Run only when user is
       logged on" enabled (essential for the notification).
     - *Triggers*: daily at the time you prefer (e.g. 09:00).
     - *Actions*: action "Start a program" with
       `C:\Windows\System32\wscript.exe`,
       arguments `"C:\web2026\licitaciones_bot\ejecutar_silencioso.vbs"` and
       "Start in" `C:\web2026\licitaciones_bot`. Source flags go in `BOT_ARGS`
       of the `.bat`; only write arguments in the task if you want it to use
       different ones.
     - *Conditions*: disable "Start the task only if the computer is on AC
       power" on laptops.
     - *Settings*: "Run task as soon as possible after a scheduled start is
       missed" and "Stop the task" (e.g. after 1 hour) if it is still running.
  3. Check: the run takes about 30–60 seconds; review the date of the JSON,
     `licitaciones_bot.log` and the task history.

## Development tools

- **Lint with `ruff`**: `ruff check bot_licitaciones.py`. It is installed in
  the `.venv` (not part of `requirements.txt`); its cache is stored in
  `.ruff_cache/`.
- **Tests**: none yet. `pytest` is the natural candidate for the filtering
  logic (CPV, keywords, noise blacklist, deduplication and the freelancer
  profile); for now validation is done with real runs over the feed.

## Status

- Personal local tool in daily use; under Git version control with a remote at
  `JorgeMantinan/licitaciones-bot` (branch `main`), but without automated
  tests and without CI (it is validated with real runs over the feed).
- Compatible with Python 3.10+; `plyer` is optional in practice (without it
  everything still works, just without the desktop notification).
- The data comes from a public, reusable feed of the Spanish Central
  Government (PLACSP / open data); use it in accordance with the public
  information reuse regulations. This tool does **not replace** the official
  consultation nor bid submission on the platform.
