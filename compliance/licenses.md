# License policy
All first-party code EUPL-1.2. Review exact versions and transitive dependencies before adoption. Permissive OSI licenses (MIT, BSD, Apache-2.0) require preservation of notices and compatibility review; copyleft requires case-specific review. Deny unknown, noncommercial and non-OSI source-available software by default. Separate optional proprietary hardware SDKs installed by operators; no unreviewed redistribution. Models, datasets and adapters have independent license policies. Record SPDX identifiers, notices, provenance and SBOM before release. Bootstrap uses only standard C++ and CMake; no bundled third-party runtime.

## Optional directory authentication

The LDAPS adapter invokes the system OpenLDAP ldapwhoami executable in a separate process. No OpenLDAP binary or source is embedded. Record the exact distribution package, license notices and dependencies in the deployment inventory before enabling it. External identity services have separate operator terms. OIDC and OAuth adapters use Node built-ins.

## Optional document rendering

The Documents plugin uses Python standard-library XML, ZIP and binary output. No office application, JavaScript document runtime or font file ships with the plugin. Western European PDF output references standard Helvetica faces. For additional characters the plugin can load the distribution Pycairo binding and use the system Cairo library and DejaVu Sans. Local verification used Pycairo 1.27.0. Its distribution notice offers LGPL-2.1-only or MPL-1.1. Review the installed library, font embedding terms, notices and transitive dependencies for each target distribution before deployment. No Cairo or font binaries are included in StratoTensor packages. LibreOffice and Poppler were used for independent local verification.

## Local retrieval

The bilingual glossary and PPMI learner are original EUPL-1.2 work. They add no third-party packages or downloaded weights. Operators must independently review corpus rights, vector provenance, license terms, notices and redistribution rights before provisioning a custom model. Keep a digest and inventory for each deployment. The small test sentences are original synthetic examples.

## Portable GPU trial

The portable kit ships first-party source, CPU binaries and no vendor SDK, firmware, driver or model weights. HIP and CUDA device modules are built locally using the operator's separately installed tools on matching targets. The CUDA path uses an optional proprietary platform SDK. Review the exact SDK, compiler, linked runtimes, EULA, driver, hardware support and redistribution terms before any redistribution of a local GPU build. No vendor binary is approved for release by this experiment. Use the CPU mode to avoid the optional toolchains.

## Optional offline MoE experiments

The first-party CPU CLI uses an operator-installed NumPy (tested with 2.3.5, BSD-3-Clause). CI tests that exact version in an isolated environment. No NumPy wheel or numerical library is redistributed. Keep the distribution notices and review the actual BLAS, compiler runtimes and transitive licenses in the deployment inventory before enabling the CLI. The managed trainer remains standard-library only. Qwen4 model and GGUF cards identify Apache-2.0. Weights remain separate downloads subject to independent review. See [model and dataset notes](../docs/moe.md).

## External consensus lab

The cluster test extracts Ubuntu 24.04's authenticated etcd-server package on a disposable runner. It executes the upstream [etcd](https://github.com/etcd-io/etcd/blob/main/LICENSE) service (Apache-2.0) as separate processes over its JSON gateway. No server, client library or package source is vendored or included in Studio. Review distribution notices, transitive software inventory, patch level and support status independently before deployment.

## CI secret scanning

Bootstrap downloads the standalone [Gitleaks 8.30.1 release](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1) for Linux x86-64 and verifies its archive SHA-256 before extraction. It runs in a separate process under the upstream [MIT license](https://github.com/gitleaks/gitleaks/blob/v8.30.1/LICENSE). No scanner binary or linked dependency is included in Studio, installers or published source archives. Recheck the license, upstream release and checksum together when updating the tool.

## Virtual qualification inventory (26 December 2026)

The disposable speech test uses PocketSphinx 5.1.1 on CPython 3.13 x86-64, a pinned wheel and a digest-checked test utterance from its source archive. Preserve upstream and acoustic model notices. The optional SearXNG package carries upstream source, license and pip inventory. The [metadata check](virtual_checks.py) covers its 35 wheel pins and the speech wheel. It rejects missing hashes, changed versions, unavailable or withdrawn wheels, unrecognized license metadata and active advisory records. It handles the certifi MPL declaration, the dual python-dateutil declaration and the isodate BSD classifier separately. Stable review must include linked libraries, data, notices and optional components.

Ubuntu test runners provision QEMU, BusyBox, Python, the kernel and Vulkan. These components, temporary VM images and test credentials stay on the disposable runner. The Metal build uses Apple's operator-installed frameworks. No system SDK, third-party model or speech recording is added to the portable archives.

La verifica tecnica esamina versioni, impronte, licenze dichiarate e avvisi per i pacchetti Python fissati. La revisione per la stabile comprende codice nativo, dipendenze indirette, dati, licenze e avvisi da distribuire. Immagini delle VM, chiavi di prova, modello acustico e registrazione rimangono nel laboratorio.
