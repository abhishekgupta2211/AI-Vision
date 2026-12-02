"""Target policy (D-133): private/loopback IP literals only."""
from __future__ import annotations

import pytest

from aivision_edge.rtsp import RtspClient
from aivision_edge.target_policy import TargetPolicy, TargetRefused

ALLOWED = ["10.0.0.5", "10.255.255.254", "172.16.0.1", "172.31.255.1", "192.168.1.64", "127.0.0.1", "127.0.0.77",
           "169.254.10.20", "::1", "fd12:3456:789a::10", "fe80::1", "[fd00::5]", " 192.168.0.10 "]
REFUSED = {
    "8.8.8.8": "public_address", "1.1.1.1": "public_address", "172.32.0.1": "public_address", "11.0.0.1": "public_address",
    "2001:4860:4860::8888": "public_address", "::ffff:8.8.8.8": "public_address",
    "100.64.1.1": "not_private", "192.0.2.10": "not_private", "198.18.0.1": "not_private", "240.0.0.1": "not_private",
    "0.0.0.0": "special_address", "::": "special_address", "224.0.0.1": "special_address", "255.255.255.255": "special_address",
    "ff02::1": "special_address",
    "nvr.example.com": "hostname_not_allowed", "localhost": "hostname_not_allowed", "camera": "hostname_not_allowed",
    "127.1": "hostname_not_allowed", "0x7f.0.0.1": "hostname_not_allowed", "010.0.0.1": "hostname_not_allowed",
    "": "invalid",
}


@pytest.mark.parametrize("host", ALLOWED)
def test_private_and_loopback_literals_allowed(host):
    assert TargetPolicy().allows(host)
    assert TargetPolicy().check(host) == TargetPolicy().check(host)  # stable normalisation


@pytest.mark.parametrize("host,code", sorted(REFUSED.items()))
def test_public_special_and_hostnames_refused(host, code):
    with pytest.raises(TargetRefused) as e:
        TargetPolicy().check(host)
    assert e.value.code == code


def test_mapped_private_ipv6_is_judged_as_ipv4():
    assert TargetPolicy().check("::ffff:192.168.1.10") == "192.168.1.10"


def test_extra_cidrs_must_not_be_public():
    pol = TargetPolicy.with_cidrs(["100.64.10.0/24"])  # e.g. a site VPN range the installer adds
    assert pol.allows("100.64.10.7") and not pol.allows("100.64.11.7")
    with pytest.raises(ValueError):
        TargetPolicy.with_cidrs(["8.8.8.0/24"])


def test_rtsp_client_applies_policy_before_any_dial(monkeypatch):
    import socket

    def boom(*a, **k):
        raise AssertionError("a refused target must never be dialled")
    monkeypatch.setattr(socket, "create_connection", boom)
    for host in ("8.8.8.8", "nvr.example.com"):
        with pytest.raises(TargetRefused):
            RtspClient(host, 554, policy=TargetPolicy())
