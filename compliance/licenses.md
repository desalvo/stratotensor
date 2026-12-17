# License policy
All first-party code EUPL-1.2. Review exact versions and transitive dependencies before adoption. Permissive OSI licenses (MIT, BSD, Apache-2.0) require preservation of notices and compatibility review; copyleft requires case-specific review. Deny unknown, noncommercial and non-OSI source-available software by default. Separate optional proprietary hardware SDKs installed by operators; no unreviewed redistribution. Models, datasets and adapters have independent license policies. Record SPDX identifiers, notices, provenance and SBOM before release. Bootstrap uses only standard C++ and CMake; no bundled third-party runtime.

## Optional directory authentication

The LDAPS adapter invokes the system OpenLDAP ldapwhoami executable in a separate process. No OpenLDAP binary or source is embedded. Record the exact distribution package, license notices and dependencies in the deployment inventory before enabling it. External identity services have separate operator terms. OIDC and OAuth adapters use Node built-ins.
