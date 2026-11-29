# VOXA diagnostics

Manual diagnostic scripts kept for troubleshooting. They are **not** pytest
tests, so they deliberately do not use the `test_*.py` naming that pytest
collects.

| Script | Purpose |
|--------|---------|
| `check_mics.py` | List input devices with channel counts and sample rates. |
| `list_devs.py` | Quick `sounddevice` device dump. |
| `diag_sd.py` | Inspect what `sd.query_devices(kind="input")` returns. |
| `diag_audio.py` | Open the microphone and report captured sample count. |
| `diag_recording.py` | Record a few seconds and report RMS/peak. |
| `diag_event.py` | Check that `WM_HOTKEY` reaches Qt (native event filter). |
| `diag_model.py` | Load the Faster-Whisper model and transcribe a clip. |
| `diag_voice.py` | Older end-to-end voice check. |
| `diag_full.py` | Older full-pipeline check. |

Run one with, for example:

```powershell
cd D:\dvsva
python diagnostics\check_mics.py
```

The automated test suite lives in `voxa/tests/`:

```powershell
python -m pytest voxa/tests/ -q
```
