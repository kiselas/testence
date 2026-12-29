# Support and compatibility

The Testence stable core supports isolated Chromium replay with pytest, local evidence,
reviewed UI checks and CI assurance. The CI matrix covers Windows, Linux and
macOS on Apple Silicon, Python 3.10 and 3.12, and the Playwright-bundled Chromium
browser. `0.1.0a2` is the first release with macOS receipts. Intel macOS,
Firefox, WebKit, mobile, hosted dashboards and production-data handling are outside the
current support promise.

Allure and TestOps integrations are experimental. Agent authoring, attached
sessions, browser reuse and parallel scheduling remain opt-in workflows.
The stable core makes no guarantee about performance on a specific machine,
flake rates, external adoption or vendor interoperability. See the
[release profile](release/README.md) and [migration guide](docs/en/upgrading.md).

Published alphas receive no backported fixes. Starting with `0.1.x`, the
latest patch of the current minor receives bug and critical security
fixes until 90 days after the next minor release. `0.x` releases may change Python APIs,
but a breaking change requires a changelog entry and migration instructions. Public
JSON schemas keep explicit versions; readers either preserve a documented legacy
adapter or reject an unsupported version with a typed error.

Use GitHub Issues for reproducible bugs and feature proposals. The maintainer and
support owner is `@kiselas`; CODEOWNERS requires that account for repository review.
Security reports follow [SECURITY.md](SECURITY.md) and must never be posted as public
issues. Response targets are seven days for acknowledgement and 30 days for a triage
decision. Best-effort community support has no guaranteed response time.

For rollback from 0.2.0 to 0.1.0, pin `testence==0.1.0` using the
[recorded wheel digest](release/manifest-v0.1.0.json) and restore the project's
previous plan, quality configuration and agent locks together. Keep the original
evidence. Re-run the suite before comparing assurance across versions.
