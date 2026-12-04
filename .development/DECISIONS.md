# Recovery decisions

- Use local Python 3.12 with the existing pinned native and engine manifests. Keep the existing Windows startup available.
- Use the reference archive and its manifest for byte verification. The checked-out source has newline normalization.
- Investigate native visual parity against the approved reference. Port 8765 remains migration infrastructure.
