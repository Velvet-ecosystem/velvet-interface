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
For the next bench trial, use a simulated phone adapter with no call permission. Test unavailable,
declined, timed out and dialer displayed separately. A displayed dialer provides no evidence
of a call. Keep ordinary contact voice confirmation separate from this feature.
