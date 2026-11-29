import sounddevice

devices = sounddevice.query_devices()
input_devices = [d for d in devices if d.get('max_input_channels', 0) > 0]
print(f"Input devices found: {len(input_devices)}")
for d in input_devices:
    print(f"  {d['index']}: {d['name']}")