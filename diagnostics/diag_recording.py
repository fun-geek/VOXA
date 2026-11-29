import sounddevice
import numpy as np
from voxa.audio.recorder import AudioRecorder

# Test recorder
recorder = AudioRecorder(samplerate=16000, channels=1)
print(f"Recorder created")
print(f"Is recording: {recorder.is_recording()}")

# Try to start recording
result = recorder.start()
print(f"Start result: {result}")
if result.success:
    print("Recording started successfully")
    import time
    time.sleep(3)  # Record for 3 seconds
    stop_result = recorder.stop()
    print(f"Stop result: {stop_result}")
    if stop_result.success:
        print(f"Audio data shape: {stop_result.audio_data.shape}")
        print(f"Duration: {stop_result.duration:.2f}s")
        print(f"Sample rate: {stop_result.sample_rate}")
    else:
        print(f"Stop error: {stop_result.error}")
else:
    print(f"Start error: {result.error}")

recorder.cleanup()
print("Recorder cleaned up")