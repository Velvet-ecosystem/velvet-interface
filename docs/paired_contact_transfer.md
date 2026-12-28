# Paired contact transfer on Founder

This opt-in workflow opens a reviewed draft on an approved phone. It cannot
contact emergency services, verify a recipient's identity or prove delivery.
If you need emergency help, use the phone directly.

## Setup on a private, parked bench

1. Use the matching communications, interface and phone branches. Pair and
   approve a single phone first. Compare its full device ID on both screens.
   Stop the normal pairing or rehearsal listener before reusing its port.
2. Configure the private alias file as described in
   [contact drafts](temperance_contact_drafts.md). Keep phone numbers out of
   that file. Use a trusted account and a private screen. The existing
   owner-present flag controls presentation and is not identity verification.
3. In owner presentation mode with that flag enabled, add these launcher options
   using the existing approved registry, private IPv4 address, port, trusted
   certificate, owner-only key and full device ID.

       --emergency-contacts ALIASES --contact-link REGISTRY IP PORT CERT KEY DEVICE

   The separate --emergency-location flag enables the GPS choice.
   Without the dedicated listener, the local practice workflow remains available.
   Check that the review button explicitly says Share draft and shows the
   expected phone suffix. Practice delivery never transfers a message.

## Check the draft

Open Founder device trust on the phone. Choose Review contact draft and enter
the approved ID and one international number for this session. Independently
check the number. The ID must match exactly, but this does not verify ownership
of the number. There is no persistent phone address book binding.

On Founder choose the alias and person needing help. Review the full message
and choose whether to expose coordinates to the selected phone. Share draft
allows that phone to retrieve the text. Tap Check draft on the phone, verify
the alias, number and message, then tap Open Messages. Both pickup and release
must occur within 30 seconds of the offer. A changed fix or a removed alias
blocks release. Keep Founder on the review screen until release.

Check the message and recipient again in the system composer. Cancel during
bench testing. Never test with an emergency number. The messaging app can keep
a draft. Closing Founder cannot erase an already retrieved draft or recall
release. Founder never reports that the message was sent or delivered.

## Failure checks

Try a mismatched ID, expired offer, cancellation, loss of GPS, revoked device
and disconnection. Start a new review after a failure. The listener has no
automatic resend, status callback or persistent message queue.
