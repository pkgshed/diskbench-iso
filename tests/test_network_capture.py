"""Checks how the boot tests read DHCP messages from a network capture,
on frames that the test builds itself."""

import struct

from network_capture import dhcpv4_client_identifiers, dhcpv6_client_identifiers

CLIENT_IDENTIFIER = b"\xff\x01\x02\x03\x04" + b"\x00\x04" + bytes(range(16))
DUID = b"\x00\x04" + bytes(range(16))


def pcap(*frames: bytes) -> bytes:
    header = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    records = b"".join(
        struct.pack("<IIII", 0, 0, len(frame), len(frame)) + frame for frame in frames
    )
    return header + records


def ethernet(ethertype: int, payload: bytes) -> bytes:
    return (
        b"\x33\x33\x00\x01\x00\x02"
        + b"\x52\x54\x00\x12\x34\x56"
        + struct.pack("!H", ethertype)
        + payload
    )


def udp(source_port: int, destination_port: int, payload: bytes) -> bytes:
    return struct.pack("!HHHH", source_port, destination_port, 8 + len(payload), 0) + payload


def ipv4_udp(source_port: int, destination_port: int, payload: bytes) -> bytes:
    datagram = udp(source_port, destination_port, payload)
    header = struct.pack(
        "!BBHHHBBH4s4s", 0x45, 0, 20 + len(datagram), 0, 0, 64, 17, 0, bytes(4), b"\xff" * 4
    )
    return ethernet(0x0800, header + datagram)


def ipv6_udp(source_port: int, destination_port: int, payload: bytes) -> bytes:
    datagram = udp(source_port, destination_port, payload)
    header = struct.pack("!IHBB16s16s", 0x60000000, len(datagram), 17, 1, bytes(16), bytes(16))
    return ethernet(0x86DD, header + datagram)


def dhcpv4_discover(client_identifier: bytes) -> bytes:
    options = (
        b"\x35\x01\x01"
        + b"\x00"
        + bytes([61, len(client_identifier)])
        + client_identifier
        + b"\xff"
    )
    return ipv4_udp(68, 67, bytes(236) + b"\x63\x82\x53\x63" + options)


def dhcpv6_solicit(duid: bytes) -> bytes:
    options = struct.pack("!HH", 8, 2) + b"\x00\x00" + struct.pack("!HH", 1, len(duid)) + duid
    return ipv6_udp(546, 547, b"\x01\x12\x34\x56" + options)


def test_reads_the_client_identifier_of_dhcpv4() -> None:
    capture = pcap(dhcpv4_discover(CLIENT_IDENTIFIER))
    assert dhcpv4_client_identifiers(capture) == [CLIENT_IDENTIFIER]


def test_reads_the_client_identifier_of_dhcpv6() -> None:
    capture = pcap(dhcpv6_solicit(DUID))
    assert dhcpv6_client_identifiers(capture) == [DUID]


def test_skips_other_frames() -> None:
    capture = pcap(ipv4_udp(53, 53, b"dns"), ethernet(0x0806, bytes(28)), dhcpv6_solicit(DUID))
    assert dhcpv4_client_identifiers(capture) == []
    assert dhcpv6_client_identifiers(capture) == [DUID]


def test_stops_at_a_frame_that_qemu_is_still_writing() -> None:
    capture = pcap(dhcpv4_discover(CLIENT_IDENTIFIER), dhcpv4_discover(CLIENT_IDENTIFIER))
    assert dhcpv4_client_identifiers(capture[:-10]) == [CLIENT_IDENTIFIER]
