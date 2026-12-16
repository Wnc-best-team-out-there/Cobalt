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
| **Optional AI planning** | Accepts pasted Codex TOML/JSON configuration, uses the Responses API or Chat Completions, and accepts pasted JSON test plans. |
| **Automatic test coverage** | Builds cases for every discovered form, button, link, and input, including missing fields, invalid values, and field combinations. |
| **Word reports** | Writes native `.docx` tables with Test ID, Test name, Test description, and Overall test, then updates them with execution evidence. |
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

Source scanning does not build projects, run development servers, or evaluate JavaScript. HTML/HTM files become local page maps; supported framework sources containing form/control markup also contribute source-only maps. These are approximate inventories, not rendered pages. Other supported files contribute literal route hints. Framework detection does not resolve file-based or dynamic routes. For React, Next.js, Vue, or other runtime-driven applications, start the application yourself and supply its running URL, or use the **live website scan** for rendered coverage.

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
| **8** | Export a saved plan and its latest results as a Word document. |
| **0** | Exit. |

Every discovered form and control gets generated scenarios automatically. Scope budgets of **20** (compact), **60** (standard), or **200** (deep) limit optional AI additions; the budget expands to retain all generated form/control cases. A report states when optional AI cases were omitted. Discovery still depends on the pages and states actually scanned.

After a scan, Cobalt saves the JSON plan and a Word report automatically, then offers to run the plan with Selenium immediately. Open the plan later through menu **3** to run all or selected cases, export Word again, or request source review without a browser.

Forms receive all-empty, valid-data, invalid-data, required-field omission, and individual-field combination cases. Login forms additionally receive empty credentials, username-only, password-only, supplied valid-account, and designated nonexistent-account cases. Buttons and links receive click journeys; other inputs receive appropriate fill/select/toggle checks. This applies to contact, search, registration, settings, and other discovered interfaces, not only login pages.

### Results and Word output

Reports are written to `bin/SavedMaps/reports/<plan-name>.docx`. Each row contains **Test ID**, **Test name**, **Test description** (steps and expected outcome), and **Overall test** (status and evidence). The report refreshes after execution and preserves the latest result for each case after selected reruns.

- **Passed:** Selenium observed the scenario's assertions succeeding.
- **Failed:** a browser action or expected assertion failed; this is not hidden by source fallback.
- **Reviewed:** Selenium could not start, a running URL was unavailable, or source review was requested. The report records source evidence and limitations; it does not claim the test passed.
- **Unverified:** an action completed, but its expected effect could not be established. Provide a success CSS selector or exact success URL for form outcomes; unknown button effects need a specific assertion in an AI/pasted plan.
- **Blocked:** required data, such as a valid test account or upload fixture, was unavailable.

Use a test account for positive login cases. Cobalt prompts for credentials at execution time, or reads `COBALT_TEST_USERNAME` and `COBALT_TEST_PASSWORD`. Empty-password tests stay empty; they do not prompt for a password. Runtime credentials are excluded from saved steps and Word reports. Programmatic callers can supply per-form outcome rules through the `Runtime["forms"]` dictionary, keyed by form CSS selector.

### Optional AI configuration

Choose menu **6** and paste a Codex `config.toml` block or enter the settings manually. Finish multiline pastes with `.end` on its own line. The default endpoint is `https://api.openai.com/v1` and the default wire format is `responses`. Enter a model ID available to your API account; no model is assumed.

Example configuration (replace the model placeholder):

```toml
model = "YOUR_CODEX_MODEL_ID"
model_provider = "my_provider"

[model_providers.my_provider]
name = "My API provider"
base_url = "https://api.openai.com/v1"
wire_api = "responses"
env_key = "COBALT_AI_API_KEY"
```

Cobalt reads the model, selected provider, base URL, wire API, and API-key environment variable from this configuration. It makes normal API requests; it does not execute Codex commands or reuse a Codex/ChatGPT login session. Use `wire_api = "chat"` for a Chat Completions compatible provider, such as a local server at `http://localhost:11434/v1`. Existing Chat Completions settings continue to work.

Paste an API key into the hidden prompt to use it for the current session, or set the configured environment variable. A pasted `experimental_bearer_token` or JSON `api_key` is also kept in memory rather than saved. If the endpoint is OpenAI, `OPENAI_API_KEY` is accepted as a fallback.

For hosted services, set the API key in the process environment:

```powershell
# PowerShell
$env:COBALT_AI_API_KEY = "your-api-key"
```

```bash
# macOS / Linux / Git Bash
export COBALT_AI_API_KEY="your-api-key"
```

Non-secret AI settings are saved to `bin/Log/Settings/AI.json`. AI requests send discovered page/form/control metadata, routes, source filenames, and the planning request to the configured endpoint. Use a local endpoint or review the data before using a hosted provider. An API failure is shown in the report and retains generated baseline tests.

At scan time, choose **A** for an API-generated plan or **P** to paste an existing JSON test plan. Pasted scenarios are validated and merged with the automatic form/control cases. The supported shape is:

```json
{
  "summary": "Check the contact form and navigation",
  "scenarios": [{
    "name": "Contact form blocks an empty email",
    "description": "Submit the form with no email address",
    "expected_results": ["Required-field validation is visible"],
    "steps": [
      {"action": "navigate", "url": "http://localhost:3000/contact"},
      {"action": "fill", "selector": "#email", "value_source": "empty"},
      {"action": "submit", "selector": "#contact"},
      {"action": "assert_validation", "selector": "#contact"}
    ]
  }]
}
```

Other supported steps include `click`, `select`, `check`, `assert` (visible element/expected text), `assert_value`, `assert_url`, `assert_interaction`, and `assert_outcome`. Outcome assertions specify `expectation: "accepted"` or `"rejected"` and can include `expected_selector` or `expected_url`. Shell commands and arbitrary scripts are rejected. A scenario without a final assertion remains unverified.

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

Generated maps, Word reports, plans, recordings, results, local AI settings, and virtual environments are excluded from Git. Treat saved plans and recordings as potentially sensitive; they may contain website content, URLs, and non-password field values.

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

Additional regression tests cover Codex configuration, both API wire formats, paste validation, complete form/control coverage, Word packaging, credential redaction, and honest static fallback. To run the optional real Chrome integration test against an isolated local HTTP fixture:

```powershell
$env:COBALT_RUN_BROWSER_TESTS = "1"
.venv/Scripts/python.exe -m unittest discover -s tests -p test_browser_workflow.py -v
```

The fixture checks two login forms against a local account endpoint, a contact form, navigation, and input/toggle controls. It does not contact a hosted AI provider or use real accounts.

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
