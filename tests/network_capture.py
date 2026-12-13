"""Reads the DHCP messages of the live system from the network capture of
a test machine, which QEMU writes as a pcap file of Ethernet frames.

The live system identifies itself to DHCPv6 servers by its DUID, and to
DHCPv4 servers by a client identifier of RFC 4361, which holds the type
255, an IAID of 4 bytes, and the same DUID.
"""

import struct
from collections.abc import Iterator

PCAP_HEADER_BYTES = 24
PCAP_RECORD_HEADER_BYTES = 16
PCAP_MAGIC_LITTLE_ENDIAN = (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1")

ETHERNET_HEADER_BYTES = 14
ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_IPV6 = 0x86DD
IPV6_HEADER_BYTES = 40
UDP_HEADER_BYTES = 8
PROTOCOL_UDP = 17

DHCPV4_PORTS = (68, 67)
DHCPV4_OPTIONS_OFFSET = 240
DHCPV4_PAD, DHCPV4_END, DHCPV4_CLIENT_IDENTIFIER = 0, 255, 61

DHCPV6_PORTS = (546, 547)
DHCPV6_OPTIONS_OFFSET = 4
DHCPV6_CLIENT_IDENTIFIER = 1


def ethernet_frames(capture: bytes) -> Iterator[bytes]:
    """Yields the frames of a pcap capture. A frame that QEMU is still
    writing ends the capture."""
    endian = "<" if capture[:4] in PCAP_MAGIC_LITTLE_ENDIAN else ">"
    offset = PCAP_HEADER_BYTES
    while offset + PCAP_RECORD_HEADER_BYTES <= len(capture):
        (included_bytes,) = struct.unpack_from(endian + "I", capture, offset + 8)
        offset += PCAP_RECORD_HEADER_BYTES
        if offset + included_bytes > len(capture):
            return
        yield capture[offset : offset + included_bytes]
        offset += included_bytes


def udp_payload(frame: bytes, ports: tuple[int, int]) -> bytes | None:
    """Returns the payload of a UDP datagram from the first to the second
    port in the frame, or None for any other frame."""
    (ethertype,) = struct.unpack_from("!H", frame, 12)
    ip = ETHERNET_HEADER_BYTES
    if ethertype == ETHERTYPE_IPV4:
        protocol = frame[ip + 9]
        udp = ip + (frame[ip] & 0x0F) * 4
    elif ethertype == ETHERTYPE_IPV6:
        protocol = frame[ip + 6]
        udp = ip + IPV6_HEADER_BYTES
    else:
        return None
    if protocol != PROTOCOL_UDP or struct.unpack_from("!HH", frame, udp) != ports:
        return None
    return frame[udp + UDP_HEADER_BYTES :]


def dhcpv4_client_identifiers(capture: bytes) -> list[bytes]:
    identifiers = []
    for frame in ethernet_frames(capture):
        message = udp_payload(frame, DHCPV4_PORTS)
        if message is None:
            continue
        offset = DHCPV4_OPTIONS_OFFSET
        while offset < len(message) and message[offset] != DHCPV4_END:
            code = message[offset]
            if code == DHCPV4_PAD:
                offset += 1
                continue
            length = message[offset + 1]
            if code == DHCPV4_CLIENT_IDENTIFIER:
                identifiers.append(message[offset + 2 : offset + 2 + length])
            offset += 2 + length
    return identifiers


def dhcpv6_client_identifiers(capture: bytes) -> list[bytes]:
    identifiers = []
    for frame in ethernet_frames(capture):
        message = udp_payload(frame, DHCPV6_PORTS)
        if message is None:
            continue
        offset = DHCPV6_OPTIONS_OFFSET
        while offset + 4 <= len(message):
            code, length = struct.unpack_from("!HH", message, offset)
            if code == DHCPV6_CLIENT_IDENTIFIER:
                identifiers.append(message[offset + 4 : offset + 4 + length])
            offset += 4 + length
    return identifiers
