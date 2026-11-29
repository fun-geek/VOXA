import sounddevice
import numpy as np
import sys
sys.path.insert(0, '.')

from voxa.audio.recorder import AudioRecorder
from voxa.audio.audio_processor import WhisperEngine, TranscriptionResult, TextNormalizer

print("=" * 60)
print("TEST 1: Recording")
print("=" * 60)

recorder = AudioRecorder(samplerate=16000, channels=1)
result = recorder.start()
if result.success:
    print("Recording started, waiting 3 seconds...")
    import time
    time.sleep(3)
    stop_result = recorder.stop()
    if stop_result.success:
        print(f"Recording stopped. Duration: {stop_result.duration:.2f}s")
        print(f"Audio data shape: {stop_result.audio_data.shape}")
        print(f"Audio data sample (first 10): {stop_result.audio_data[:10]}")
    else:
        print(f"Stop error: {stop_result.error}")
else:
    print(f"Start error: {result.error}")

recorder.cleanup()

print()
print("=" * 60)
print("TEST 2: Transcription")
print("=" * 60)

engine = WhisperEngine(model_size="small", device="cpu", compute_type="int8", language="en")
if engine.load_model():
    print("Whisper model loaded successfully")
    
    # Transcribe the recorded audio
    if stop_result.success and stop_result.audio_data.size > 0:
        tx_result = engine.transcribe(stop_result.audio_data)
        if tx_result.success:
            print(f"Transcription successful!")
            print(f"  Original text: '{tx_result.text}'")
            print(f"  Cleaned text:  '{tx_result.cleaned_text}'")
            print(f"  Language: {tx_result.language}")
            print(f"  Duration: {tx_result.duration:.2f}s")
        else:
            print(f"Transcription failed: {tx_result.error}")
    else:
        print("No audio data to transcribe")
else:
    print("Failed to load Whisper model")

print()
print("=" * 60)
print("TEST 3: Text Normalization")
print("=" * 60)

normalizer = TextNormalizer()
test_texts = [
    "  hello   world  ",
    "hello . world ?!",
    "  multiple   spaces  and  punctuation  "
]
for text in test_texts:
    normalized = normalizer.preserve_meaning_normalize(text)
    print(f"  Original:  '{text}'")
    print(f"  Normalized: '{normalized}'")