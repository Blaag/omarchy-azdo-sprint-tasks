# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

## Reporting A Vulnerability

Please use GitHub's private vulnerability reporting for this repository rather
than opening a public issue. Include the affected version, reproduction steps,
impact, and any suggested mitigation.

Do not include PATs, organization details, work-item content, home-directory
paths, or other private data in a report.

## Security Model

Omarchy plugins execute unsandboxed with the desktop user's privileges. Review
the source before enabling the plugin.

This plugin:

- keeps the PAT in Secret Service and reads it only for an API request;
- requests only the documented Azure DevOps **Work Items: Read** scope;
- passes process values as argument arrays without shell evaluation;
- encodes URL segments and escapes values inserted into WIQL strings;
- bounds API response size and batches work-item detail requests;
- opens only task URLs constructed from `https://dev.azure.com`; and
- includes no telemetry or third-party application service.
