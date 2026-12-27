# Temperance on Founder

This English caller guide assumes a 9-1-1 service area such as British Columbia.
Check the number before deploying elsewhere. The prompts follow
[E-Comm’s caller guidance](https://www.ecomm911.ca/911-dispatch/tips-and-info/).
Use your phone directly. Founder cannot dial, notify contacts, transmit a position,
confirm dispatch or control the vehicle. The buttons change text only.

## Parked bench check

Use the repository's example surfaces with the Qt extra installed.

    python -c 'from velvet_interface.founder_surface_launcher import main; raise SystemExit(main())' --initial emergency --width 800 --height 480

1. Disconnect the phone and network. Verify the manual call instruction is visible immediately.
2. Tap Ambulance, Fire and Police. Each changes the prompt. Tap again to clear.
3. Tap the upper-left Velvet mark to return home. Reopen Emergency and verify the neutral prompt.
4. Repeat in guest and silent modes. Check text and touch targets on the installed screen.
   Never place a test call to emergency services.

Custom surface sets need the same widget placement. Keep the guide independent of phone availability.

## Offline phone rehearsal

Run this separate window from the repository root with the Qt extra installed.

    python -m velvet_interface.surfaces.pyqt.emergency_bench

No device is required. The bottom row plays both sides of the exchange.
Start rehearsal, then choose No phone, Decline or Preview dialer. The last
option simulates a phone reporting that a dialer preview is visible. It opens
no app. Try Cancel during a second run. On a third run, wait ten seconds
without responding. Check for No response and No call placed. Closing the
window clears the session. Never dial during rehearsal.

### Adapter contract for future Android and iPhone tests

The in-memory request has exactly three string fields. The schema is
`velvet.emergency.rehearsal.request.v1`, the id is a fresh UUID in hex,
and the action is `preview_only`. No phone number, location, contact,
service choice or device identity is included.

A reply uses schema `velvet.emergency.rehearsal.reply.v1`, echoes the id
and supplies a result of `unavailable`, `declined` or `dialer_preview`.
Only the first valid reply before the local monotonic deadline counts.
There is no retry or background queue. Request IDs correlate messages only.
This rehearsal has no network transport, pairing or authorization.
Keep it separate from ordinary call confirmation and live emergency actions.
