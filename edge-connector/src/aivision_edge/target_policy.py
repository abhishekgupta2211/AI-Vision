"""Target policy (D-133): the connector dials only IP literals in private or loopback ranges.

Checked on every dial, before any packet is sent and before any credential is used:
- host names are refused outright (no DNS lookup is made, so a name that resolves to a public address, or that is
  re-pointed later, can never receive a recorder credential);
- the address must be an IPv4/IPv6 literal inside an allowed range: RFC 1918 (10/8, 172.16/12, 192.168/16), loopback
  (127/8, ::1), IPv4 link-local (169.254/16, camera fallback addresses), IPv6 unique-local (fc00::/7) and link-local
  (fe80::/10); plus CIDRs the installer added, which must themselves be non-global;
- unspecified, multicast, broadcast, CGNAT (100.64/10), documentation, benchmarking, reserved and every public address
  are refused; IPv4-mapped IPv6 addresses are judged by their IPv4 address.
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field

ALLOWED_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


class TargetRefused(ValueError):
    def __init__(self, host: str, reason: str, code: str) -> None:
        super().__init__(f"target {host!r} refused: {reason}")
        self.host, self.reason, self.code = host, reason, code


def _parse(host: str):
    h = host.strip()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    try:
        return ipaddress.ip_address(h)
    except ValueError:
        return None


@dataclass(frozen=True)
class TargetPolicy:
    extra_networks: tuple = field(default_factory=tuple)

    @classmethod
    def with_cidrs(cls, cidrs: list[str] | tuple[str, ...]) -> "TargetPolicy":
        nets = []
        for c in cidrs:
            n = ipaddress.ip_network(c, strict=False)
            if n.is_global or n.is_multicast or n.is_unspecified:
                raise ValueError(f"CIDR {c} is public or special; only private ranges can be added")
            nets.append(n)
        return cls(tuple(nets))

    def check(self, host: str) -> str:
        """Return the normalised IP literal, or raise TargetRefused."""
        if not isinstance(host, str) or not host.strip():
            raise TargetRefused(str(host), "empty address", "invalid")
        ip = _parse(host)
        if ip is None:
            raise TargetRefused(host, "host names are not allowed; use the recorder's private IP address", "hostname_not_allowed")
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if ip.is_unspecified or ip.is_multicast or (isinstance(ip, ipaddress.IPv4Address) and ip == ipaddress.IPv4Address("255.255.255.255")):
            raise TargetRefused(host, "unspecified, multicast and broadcast addresses are not recorders", "special_address")
        bare = ipaddress.ip_address(str(ip).split("%")[0])
        for net in ALLOWED_NETWORKS + tuple(self.extra_networks):
            if bare.version == net.version and bare in net:
                return str(ip)
        if ip.is_global:
            raise TargetRefused(host, "public addresses are never dialled", "public_address")
        raise TargetRefused(host, "the address is not in a private or loopback range", "not_private")

    def allows(self, host: str) -> bool:
        try:
            self.check(host)
            return True
        except TargetRefused:
            return False
