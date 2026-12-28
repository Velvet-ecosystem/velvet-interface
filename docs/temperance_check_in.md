# Temperance check-in practice

For a parked bench session, add `--practice-check-in` to the Founder launcher in owner presentation at 640×360 or larger. Open Emergency and tap **Practice check-in**. The feature is off by default. No phone, medical profile or sensor is required.

| Try | Expected result |
| --- | --- |
| Choose **I’m OK** before 15 seconds | Acknowledge the answer and stop the countdown. |
| Let 15 seconds pass | Display **No response • Status unknown**. Ignore late answers even if the screen was slow to refresh. |
| Choose **I need help** during or after the countdown | Return directly to the caller guide. No call is placed. |
| End practice, leave the room or switch applications | Clear the result. Reopening the guide must not restart the countdown. |

The interval is a rehearsal setting. No sensor or voice input starts it. The screen never classifies an occupant, opens a medical card, transfers a draft, requests vehicle action or records an incident. Existing guide features remain separate. A previously authorized helper grant retains its original expiry.

Run `python -m pytest tests/test_check_in.py` with PyQt5. On Founder check touch targets, visibility, focus changes and the physical return control with all optional panels enabled.
