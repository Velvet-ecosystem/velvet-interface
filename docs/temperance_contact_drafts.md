# Temperance contact drafts on Founder

This is an offline preview and receipt simulator. Founder has no phone numbers,
SMS permission, live delivery path or background queue here. Use the phone
directly for assistance. Returning to the emergency guide clears the preview.

## Parked bench setup

Use a private directory outside Git. The local account running Founder must
own the regular file. Use owner-only permissions and no links. For example,

    install -d -m 700 "$HOME/.config/velvet"
    (umask 077 && set -C && printf '%s\n' '[{"id":"practice","alias":"Test contact","approved":true}]' > "$HOME/.config/velvet/practice-contacts.json")

Pass `--emergency-contacts "$HOME/.config/velvet/practice-contacts.json"` to
the Founder surface launcher. Use owner presentation mode, at least 640 by 360,
and the existing VELVET_OWNER_PRESENT presentation flag. This flag is a bench
display condition only. It cannot authorize a real message. Other modes retain
the existing guide. Add `--emergency-location` only when testing GPS.

The list allows one to six explicitly approved entries. Use unique short
lowercase IDs and unique aliases of up to 18 letters, spaces, periods, hyphens
or apostrophes. Remove an entry to revoke it. Invalid lists disable selection.
Keep the list private. Anyone viewing the screen can read the active preview.

## Check the workflow

1. Open Emergency, then Contact draft. Choose one alias and the person needing
   help. Verify the text for driver, passenger and someone outside the vehicle.
2. With GPS enabled, try Without GPS and confirm there are no coordinates.
   Choose Include GPS separately. Verify that stale or changed coordinates
   invalidate review. Nothing follows the vehicle in the background.
3. Choose Practice delivery. Simulate delivery, simulate failure or wait ten
   seconds for an unconfirmed result. No outcome sends a message or retries.
4. Try removing the alias during review. Verify the panel clears. Repeat with
   the room hidden. A review expires after 30 seconds and the entire panel
   closes after 60 seconds from opening or starting over.

Future phone integration must resolve an owner-approved ID on the phone,
require review of the exact recipient and content, and distinguish submission
from an actual delivery report. The practice outcomes cannot authorize sending.
