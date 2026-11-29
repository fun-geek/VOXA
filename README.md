# VOXA — Voice-to-WhatsApp Assistant

VOXA is a Windows desktop application that turns speech into text, entirely
on your own machine. Press a global hotkey, speak, press it again, and the
transcript appears in a notepad-style editor where you can review, edit and
copy it into WhatsApp.

Nothing is uploaded. VOXA never sends a message on its own — the user always
stays in control.

## Features

- **Global hotkey** — `Ctrl+Shift+V` starts and stops recording from any app.
- **Local speech recognition** — [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper)
  (`small`, CPU, `int8`) with voice-activity detection; audio never leaves the machine.
- **Microphone picker and live level meter** — choose a device and confirm it
  works (the "Test mic" button) before recording.
- **Robust capture** — opens the device at its native sample rate/channel
  count, mixes the active channels, resamples to 16 kHz mono, and normalises
  quiet speech.
- **Notepad-style editor** — original and cleaned transcript side by side,
  plus Copy, Clear, Undo and Redo.
- **Validated state machine** — `IDLE → RECORDING → PROCESSING → DRAFT_READY`,
  with safe cancel/retry paths.
- **Dark PySide6 interface**, settings persisted to `%APPDATA%\VOXA\settings.json`.

## Requirements

- Windows 10/11 (the hotkey uses the Win32 `RegisterHotKey` API)
- Python 3.10+
- A working microphone

## Setup

```powershell
git clone https://github.com/fun-geek/VOXA.git
cd VOXA

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

The first transcription downloads the Faster-Whisper `small` model (about
500 MB) and caches it locally.

## Usage

```powershell
python app.py
```

1. Select your microphone in the **Microphone** dropdown.
2. Click **Test mic** and speak — the **Input level** bar should move.
3. Press `Ctrl+Shift+V` (or the big button) to start recording.
4. Press `Ctrl+Shift+V` again to stop and transcribe.
5. Review and edit the text, then **Copy** it or **Prepare WhatsApp**.

If another application already owns `Ctrl+Shift+V`, VOXA reports it and the
on-screen button still works.

## Project structure

```
app.py                     Application entry point and controller
voxa/
  audio/
    microphone.py          Input-device discovery
    recorder.py            Capture, down-mix and resample to 16 kHz mono
    audio_processor.py     Faster-Whisper engine and text normalisation
  config/
    settings.py            Persisted JSON settings
    security_config.py     Security defaults and temp-directory handling
  core/
    state_manager.py       Validated application state machine
    shortcut_manager.py    Global Ctrl+Shift+V via WM_HOTKEY
  editor/
    draft_manager.py       Draft text, undo/redo history
  ui/
    main_window.py         Dark main window, menus and status bar
    main_screen.py         Workspace: mic picker, level meter, record button
    editor_screen.py       Notepad-style transcription editor
diagnostics/               Manual troubleshooting scripts (not pytest tests)
```

## Tests

```powershell
python -m pytest -q
```

The suite covers the state machine, settings, hotkey message parsing and
dispatch, audio resampling, and the main window.

## Privacy and security

- Audio is recorded only after an explicit hotkey press or button click.
- Transcription runs locally; no audio or text is uploaded.
- No message is ever sent automatically.
- Temporary files live under `%APPDATA%\VOXA\temp` and are removed on exit.

## Troubleshooting

| Problem | What to check |
|---------|---------------|
| Hotkey does nothing | Another app may own `Ctrl+Shift+V`. VOXA shows a warning; use the on-screen button. |
| "No speech detected" | Use **Test mic**; pick a device whose level bar moves. |
| Silent recording | Windows Settings → Privacy → Microphone, and the device's mute/level in Sound settings. |
| Could not open microphone | Close apps holding the device exclusively, then **Refresh** the device list. |

## License

No license has been chosen for this project yet.
