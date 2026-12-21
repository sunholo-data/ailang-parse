# Security Policy

## Reporting a Vulnerability

Please do **not** report security vulnerabilities through public GitHub issues.

Report vulnerabilities privately using either:

- **GitHub Private Vulnerability Reporting:** via the repository's **Security** tab (`https://github.com/sunholo-data/ailang-parse/security/advisories/new`)
- **Email:** `docparse@sunholo.com`

Please include:

- Affected version, commit SHA, or hosted endpoint
- Steps to reproduce or a minimal proof-of-concept file (without confidential or client data)
- Impact assessment (e.g., local CLI, WASM browser demo, SDK, or hosted API)

## Response Process

Holosun ApS (CVR 44324687, Denmark) maintains AILANG Parse and will:

- Acknowledge reports within 3 business days
- Triage severity and confirm scope
- Coordinate remediation and responsible disclosure timing with the reporter

## Scope & Supported Versions

Security fixes are applied to the latest released minor version (`main` / latest tag on GitHub, PyPI, npm, Go module, and AILANG registry).

Note on execution boundaries:

- **Deterministic local CLI & WASM demo:** run locally with zero telemetry and no network access unless the user explicitly invokes `--ai` or the hosted API.
- **Optional external tools:** PDF backends (`pdftotext`/`poppler`, `docling`, `liteparse`, `rapidocr`), LibreOffice (`soffice`), and optional `dwg2dxf` execute as separate OS subprocesses only when invoked.
- **Hosted API:** EU-hosted (`europe-west1`); see [docs/privacy.html](docs/privacy.html) and [docs/terms.html](docs/terms.html) for data handling and sub-processors.
