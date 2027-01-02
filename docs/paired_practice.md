# Temperance paired rehearsal

Parked bench only. Keep the offline emergency guide available separately.
Install the Qt extra and the matching velvet-communications rehearsal branch.
Use the normal Founder pairing bench first. Approve one device after comparing
the full ID. Stop that listener and use the same registry, address, port,
trusted certificate and owner-only key for this temporary practice listener.

    python -m velvet_interface.surfaces.pyqt.paired_practice DIRECTORY PRIVATE_IP CERT KEY DEVICE_ID --port 8744

Open Founder device trust on the enrolled phone. Offer practice on Founder,
tap Check paired practice on the phone and choose a response within ten seconds
of the offer. Only the selected device can take the request. No calls, contact
access or location transfers occur. The static keypad is a preview.

Try cancelling after pickup. The phone can still show its local preview, but
Founder rejects the reply. Close the phone prompt or disconnect to test a
missing reply. An expired offer proves nothing about phone connectivity.
Close the window to stop practice and restart the normal pairing bench.
