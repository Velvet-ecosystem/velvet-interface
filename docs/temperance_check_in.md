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

## Spoken practice and passenger assistance

For parked bench testing on the owner screen, choose one option. Both include the scenario picker.

- `--practice-audio` speaks the first and second prompts through local `espeak-ng` or `espeak` on PATH. This mode leaves the microphone off.
- `--practice-voice-model /absolute/path/to/local-english-model` adds a **Voice reply** button. Install the optional `practice` and `qt` extras, the host PortAudio library, and a local English Vosk model. Use a trusted model already on disk. No model download is performed by the listener.

Tap **Voice reply** after playback finishes. Wait for the listening banner. The worker requests four seconds of 16 kHz mono audio from the default microphone. Model startup counts against the ten-second worker timeout and the prompt deadline. The exercise never waits for a late answer. No background listening runs between taps.

| Recognized words | Practice outcome |
| --- | --- |
| I am okay | Acknowledge a voice reply with unknown speaker identity |
| I need help | Return to the caller guide |
| Passenger assisting | End the countdown with occupant status unknown and offer the caller guide |
| Any other transcript | Allow a retry while time remains |

Speech recognition can mishear a phrase or pick up a bystander. It cannot verify a speaker or determine anyone's condition. The worker returns a readiness marker and fixed result token. It writes no audio or transcript files. Touch options remain available if speech fails. **Passenger assist** is also available after both countdowns expire and never unlocks a medical card. Opening the guide does not initiate a call.

Run `python -m pytest tests/test_audio_practice.py`. On Founder, check playback volume, microphone startup time, ambient noise, all three phrases, a missing device, cancellation during capture and room changes. Verify silence after exit and that no reply from one prompt is accepted in the next. Test with synthetic scenarios only.

## Court coordination rehearsal

Use `--practice-court` on a parked Founder in owner presentation at 640×360 or larger. Choose Emergency → Practice scenarios. The default exercise is silent. Add `--practice-audio` for prompts or `--practice-voice-model PATH` for spoken prompts and tap-to-reply. The other practice modes remain available independently.

The display simulates three roles in one local process. Temperance tracks the prompt or reply. Sarah shows how much can be concluded from the exercise. Charlotte always shows **Controls disabled**. No live role connection, vehicle state or hardware interlock is being reported.

| Bench exercise | Expected role display |
| --- | --- |
| Select stale, conflicting or empty-seat data | Stay in the picker without starting a check. |
| Select driver or passenger and wait 15 seconds | Temperance repeats the check. Sarah notes the first unanswered prompt. |
| Remain silent through both prompts | Sarah limits the outcome to manual review. Occupant status remains unknown. |
| Choose the manual scenario | A single unanswered prompt ends at 15 seconds. |
| Reply by touch or voice | End the check. Voice replies leave the speaker unidentified. |
| Choose Passenger assist during the check or after silence | Temperance shows passenger assistance. Sarah retains unknown status. |
| Stall the display across both deadlines without showing the second prompt | Report an interruption without escalating it. |
| Open the caller guide, cancel, leave the room or switch applications | Clear all three indicators and stop the timer and audio. |

The role display only consumes local practice events. It sends no incident, action proposal, identity, voice transcript or medical data to Runtime. The caller guide remains immediately accessible. No review or approval step blocks it.

Run `python -m pytest tests/test_court_practice.py` and verify the same sequence on the physical screen with synthetic inputs.
