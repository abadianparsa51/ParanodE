# Workspace storage and recovery

The PA OS service keeps the project database under `PAOS_DATA`. The Windows development launcher continues to use `.work` by default. The Debian Live image uses the kiosk user's `~/.local/share/pa-os` inside the persistent home. See the live image instructions for provisioning a persistence volume.

| Workspace item | Location under `PAOS_DATA` |
| --- | --- |
| Projects, layout, scenario, package locks, revisions, source drafts, installed scenario packages, device and deployment history | `projects.sqlite` |
| Firmware images and manifests | `artifacts/` |
| Trusted scenario publisher keys | `scenario-keys/` |
| Workspace configuration files when present | `config/` |
| Last deployment job status and log | `last-job.json` |
| Recovery snapshots | `recovery/` |

PA OS runs a transactional migration on existing SQLite files. WAL mode and full synchronization protect committed transactions. Each workspace allows one PA OS service instance. On restart the service marks interrupted deployment attempts failed so their history reflects the absence of runtime verification.

Open **System Manager** to see capacity, database health and local backups. Creating a backup preserves the committed SQLite state, settings in `config/`, stored firmware artifacts, trust keys and the last job log. A backup can also be copied to separate storage using the download action. Browser profiles, the firmware compiler cache, system installation files and older backups are outside this archive.

To create a backup from the command line, use the workspace Python environment. Run this CLI while the service is stopped so build artifacts and the job log are stable. The destination is printed as a filename under `recovery/` in the selected workspace.

```sh
python -m engine.storage status --data "$HOME/.local/share/pa-os"
python -m engine.storage backup --data "$HOME/.local/share/pa-os"
```

Restore into a new directory whose parent already exists. PA OS validates the archive paths, hashes and SQLite integrity, then publishes the staged directory. Existing workspaces remain in place. On Windows replace the example paths and use `.venv\Scripts\python.exe`.

```sh
python -m engine.storage restore /path/to/backup.zip "$HOME/paos-restored"
PAOS_DATA="$HOME/paos-restored" python -m engine.server
```

On the installed Live image, run the storage commands from `/opt/pa-os` using `./venv/bin/python`. To verify a separate restored copy with the kiosk service still using its own port, set `PAOS_PORT=8766` for the restored service. Inspect the recovered projects and device history before selecting it as the active data directory.
