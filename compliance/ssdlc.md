# Secure development
AgID secure software development guidance is a design requirement, not a certification claim. Maintain threat model, requirements traceability, code review, least privilege, security tests, SAST/SCA, fuzzing, SBOM, signed artifacts, vulnerability response and privacy controls. Baseline threats: untrusted models/documents, prompt injection, memory exhaustion, cross-tenant leakage, malicious tools, dependency compromise, unsafe GPU access. Fail closed on invalid input. No telemetry by default. Release gates must include security, licensing, accuracy and hardware benchmarks. Current bootstrap has bounds checks and sanitizer CI configuration; broader controls pending. Reference https://www.agid.gov.it/

## Preview evidence

The native preview workflow validates eight packages per architecture and format with [packaging/evidence.py](../packaging/evidence.py). Review scope and verification limits in [distribution](../docs/distribution.md). The [cluster lab](../apps/cluster/quorum.mjs) exercises stale completion, isolation and quorum loss. OCI tests drop capabilities and run the native HTTP and managed document suites with synthetic local data. Release signing, independent provenance verification, dependency vulnerability review and real-device gates remain separate requirements.

## Reproducing technical checks / Riproduzione delle prove

The Bootstrap assurance job runs `python3 -IB compliance/test_virtual_checks.py` and `python3 -IB compliance/virtual_checks.py` from a clean checkout. Node, Python 3.12, OpenSSL and network access to PyPI are needed. The JSON receipt contains the Git revision, source hashes and test IDs, wheel digests, declared licenses and active advisory status. Missing or skipped tests fail. Only public package names and exact versions are sent to PyPI. The receipt is time-sensitive because advisory information changes. Separate jobs run credential scans, sanitizers, isolated recovery and signed preview tests.

| Threat | Control in the report | Evidence |
|---|---|---|
| Stale grants or reused sessions | authentication-and-revocation | Account, MFA and expiry regressions |
| Cross-account data exposure | private-data-and-export | Workspace, deletion, quotas and shared links |
| Unsafe external fetch | web-egress-and-redirects | DNS, redirect policy and credential filtering |
| Misattributed text | source-scope-and-integrity | Exact offsets, conflict and authorization |
| Unsafe restoration | restore-and-audit | Atomic failure, tamper detection and recovery |
| Active document content | document-escaping-and-bounds | Structured exports and literal cells |
| Resource exhaustion | subprocess-limits | Limit enforcement and startup errors |
| Embedded credentials | credential-handling | Scanner regression tests and dedicated CI scan |

Il riepilogo JSON collega otto aree di rischio ai singoli test eseguiti. Verifica inoltre metadati, impronte, licenze dichiarate e avvisi delle versioni Python elencate. Le prove tecniche non costituiscono una certificazione AgID. Per la stabile restano obbligatorie la revisione indipendente e la verifica dell'ambiente produttivo.
