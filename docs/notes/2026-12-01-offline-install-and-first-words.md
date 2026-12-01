# Note: offline install (AC-03) and first words (AC-04) on a clean Windows 11 VM

From: Andrea (backend), 2026-12-01. Build: CI artifact of the `chat/what-the-model-is-sent` branch
(AIOS 0.1.0, unsigned).

## Machine

Clean Windows 11 VM (libvirt), 8 GB memory, 4 cores of an i9-12900H, no GPU (QXL display only),
standard local user. It stands in for the 8 GB CPU-only fleet machine; the fleet figures are
still to come.

## How it was run

1. An offline package was built in the VM: `AIOS Setup 0.1.0.exe` with
   `models\MiniCPM5-2B-Q4_K_M.gguf` (the catalogue file, 1,561,318,368 bytes) next to it.
2. The VM's network link was then cut from the host (`virsh domif-setlink ... down`). Windows
   reached neither the internet nor the host.
3. Install, setup and every check below ran with no network.

## AC-03: the offline package installs and works with no network

| Check | Result |
| --- | --- |
| Installer finishes, no network prompt | Pass |
| Setup picks the package's model (Light · MiniCPM5 2B) and does not download | Pass, after the fix below |
| Package file checked (size, SHA-256) and moved into `<install folder>\models`; `models\offline` removed | Pass |
| Chat answers | Pass |
| Restart: conversations kept, next question answered | Pass |

Findings:

1. **Setup crashed with an offline package** ("Something went wrong"). The setup wizard skipped
   one of React's hooks once it found the packaged model. It was on main and only happens with
   an offline package. Fixed on the same branch, with a test.
2. **Setup waits 10 minutes on voice with no network.** The speech model download retries for
   10 minutes before it gives up. Until then Continue is disabled. The screen already says
   "All done, Your AIOS is ready", and the voice line is hidden until it fails. Voice is
   optional, so setup should not wait for it. To fix in a follow-up.
3. **Wording:** the model line says "downloaded and checked" also when the model came from the
   package. To fix in the same follow-up.

The app's update check fails with no network (`updater.check_failed` in `main.log`). Nothing is
shown to the person, which is right.

## AC-04: local chat streams, Stop works, first words within about 10 s

| Check | Result |
| --- | --- |
| First words, first question after start (includes loading the model) | 2–3 s |
| First words, next short questions | under 1 s |
| Answer streams word by word | Pass |
| Stop: text stops and stays, `llama-server.exe` drops to about 0 % CPU within 1–2 s | Pass |
| Next question after Stop answers normally | Pass |
| A 16,000-word message is refused with "This AI model takes up to about 6,000 words at a time." and the text stays in the box | Pass |

All well within the 10 s target. The first question waited about 8 s on 2026-11-06; that was
Qwen3-4B (2.5 GB), and MiniCPM5-2B (1.6 GB) loads faster.
