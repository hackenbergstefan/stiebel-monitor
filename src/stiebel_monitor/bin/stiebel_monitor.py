import argparse
import logging

from stiebel_monitor.consts import ElsterMessageType
from stiebel_monitor.elster import ElsterBus, ElsterCanId, ElsterIndex, ElsterMessage

logging.basicConfig(level=logging.INFO)


def read(bus: ElsterBus, indices: list[ElsterIndex], *, skip_none: bool = True) -> None:
    for prop in indices:
        rsp = bus.transceive(
            ElsterMessage(
                sender_id=ElsterCanId.DCF_MODULE,
                receiver_id=ElsterCanId.BOILER,
                elsterid=prop,
                data=0,
            )
        )
        logging.getLogger().debug(rsp)
        if rsp.data is not None or not skip_none:
            print(prop.name, rsp.data)  # noqa: T201


def write(bus: ElsterBus, index: ElsterIndex, value: int) -> None:
    bus.transceive(
        ElsterMessage(
            typ=ElsterMessageType.WRITE,
            sender_id=ElsterCanId.DCF_MODULE,
            receiver_id=ElsterCanId.BOILER,
            elsterid=index,
            data=value,
        )
    )
    read(bus, [index])


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_argument_group("CAN interface")
    group.add_argument(
        "--can-interface",
        default="slcan",
        help="CAN interface to use",
    )
    group.add_argument(
        "--can-channel",
        default="/dev/ttyACM0",
        help="CAN channel to use",
    )
    group = parser.add_argument_group("Logging")
    group.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    subparsers = parser.add_subparsers()
    read_parser = subparsers.add_parser("read", help="Read values from Elster")
    read_parser.add_argument(
        "--skip-none",
        action="store_true",
        help="Do not print None values",
    )
    read_parser.add_argument(
        "ELSTER_INDICES",
        nargs="+",
        type=lambda s: ElsterIndex[s.upper()],
        help="Elster indices to query",
    )

    write_parser = subparsers.add_parser("write", help="Write values to Elster")

    write_parser.add_argument(
        "ELSTER_INDEX",
        type=lambda s: ElsterIndex[s.upper()],
        help="Elster index to write",
    )
    write_parser.add_argument(
        "VALUE",
        type=int,
        help="Value to write to the Elster index",
    )

    args = parser.parse_args()
    logging.getLogger().setLevel(logging.DEBUG if args.verbose else logging.INFO)

    bus = ElsterBus(
        can_interface=args.can_interface,
        can_channel=args.can_channel,
    )
    if (value := getattr(args, "VALUE", None)) is not None:
        write(bus, args.ELSTER_INDEX, value)
    elif hasattr(args, "ELSTER_INDICES"):
        read(bus, args.ELSTER_INDICES, skip_none=args.skip_none)
