import sys
sys.path.insert(0, 'D:\\dvsva')

# Test 1: Check microphone detection
import sounddevice
devices = sounddevice.query_devices()
input_devices = [d for d in devices if d.get('max_input_channels', 0) > 0]
print(f"TEST 1: Microphones detected: {len(input_devices)}")
for d in input_devices[:3]:
    print(f"  {d['index']}: {d['name']}")

# Test 2: Test recording
from voxa.audio.recorder import AudioRecorder
recorder = AudioRecorder(samplerate=16000, channels=1)
result = recorder.start()
print(f"\nTEST 2: Start recording: {result.success}")
if result.success:
    import time
    time.sleep(3)
    stop_result = recorder.stop()
    print(f"TEST 3: Stop recording: {stop_result.success}")
    if stop_result.success:
        print(f"  Audio data shape: {stop_result.audio_data.shape}")
        print(f"  Duration: {stop_result.duration:.2f}s")
    recorder.cleanup()

# Test 4: Test transcription
from voxa.audio.audio_processor import WhisperEngine, TextNormalizer
engine = WhisperEngine(model_size="small", device="cpu", compute_type="int8", language="en")
if engine.load_model():
    print(f"\nTEST 4: Model loaded OK")
    if 'stop_result' in dir() and stop_result.success and stop_result.audio_data.size > 0:
        tx = engine.transcribe(stop_result.audio_data)
        print(f"TEST 5: Transcription: {tx.success}")
        if tx.success:
            print(f"  Original: '{tx.text}'")
            print(f"  Cleaned:  '{tx.cleaned_text}'")
    else:
        print("\nTEST 5: No audio data available to transcribe")
else:
    print(f"\nTEST 4: Model load FAILED - {engine._logger}")

# Test 6: Text normalization
normalizer = TextNormalizer()
norm_result = normalizer.preserve_meaning_normalize('  hello   world  ')
print(f"\nTEST 6: Normalization test: '{norm_result}'")

print("\n" + "="*50)
print("ALL TESTS COMPLETE")