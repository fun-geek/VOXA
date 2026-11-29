from faster_whisper import WhisperModel
m = WhisperModel('small')
print("Attributes containing 'rate':")
for attr in dir(m):
    if 'rate' in attr.lower():
        print(f"  {attr}: {getattr(m, attr)}")

print("\nAll attributes:")
for attr in sorted(dir(m)):
    if not attr.startswith('_'):
        print(f"  {attr}")