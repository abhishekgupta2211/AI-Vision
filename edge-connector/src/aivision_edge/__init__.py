"""aivision_edge: the Technobren AI Vision Edge Connector (Windows-first).

The connector runs on a PC at the customer site, next to the DVR/NVR. It pairs with the cloud once (pairing code plus a
6-digit match code confirmed in the dashboard), keeps its device secret and the recorder credentials encrypted with
Windows DPAPI, registers recorders and their channels, sends heartbeats with reported recorder state, follows the desired
state (which channels to forward) and stops at once when the device is revoked.

Safety rules built in: only private or loopback IP literals are ever dialled (target policy), at most one credentialed
attempt per recorder per add or per 5 minutes after an authentication failure (canary rule, so a wrong password can never
lock a recorder), and credentials are redacted from every log line.

Entry point: python -m aivision_edge --help
"""
__version__ = "0.1.0"
USER_AGENT = f"aivision-edge/{__version__}"
