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

## Simulated sensor scenarios

Launch the parked owner screen at 640×360 or larger with `--practice-sensors`. This option includes the manual rehearsal and takes precedence over `--practice-check-in`. Open Emergency → Practice scenarios. The picker uses fixed synthetic examples only. It never reads hardware, accepts external events or determines the identity or condition of a person.

- **Driver alert** and **Passenger alert** pair simulated seat presence with a wearable alert for the same seat. The first prompt runs for 15 seconds. The second prompt asks again for the remaining time up to 30 seconds from launch. Either prompt accepts an answer. The OK button briefly ignores repeat taps when opening a scenario.
- **Stale reading**, **Conflicting seats** and **Empty seat** show why the scenario stopped. Neither reading may be five seconds old or older when the simulated trigger is evaluated.
- **Manual check-in** keeps the original single prompt.

Both silent prompts end with status unknown. If the interface stalls across both deadlines before presenting the second prompt, it reports an interrupted rehearsal. Help opens the existing caller guide immediately. Leaving the screen clears the exercise. No incident is created. These times are bench settings with no clinical meaning.

Run `python -m pytest tests/test_sensor_practice.py`. On Founder, check both seats, repeat taps, an unanswered second prompt and switching rooms during the countdown. Confirm that the caller guide remains reachable throughout.
