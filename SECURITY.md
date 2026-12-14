# Security

ESResearch is a local, loopback-only research workbench. Do not deploy the packaged server on a public interface or share its launch ticket. Keep the host browser and operating system updated.

Report suspected vulnerabilities privately through the repository's Security → Report a vulnerability feature, if enabled. If that feature is unavailable, request a private reporting channel from the maintainer without publishing exploit details or sensitive records. Include the affected version, a minimal safe reproducer, prerequisites and impact. Never include actual session tokens or unpublished datasets. The maintainer should enable private vulnerability reporting before public release.

The original RC2 dependency assessment cleared 19 previously recorded advisory ranges. This was a dated package-level check, not a security certification. Consult the current release notes and dependency inventory. Do not weaken request, path or token checks to work around installation issues.
