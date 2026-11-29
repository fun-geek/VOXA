import sounddevice as sd

devices = sd.query_devices(kind='input')
print(f'Input devices: {len(devices)}')

# DeviceList supports iteration and len, but indexing may vary
for i, d in enumerate(devices):
    if i >= 5:
        break
    # Access attributes
    name = d['name'] if isinstance(d, dict) else d.name
    idx = d['index'] if isinstance(d, dict) else d.index
    print(f"  {idx}: {name}")

print()
print(f"Default device: {sd.default.device}")
print(f"Default input index: {sd.default.device[0] if sd.default.device else None}")

# Test get_microphones from our module
from voxa.audio.microphone import get_microphones
mics = get_microphones()
print(f"\nOur module found {len(mics)} mics")
for m in mics[:3]:
    print(f"  {m}")