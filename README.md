<div align="center">

# Cobalt

### Map your website. Build a test plan. Replay the journey.

A terminal-based website testing toolkit for local projects and live sites,
powered by Selenium with optional AI-assisted planning.

![Python](https://img.shields.io/badge/Python-3.13%20tested-3776AB?style=flat-square&logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Browser-Selenium-43B02A?style=flat-square&logo=selenium&logoColor=white)
![Recursive scanning](https://img.shields.io/badge/Scanning-Recursive-2563EB?style=flat-square)
![Interface](https://img.shields.io/badge/Interface-Terminal-111827?style=flat-square)

[Quick start](#quick-start) · [Folder scanning](#recursive-folder-scanning) · [Usage](#using-cobalt) · [Development](#development)

</div>

---

## What Cobalt does

| Capability | Details |
| --- | --- |
| **Recursive project discovery** | Reads supported website files in the selected folder and its subfolders, preserving relative paths. |
| **Nested framework detection** | Inspects `package.json` files across the scanned tree, including nested applications. |
| **Live website mapping** | Uses a visible Chrome browser to inspect rendered pages, links, forms, and interactive elements. |
| **Test-plan generation** | Creates compact, standard, or deep sets of scenarios from discovered pages and controls. |
| **Record and replay** | Captures browser interactions and lets you select, edit, reorder, and replay recorded steps. |
| **Optional AI planning** | Connects to an OpenAI-compatible endpoint; traditional planning remains available without AI. |
| **Local JSON storage** | Keeps plans, recordings, and execution results on disk. |

> Use Cobalt only on websites you own or have permission to test. Review generated scenarios before execution: clicks and form submissions can change real data.

## Quick start

Python 3.13 is the tested full-application environment. Browser features also require Google Chrome. Selenium manages the Chrome driver; the first launch may need network access.

### Windows

From the project root:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe bin\main.py
```

### macOS / Linux

With Python 3.13 installed:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bin/main.py
```

The launcher reuses a project `.venv` when present and attempts to install missing packages. Explicit installation using the commands above is recommended so dependencies go into the intended interpreter.

## Recursive folder scanning

Choose **2 — Scan a local website or project folder**, then give Cobalt the parent directory. You do not need to select each subfolder separately.

```text
my-website/                  ← select this folder
├── index.html               → /
├── pages/
│   └── contact.html         → /pages/contact
├── apps/
│   └── storefront/
│       ├── package.json     → framework detection
│       └── index.html       → /apps/storefront
└── node_modules/            → skipped
```

The scan discovers HTML pages, forms, links, interactive elements, and literal routes in supported source files. Results include the scanned file list, visited subfolder list, counts, and detected frameworks. The terminal summary displays source-file and subfolder counts.

| Scan rule | Behavior |
| --- | --- |
| Supported sources | `.html`, `.htm`, `.js`, `.jsx`, `.ts`, `.tsx`, `.vue`, `.svelte`, `.php`, `.css` |
| Framework metadata | Reads root and nested `package.json` files; manifests are not included in the source-file count. |
| Excluded folders | `.git`, `node_modules`, `.next`, `dist`, `build`, `coverage`, `.venv`, `venv`, `__pycache__` |
| File-size limit | Source files larger than 3,000,000 bytes are skipped. |
| Paths and ordering | Relative paths use `/`, with deterministic directory and filename traversal. |
| Directory count | Counts visited subfolders, including empty folders; excludes the selected root. |

### Source-only scan (no browser)

Answer **n** to “Use Selenium to inspect rendered HTML too?” to scan without starting Chrome.

You can also use the scanner directly from Python, with the project root on the import path:

```python
from bin.Engine.Utils.Core.LocalProjectScanner import LocalProjectScanner

site = LocalProjectScanner().Scan("path/to/my-website")
print(site["routes"])
print(site["source_analysis"]["files"])
print(site["source_analysis"]["directories"])
print(site["source_analysis"]["frameworks"])
```

### Static-analysis limits

Source scanning does not build projects, run development servers, or evaluate JavaScript. Only HTML/HTM files become local page maps; other supported sources contribute literal route hints. Framework detection does not resolve file-based or dynamic routes. For React, Next.js, Vue, or other runtime-driven applications, start the application yourself and use the **live website scan** against its local URL for rendered coverage.

Rendering local HTML uses `file://` URLs, so server-dependent scripts, APIs, and assets may not behave as they do on a running site. Generated scenarios are a starting point for review, not proof of application correctness.

## Using Cobalt

| Menu | Action |
| --- | --- |
| **1** | Scan a live website. |
| **2** | Scan a local folder and its subfolders. |
| **3** | Open a saved test plan and execute all or selected scenarios. |
| **4** | Record interactions in Selenium. |
| **5** | Edit, reorder, select, and replay recorded steps. |
| **6** | Configure the AI endpoint, model, and timeout. |
| **7** | View saved plans and results. |
| **0** | Exit. |

Coverage scopes cap generated scenarios at **20** (compact), **60** (standard), or **200** (deep). A larger scan can discover more pages than its scenario cap covers.

### Optional AI configuration

Choose menu **6** to set an OpenAI-compatible endpoint and model. The default endpoint is `http://localhost:11434/v1`; a model must be configured before AI planning can run.

For hosted services, set the API key in the process environment:

```powershell
# PowerShell
$env:COBALT_AI_API_KEY = "your-api-key"
```

```bash
# macOS / Linux / Git Bash
export COBALT_AI_API_KEY="your-api-key"
```

AI settings are saved to `bin/Log/Settings/AI.json`; the API key is read from the environment rather than saved by the planner. AI requests send discovered page metadata, routes, and the planning request to the configured endpoint. Use a local endpoint or review the data before using a hosted provider.

## Project layout

```text
Cobalt/
├── README.md
├── requirements.txt
├── bin/
│   ├── main.py                        # Application launcher
│   ├── Engine/Utils/
│   │   ├── Core/
│   │   │   ├── LocalProjectScanner.py # Recursive local source analysis
│   │   │   ├── LiveWebsiteScanner.py  # Rendered website discovery
│   │   │   ├── WebsiteTestingMenu.py  # Terminal controller
│   │   │   ├── TestPlanGenerator.py   # Scenario generation
│   │   │   ├── TestPlanExecutor.py    # Browser execution
│   │   │   └── ...                    # Browser, recording, AI, storage
│   │   └── loader.py                  # Startup animation
│   ├── Log/Settings/                  # Local configuration
│   └── SavedMaps/
│       ├── test_plans/                # Generated plans
│       ├── recordings/                # Recorded interactions
│       └── results/                   # Execution result storage
└── tests/                             # unittest regression suite
```

Generated maps, plans, recordings, results, local AI settings, and virtual environments are excluded from Git. Treat saved plans and recordings as potentially sensitive; they may contain website content, URLs, and non-password field values.

## Development

Run the regression suite from the project root after installing dependencies:

```powershell
# Windows
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```bash
# macOS / Linux
.venv/bin/python -m unittest discover -s tests -v
```

Tests cover nested source discovery, relative routes and paths, excluded dependency folders, nested framework manifests, malformed manifests, menu-to-storage integration, scenario generation, sensitive-field detection, storage, and sequence editing. The automated suite does not require a browser or an AI service.

## Troubleshooting

- **Chrome does not start:** confirm Chrome is installed and Selenium can download or locate a compatible driver. Choose source-only scanning when you do not need browser rendering.
- **No local pages found:** check the supported extensions and exclusions. Source-only framework projects may expose route hints without HTML pages; use a running local site for rendered discovery.
- **AI planning is unavailable:** verify the endpoint and model in menu 6. Traditional scenarios are retained when the AI request fails.
- **Dependency installation fails on a new Python release:** use a Python version supported by NumPy and OpenCV wheels. The full setup was exercised with Python 3.13.
- **A folder is not being scanned:** inspect `LocalProjectScanner.SkipFolders`; build output and dependency folders are intentionally excluded.

---

<div align="center">
<sub>Cobalt · Local-first website mapping and browser test planning</sub>
</div>
