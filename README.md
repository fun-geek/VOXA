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
- **WhatsApp hand-off** — review the draft, optionally add a recipient, then
  open it in the WhatsApp Desktop app or WhatsApp Web with the text already
  in the message box. VOXA never presses Send.
- **Validated state machine** — `IDLE → RECORDING → PROCESSING → DRAFT_READY`,
  with safe cancel/retry and approval paths.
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
5. Review and edit the text, then click **Open in WhatsApp…**.
6. Check the preview, optionally enter a recipient with country code
   (for example `919876543210`), and choose **Open WhatsApp**.

WhatsApp opens with your text in the message box. Choose the chat if you left
the recipient empty, then press **Send** inside WhatsApp yourself. VOXA checks
whether WhatsApp Desktop is installed; if it is not, it opens WhatsApp Web in
your browser. If neither can be opened, the text is copied to the clipboard
instead.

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
  whatsapp/
    launcher.py            WhatsApp Desktop / Web hand-off (never sends)
  ui/
    main_window.py         Dark main window, menus and status bar
    main_screen.py         Workspace: mic picker, level meter, record button
    editor_screen.py       Notepad-style transcription editor
    whatsapp_dialog.py     Approval preview before opening WhatsApp
diagnostics/               Manual troubleshooting scripts (not pytest tests)
```

## Tests

```powershell
python -m pytest -q
```

The suite covers the state machine, settings, hotkey message parsing and
dispatch, audio resampling, the WhatsApp URL/phone hand-off logic, the
approval dialog, and the main window.

## Privacy and security

- Audio is recorded only after an explicit hotkey press or button click.
- Transcription runs locally; no audio or text is uploaded.
- Opening WhatsApp is explicit: VOXA shows a preview, then hands the text to
  the WhatsApp Desktop app or WhatsApp Web. It never presses Send and never
  automates the WhatsApp UI.
- VOXA does not store WhatsApp credentials, session tokens or chat history.
- Temporary files live under `%APPDATA%\VOXA\temp` and are removed on exit.

## Troubleshooting

| Problem | What to check |
|---------|---------------|
| Hotkey does nothing | Another app may own `Ctrl+Shift+V`. VOXA shows a warning; use the on-screen button. |
| "No speech detected" | Use **Test mic**; pick a device whose level bar moves. |
| Silent recording | Windows Settings → Privacy → Microphone, and the device's mute/level in Sound settings. |
| Could not open microphone | Close apps holding the device exclusively, then **Refresh** the device list. |
| WhatsApp does not open | Install WhatsApp Desktop, or leave the desktop checkbox off to use WhatsApp Web. The text is copied to the clipboard as a fallback. |
| Recipient is ignored | Enter the full international number, including the country code, with digits only or a leading `+`. |

## License

No license has been chosen for this project yet.
