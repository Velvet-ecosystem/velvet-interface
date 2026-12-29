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

## Paired Velvet Mobile keypad rehearsal

For a parked test, install Velvet Communications with its Founder pairing host and PracticeSlot. Use a previously approved device with the paired practice screen on Android or iPhone. Configure the dedicated listener in owner presentation at 640×360 or larger with `VELVET_OWNER_PRESENT=1`. This is a presentation flag, not a physical presence sensor. Add these arguments to the Founder launcher using your local values.

    --practice-phone REGISTRY IP PORT CERT KEY DEVICE

Use the private Founder registry directory, private LAN IPv4 address, paired service port, TLS certificate, owner-only private key and full approved device ID. Use the endpoint and certificate configured on the phone. This option includes the Court simulation. It cannot share a launcher session with `--contact-link`. If the listener cannot start, local practice and the caller guide remain available.

1. On Founder choose Emergency → Practice scenarios → Driver alert. Allow both prompts to expire. No phone request exists yet. Manual and passenger checks, replies and interrupted exercises never offer a keypad.
2. Verify the device ID suffix. Within 30 seconds a helper can tap **Practice on phone** once. This starts a ten-second window for both pickup and reply. There is no automatic push or retry.
3. On the phone choose **Check paired practice**. Preview the disabled keypad, decline or report unavailable. The only practice payload is `preview_only` and a random request ID. No phone number, seat, location, medical information or contact draft is included.
4. Confirm Founder distinguishes no pickup from pickup without a confirmed reply. A preview receipt never means a call was made or that help is coming. The driver's status remains unknown.
5. Repeat with passenger takeover, revocation, loss of focus and cancellation. Closing a pending exercise invalidates the reply on Founder. It cannot retract a preview already collected by the phone.

Run `python -m pytest tests/test_phone_practice.py` with PyQt5, Velvet Communications and OpenSSL available. The HTTPS test uses a temporary registry, a loopback server and a simulated client. Physical phone and Founder checks are separate.

## Phone failure recovery

Run one of these parked exercises in owner presentation at 640×360 or larger. Each runs locally without a paired phone, registry or listener. The launcher rejects combining these options with a paired phone or contact draft listener.

| Launcher option | Expected result after two unanswered driver checks |
| --- | --- |
| `--practice-recovery offline` | Phone practice is unavailable. Manual options appear immediately. |
| `--practice-recovery no-pickup` | Tap **Simulate request**. After ten seconds the request expires without pickup. |
| `--practice-recovery reply-lost` | Tap **Simulate request**. Pickup appears after one second. At ten seconds the reply remains unconfirmed. |

Select Emergency → Practice scenarios → Driver alert. Let both prompts expire. **Use another phone** opens a local script for a helper to rehearse describing the location and what happened. Do not dial during the exercise. The option is also available in paired mode. It never discovers a phone, selects a replacement device, transfers a draft or places a call. **Passenger assist** and the caller guide remain accessible.

Switching to the manual script stops local polling and requests cancellation of any pending preview. A collected preview may remain on the phone. If cancellation fails, Founder discards the link for this panel and ignores subsequent replies. There is no automatic retry or delayed delivery when connectivity returns. A timeout does not establish why the phone failed to answer. A preview, failure or manual handoff leaves occupant status unknown.

For a bench check, switch to **Use another phone** before pickup, after pickup and after expiry. Verify the local script remains visible after a late reply. Leave the room, reopen and confirm the previous exercise is cleared. Run `python -m pytest tests/test_practice_recovery.py tests/test_phone_practice.py` with PyQt5, Velvet Communications and OpenSSL for the local fixtures and loopback checks.

## Location recovery on the caller guide

Use `--location-recovery` on an owner or emergency presentation at 640×360 or larger. Open Emergency → Show GPS on screen. This reads the configured body snapshot, which may contain real coordinates even during practice. Use a synthetic `--body-snapshot` for bench exercises. Without the new flag, the existing guide behavior is unchanged. Contact drafts still require their own location option and a fresh snapshot. They cannot use the recovery cache.

- The guide keeps one fix in memory during a visible GPS session. A missing, unusable or stale reading changes the display to **LAST KNOWN** with its age and removes named road and landmark hints. After a loss, the same sample cannot restore live status. A newer valid fix can.
- The display checks both original timestamps on each refresh and discards the fallback at 60 seconds. Hiding GPS, leaving the guide or losing application focus clears the fix and stops readback. The source snapshot is unchanged.
- Tap **Read coordinates aloud** to read the displayed decimal degrees digit by digit, latitude first, with compass directions. Anyone nearby can hear this. Updates pause on a clearly marked last-known pair while speech runs. Stop readback to resume updates immediately. Speech uses local eSpeak NG or eSpeak through standard input, with a 25-second limit. The display works without a voice engine.
- Add `--emergency-landmarks POINTS.geojson` for local landmark hints. Use a trusted GeoJSON FeatureCollection with up to 1,024 Point features and a maximum of 256 KiB. Each needs a printable name of up to 24 characters in properties.name and a longitude, latitude pair in degrees. The guide suggests a single point within approximately 100 m only for a fresh fix reporting horizontal accuracy of 20 m or better. Multiple matches remain unnamed. Verify suggestions visually. The extract may be incomplete. The separate `--emergency-roads` option still accepts road lines.

Run `python -m pytest tests/test_location_recovery.py tests/test_emergency_location.py`. On a parked Founder, check the spoken digits and directions against a synthetic pair. Remove the feed, wait for expiry, restore a newer sample, then leave during playback. Verify that the screen clears and audio stops. No location is sent by the readback feature.

## Interrupted practice on Founder

Continuity is optional. For a parked Linux bench, create a dedicated private directory on persistent local storage owned by the Founder account with mode 0700. Add `--practice-continuity DIRECTORY` in owner presentation at 640×360 or larger. This enables manual practice alone or adds interruption review to the selected practice mode. Use `--practice-recovery reply-lost` to rehearse a phone interruption without networking.

Founder writes a single stage marker before opening a check or offering a preview. Its only possible contents are `check` and `phone` followed by a newline. The marker has no timestamp, so it cannot indicate how recently a session ended. It carries no seat, device ID, request ID, coordinates, audio, medical fields, helper permissions or credentials. The directory reserves `temperance-practice-v1` and its `.new` staging file. A directory lock allows one practice panel. Writes use a synced staging file, atomic replacement and directory sync.

- Leaving the room, losing focus or restarting with an open exercise retains a notice. Reopen Emergency and choose **Review interruption**. The caller guide remains accessible. No countdown, preview, voice capture or assistance action is restored.
- Keep the notice or explicitly clear it. Clearing returns to the guide. Launch a fresh exercise separately. An interrupted preview may already have reached the phone. No reply or delivery is inferred from the marker.
- A completed OK response, ending practice or explicitly opening the caller guide from a running check clears the marker. Passenger assistance retains it until the exercise is ended. The notice is a rehearsal reminder only.
- Inaccessible, unsafe or busy storage disables practice on that panel. The caller guide stays usable. A failed marker update prevents a new preview. After correcting the directory or storage issue, restart the panel. An unreadable token in a private marker can be acknowledged without interpreting its contents.

Run `python -m pytest tests/test_practice_continuity.py` with PyQt5. The process-exit tests skip normal application cleanup during a check and a simulated phone request. Validate persistence separately on the intended Founder storage and power setup. Process termination cannot test physical power loss or storage-controller durability.

## Emergency readiness checks

Add `--emergency-readiness` to the Founder launcher in owner presentation at 640×360 or larger. Open Emergency → Checks. The panel refreshes every two seconds while visible. Returning to the caller guide, leaving the room or losing focus clears its labels and stops polling. Opening Checks hides any revealed GPS details and stops their playback.

| Row | Interpretation |
| --- | --- |
| GPS | Uses the caller guide's fix validation. A fresh fix can exist while GPS display is off. Last known is historical. A missing snapshot cannot confirm a current position. |
| Microphone | Reads the Runtime input health report. Quiet input, clipping, digital silence and invalid timestamps are distinct. This does not test speech recognition or identify the default voice input device. |
| Spoken prompts | Checks for a local speech executable when prompts or readback are enabled. Confirm audible playback separately. |
| Voice replies | Checks the model directory and presence of Python packages. It does not load a model or open the microphone. |
| Paired phone | Shows the latest paired keypad practice outcome for up to 60 seconds from request start. A reply is historical evidence only. Simulation is labeled separately. No probe or new request is sent. |
| Continuity | Reports an open marker store, an outstanding interruption or unavailable storage. No test write or acknowledgement occurs. |
| Caller guide | Manual prompts only. No automatic dialing or dispatch. |

The panel shows fixed status phrases without coordinates, device identifiers, model paths, raw diagnostics or medical data. The snapshot may be synthetic. These checks cannot certify emergency readiness. For a parked bench run, exercise fresh, stale and missing snapshots, a completed phone preview, an unanswered request and an interruption notice. Verify that opening Checks never starts a rehearsal or clears the notice. Run `python -m pytest tests/test_emergency_readiness.py tests/test_phone_practice.py` with the interface and communications dependencies installed.

## Guided Founder commissioning

Use the parked owner screen at 640×360 or larger. Choose **Emergency → Checks → Bench checklist**. With `--emergency-readiness` alone, the checklist lives only in that screen instance. For a multi-session run, create a separate private directory on persistent local storage and add the following option to the existing Founder launcher command.

    install -d -m 700 "$HOME/.local/state/velvet/commissioning"

    --emergency-commissioning "$HOME/.local/state/velvet/commissioning"

This option includes Checks. Give commissioning its own directory because the continuity marker takes a separate directory lock. Use the same commissioning path across launches, including the restart exercise. The current step and fixed outcomes are written to `temperance-commissioning-v1.json`. The checklist stores no free text, coordinates, identities, phone IDs, audio or medical data. It does not retain historical runs or bind results to a particular board or software revision. Start a new run after changing the installation.

1. Read the step and expected result. Tap **Pause** to return to the caller guide and operate the feature separately. Use a parked bench, synthetic profiles and test contacts. Do not dial or send anything.
2. Reopen the checklist and record your observation. **Bench pass** means you personally verified that step on the target setup. Choose **Simulated** for a substitute device or synthetic observation, **Issue** for a failure or **Skipped** if deferred. Tap the selected outcome again to restore **Untested**.
3. Use **Previous** and **Next** to move without changing results. **Next open** wraps around to any step without a bench pass. Counts are operator observations only. There is no automatic readiness certification.
4. To discard the current run, select **New run** and then **Erase results**. Leaving the page cancels the confirmation. If storage is inaccessible, busy or malformed, use the caller guide and resolve the storage problem before resuming.

| Steps | Bench setup |
| --- | --- |
| 1–3 • Caller guide and location | Use `--location-recovery`, the body snapshot and optional local landmark extract. Check a known position separately from a simulated dropout. |
| 4–6 • Microphone, prompts and replies | Use the Runtime microphone report and `--practice-voice-model PATH` with local audio. Verify physical playback and input separately. |
| 7–8 • Escalation and passenger assistance | Use `--practice-court`. Check both deadlines and the manual takeover. |
| 9–10 • Phone and fallback | Use the approved paired practice listener for the target phone. Relaunch with `--practice-recovery no-pickup` for the isolated failure exercise. |
| 11–12 • Privacy and drafts | Use synthetic data with the medical helper and local contact options. Leave the contact transfer listener off. |
| 13 • Restart | Use `--practice-continuity` with a different private directory. Confirm the interrupted notice without replaying anything. |

The checklist never enables the listed subsystems or starts a test. Checks polling pauses while the checklist is open. Run `python -m pytest tests/test_emergency_commissioning.py` for automated coverage.
