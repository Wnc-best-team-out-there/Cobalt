# Repository Guidelines

## Project Structure & Module Organization
Cobalt is a Python terminal toolkit for website mapping, Selenium replay, and optional AI planning.

- `bin/main.py`: launcher and dependency setup.
- `bin/Engine/Utils/Core/`: scanners, browser control, planning, recording, storage, and menu orchestration.
- `bin/Engine/Utils/loader.py` and `drone_c2_loading.py`: terminal animation code and embedded media.
- `tests/`: regression tests; create temporary fixtures within tests.
- `bin/Log/Settings/`: configuration. Generated plans, recordings, and results go under ignored `bin/SavedMaps/`.

## Build, Test, and Development Commands
Use Python 3.13, the tested application environment. Run these PowerShell commands from the repository root:

```powershell
py -3.13 -m venv .venv                          # Create the environment
.venv\Scripts\python.exe -m pip install -r requirements.txt # Install dependencies
.venv\Scripts\python.exe bin/main.py           # Launch the terminal application
.venv\Scripts\python.exe -m unittest discover -s tests -v   # Run regression tests
```

On macOS/Linux, create the environment with `python3.13` and use `.venv/bin/python`. There is no separate build step. Browser workflows require Chrome; the automated suite requires neither a browser nor an AI service.

## Coding Style & Naming Conventions
Use four-space indentation and match the surrounding module. Core modules, classes, methods, and local variables generally use PascalCase, such as `LocalProjectScanner.Scan` and `ProjectPath`; private helpers start with `_`. Tests and animation helpers use snake_case. Preserve existing JSON keys such as `source_analysis`. No formatter or linter is configured; avoid unrelated formatting changes.

## Testing Guidelines
Use standard-library `unittest` in `tests/test_*.py`, with descriptive `test_<behavior>` methods. Use `tempfile.TemporaryDirectory` for filesystem fixtures and `unittest.mock.patch` for input, startup, and external interactions. Add regression coverage for changed behavior, especially recursive scanning, storage, scenario generation, and menu flows. No numeric coverage threshold is configured. Run the full suite before submitting changes.

## Commit & Pull Request Guidelines
Recent commits use short imperative subjects, for example `Add recursive scan reporting and project README`; `[verified]` appears once rather than consistently. Keep commits focused. Pull requests should describe the behavior change, link relevant issues, and report validation commands and results. Include terminal screenshots or captured output for interface changes; update `README.md` when usage changes.

## Security & Configuration
Keep API keys in `COBALT_AI_API_KEY`. Exclude local AI settings, virtual environments, saved recordings, plans, results, and failure screenshots from commits. Review metadata sent to hosted AI endpoints and use authorized test sites for browser execution.
