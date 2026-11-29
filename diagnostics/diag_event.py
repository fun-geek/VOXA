import sys
sys.path.insert(0, 'D:\\dvsva')

# Test the event filter logic
from PySide6.QtCore import QEvent

# The event_filter checks: if 'wm_hotkey' in msg_str.lower()
# Let's test this logic

# Simulate a WM_HOTKEY event string
test_events = [
    '{wm_hotkey message, wParam=1, lParam=0}',
    'WM_HOTKEY',
    '{ "message": "WM_HOTKEY", "wParam": 1 }',
    'hotkey message',
]

for event_str in test_events:
    msg_str = str(event_str).lower()
    has_wm_hotkey = 'wm_hotkey' in msg_str
    print(f'Event: {event_str!r:50} -> has wm_hotkey: {has_wm_hotkey}')