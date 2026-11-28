# Offline signed scenarios

The scenario package contains a schema-1 project, hardware package hashes, an identifier and version, and an Ed25519 signature. It carries no executable driver code. Installations accept only signer fingerprints explicitly enrolled in the local workspace.

On a publishing workstation with OpenSSL, generate an Ed25519 key pair and keep the private file on that workstation. Export a project using Board Manager. Sign the export with the SDK.

```sh
openssl genpkey -algorithm ED25519 -out signer-private.pem
openssl pkey -in signer-private.pem -pubout -out signer-public.pem
python -m engine.scenario_packages sign pa-os-project.json signer-private.pem proximity.scenariopkg --id proximity --version 1.0.0
```

On the receiving workstation, verify the public key with the publisher and explicitly enroll it. Use the same `PAOS_DATA` directory as the running service.

```sh
python -m engine.scenario_packages trust-key signer-public.pem
```

Choose **Install signed scenario** in Workspace Overview. The installed version appears in the template list. When two versions are installed, selecting the earlier template creates a new project from that version. Every new project starts with unchecked wiring approvals and follows the normal deployment checks.
