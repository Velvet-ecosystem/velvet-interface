# Temperance • One-time helper access

This optional Founder feature lets a trusted passenger show approved medical fields when the person cannot operate the screen. Use synthetic profiles for bench testing.

## Before the trip

Follow [medical card setup](temperance_medical_cards.md). Add `--medical-helper` alongside `--medical-cards DIRECTORY` in the owner presentation at 640×360 or larger with `VELVET_OWNER_PRESENT=1`. This flag is a launch configuration. It cannot sense whether the owner is present. Without helper setup, the ordinary owner review applies.

1. Unlock the correct profile privately and check the label and field list. Obtain the person's permission for this use.
2. Choose **Set up helper**, select the occupied seat and authorize one display.
3. Share the eight-digit code, seat and exact private label privately with the chosen helper. Never share the profile passphrase. Hide the details or wait 30 seconds.
4. Open **Helper access** and choose **Revoke helper access** at the end of the trip or before a seat or occupant change. This also restores owner review. Only one delegation is active per guide instance.

Anyone who knows these details can use the grant. Founder cannot identify a passenger, authenticate a responder or verify an incident. Seat selection is manual. The grant lasts up to two hours in this guide instance. It can survive room changes and loss of the owner signal. Recreating the guide or restarting Founder loses it.

## During assistance

Open **Helper access** only if you recognize the person. Enter the code, seat and label. Return to the caller guide if unsure. Three failed submissions revoke access, even across returns to the guide. A match consumes the code. Read the confirmation and explicitly confirm the emergency within 30 seconds. The button waits one second to ignore double taps. Cancelling or leaving after a match ends access.

The screen shows approved fields for up to 60 seconds. Clear it sooner to prevent bystanders reading it. Losing application focus clears the open panel. A missing, changed, unreadable or overdue profile invalidates the grant on recheck. No automatic call, message, location transfer, Runtime emergency activation or vehicle command occurs.

## Privacy and bench checks

The encrypted profile records delegation. The process retains the approved text, label, seat and code in memory while armed. Process inspection, swap and screen capture remain risks. Clearing references does not guarantee memory erasure. Before showing fields Founder replaces the private directory's plaintext `helper-last-event` with a UTC timestamp and authorization event. It contains no profile identifier or medical fields. Failure to record it blocks display. The event cannot establish who read the screen.

Run `python -m pytest tests/test_helper_card.py tests/test_medical_profile.py` with PyQt5 and the medical dependencies installed. On Founder check touch keyboard input, room transitions, focus loss, cancellation, timeout and restart with synthetic data before considering real use.
