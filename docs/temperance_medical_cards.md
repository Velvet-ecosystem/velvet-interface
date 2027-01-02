# Temperance medical cards on Founder

This opt-in screen supports an owner-assisted handoff. It cannot recognize a
responder, identify a patient, open automatically for an incapacitated owner
or approve treatment. Emergency calling and the manual caller guide remain
separate. Use synthetic information during commissioning.

## Private setup

Install the interface with its Qt and medical extras. Use an interactive,
private terminal on the intended Founder account. Keep the directory outside
Git, shared folders, ordinary logs and synced storage.

    python -m pip install '.[qt,medical]'
    install -d -m 700 "$HOME/.local/share/velvet/medical"
    python -m velvet_interface.medical_profile create "$HOME/.local/share/velvet/medical" 1

Use slots 1 through 6 and a separate long passphrase for each person. There
is no recovery service. The private label helps the owner select the right
person. It never goes on the card. To disclose a name, approve Name separately.

Enter only authorized information. Record the source of each entry as self
report, caregiver report or clinician document. A source label is a declaration,
not verification. Leave missing entries blank. Omission does not mean a known
absence of allergies or medications. Put only the existing individual plan
in the instructions field. Use an alias and relationship for the contact.
Choose YES on each field to allow display. Confirm overall consent and inspect
the entire profile before typing SAVE. No field is shared by default.

Use the same command with the operation changed as follows.

- `review` prints all private fields and the last 32 local receipts.
- `replace` replaces the whole profile after verification. Re-enter every
  retained field and permission. The revision increments on save.
- `suspend` withdraws display consent without deleting the record.
  Use replace to review the entire profile before enabling it again.

Input other than the passphrase and review output are visible in the terminal.
Disable terminal recording and clear scrollback. Protect backups separately.
The optional cryptography dependency uses scrypt and AES-GCM. The local
account and operating system remain trusted. A compromised host, screen
capture, an older restored file or someone holding the passphrase is outside
the protection offered here. Receipts are local history, not a rollback-proof
audit log. There is no guarantee of process memory erasure.

## Screen flow

Add `--medical-cards "$HOME/.local/share/velvet/medical"` to the normal
Founder launcher in owner presentation mode with the existing owner presence
flag. The window must be at least 640 by 360. The flag only enables the
entry point. The profile passphrase is required separately. A keyboard or
working system input method is needed. Other modes retain the ordinary guide.

1. Open Emergency, then Medical card. Select the numbered profile and unlock.
2. Check the private label and proposed field names away from other viewers.
   Cancel if the person is uncertain. Review times out after 30 seconds.
3. Confirm the person before handing over the screen. The authorization receipt
   must save before display. Anyone nearby can read the selected fields and
   their source labels. Scroll for longer entries.
4. Clear the card to return immediately. It closes after 60 seconds, on leaving
   the screen, loss of active application state or a detected profile change.
   A missing, suspended, expired or unreadable profile cannot open.

The card does not feed contact drafts, GPS, voice, AI memory, mobile devices
or vehicle control. This implements the local display portion of the Medical
Mobility profile and privacy model. Runtime incident access and independent
responder authorization remain separate work.

## Parked acceptance

With synthetic entries verify an excluded medication, an included allergy,
a changed profile during display, cancellation during unlock, lack of guest
access and expiry. Check the system clock, touch scrolling, keyboard, memory
usage during unlock and screen visibility on the UP². Repeat with GPS and
contact drafts enabled and the network disconnected. Do not place a test call.
