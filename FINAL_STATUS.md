# VOXA — Status

## Run it

```powershell
cd D:\dvsva
python app.py
```

The window opens in the **Idle** state and registers the global shortcut
`Ctrl+Shift+V`.

## Use it

1. Pick your microphone in the **Microphone** dropdown.
2. Click **Test mic**, speak, and check that the **Input level** bar moves.
   (If it does not, that device is muted or held exclusively — pick another.)
3. Press **Ctrl+Shift+V** anywhere (or click the big button) to start recording.
4. Press **Ctrl+Shift+V** again to stop. Audio is transcribed locally with
   Faster-Whisper (no upload).
5. The cleaned text appears in the notepad-style editor. Edit it, then click
   **Open in WhatsApp…** to review and prefill it in WhatsApp (Desktop or
   Web). VOXA never sends a message by itself — you press Send in WhatsApp.

## WhatsApp hand-off

- The approval dialog shows the exact message and an optional recipient field
  (international format, e.g. `919876543210`).
- **Open WhatsApp** first tries the WhatsApp Desktop app (`whatsapp://send`),
  including the Microsoft Store build, using a UI-free Windows shell call.
  If no handler can open it, VOXA falls back to WhatsApp Web
  (`https://web.whatsapp.com/send`) without showing the Windows "choose an
  app" dialog.
- If both fail, the text is copied to the clipboard and the draft stays
  editable.
- There is no automation of the WhatsApp UI, no stored credentials and no
  code path that submits a message.

## Latency

- The speech model is preloaded in the background when the window opens, so
  the first recording does not pay the model-load cost.
- Decoding uses `beam_size=1`, `best_of=1` and no timestamps.
- **Fast mode** (default on) uses `base.en` for English. On this machine a
  7.5 s clip decoded in about **1.1 s** after warm-up, versus about **4.2 s**
  with `small`; the transcript was identical for the test clip.
- Untick **Fast mode** to use the configured model (`small` by default) when
  accuracy matters more than speed.
- The status bar reports the measured time: "Transcription ready in X.Xs".

## What was actually broken (and fixed)

| Symptom | Root cause | Fix |
|---------|-----------|-----|
| `Ctrl+Shift+V` did nothing | `ShortcutManager.event_filter` compared `str(nativeEvent)` with `"wm_hotkey"` (never true) and was never installed on the app | Added a real `QAbstractNativeEventFilter` that decodes `MSG.message == WM_HOTKEY` and is installed on `QApplication` |
| No visible result in the app | `VoxaMainWindow` had no central widget; `EditorScreen` was never shown | Added `voxa/ui/main_screen.py` (mic selector, level meter, record button, editor) as the central widget |
| Microphone recorded silence | Stream forced to `16000 Hz / 1 ch` on a 4-channel array device | Open at the device's native rate/channels, mix only active channels, resample to 16 kHz mono |
| Editor crashed on transcription | `DraftCommand(... description=...)` used a non-existent keyword | Pass `text=` instead |
| Clear button crashed | `_clear_display()` was never defined | Implemented it |
| Copy button crashed | `QApplication` was not imported in `editor_screen.py` | Imported it |
| Second recording was rejected | `DRAFT_READY -> RECORDING` (and cancel paths) were not allowed | Added recovery transitions |
| Whisper hallucinated text on noise | No VAD | Enabled `vad_filter` and `condition_on_previous_text=False` |
| Window close / Ctrl+C hung | `closeEvent` opened a modal confirmation during programmatic quit | `closeEvent` accepts immediately |

## Google Meet / shared microphone

Windows shares input devices: another app using the microphone does **not**
block VOXA. This was verified by recording while a second input stream was
open. If a device really is held exclusively, VOXA now shows the error and
you can select a different device.

Note: on this machine the *Realtek HD Audio Mic input* (device 13) currently
returns all zeros, while the *Microphone Array* (device 1) works. Use
**Test mic** to confirm before recording.

## Verification

- `python -m pytest -q` → **131 passed**
- Real global hotkey: `WM_HOTKEY` → `RECORDING` → `PROCESSING` confirmed.
- Real speech clip transcribed correctly:
  `"Hello, this is a test of the VOXA voice to text assistant. Please transcribe this sentence."`
- Recording works while another input stream is open (shared mode).
