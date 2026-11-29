import sounddevice as sd

d = sd.query_devices(kind='input')
print(f'Input devices: {len(d)}')

# DeviceList iterates directly
for item in d:
    print(item)