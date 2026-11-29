import sys
sys.path.insert(0, 'D:\\dvsva')

from voxa.audio.microphone import get_microphones, get_default_microphone, is_microphone_available

print("="*60)
print("Available Microphones:")
print("="*60)

mics = get_microphones()
for i, mic in enumerate(mics):
    print(f"  [{i}] index={mic.index}: {mic.name} (channels={mic.max_input_channels}, rate={mic.default_samplerate})")

print()
default = get_default_microphone()
print(f"Default microphone: {default}")
print(f"Microphone available: {is_microphone_available()}")
EOF