# SPDX-License-Identifier: GPL-3.0-only
"""Explicit private-LAN draft or rehearsal transfer for the Founder owner surface."""
import ipaddress
from pathlib import Path
from threading import Thread


def start_link(settings, app, *, practice=False):
    from velvet_communications.pairing_host import PairingBench

    root, address, port, certificate, key, device = settings
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.ip_network(net) for net in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("expected a private LAN address")
    if Path(key).stat().st_mode & 0o077 or not 1 <= int(port) <= 65535:
        raise ValueError("check private key permissions and port")
    if practice:
        from velvet_communications.temperance import PracticeSlot

        slot = PracticeSlot(device)
        options = {"practice": slot}
    else:
        from velvet_communications.contact_offer import ContactOffer

        slot = ContactOffer(device)
        options = {"drafts": slot}
    server = PairingBench((str(ip), int(port)), Path(root), "founder",
                          Path(certificate), Path(key), **options)
    try:
        if (device, "active") not in server.registry.devices():
            raise ValueError("select an approved phone")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
    except Exception:
        server.server_close()
        raise

    def stop():
        slot.cancel()
        server.shutdown()
        thread.join()
        server.server_close()

    app.aboutToQuit.connect(stop)
    return slot
