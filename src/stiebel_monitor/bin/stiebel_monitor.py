import argparse
import logging

from stiebel_monitor.elster import ElsterBus, ElsterCanId, ElsterIndex, ElsterMessage

logging.basicConfig(level=logging.INFO)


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

    args = parser.parse_args()
    logging.getLogger().setLevel(logging.DEBUG if args.verbose else logging.INFO)

    bus = ElsterBus(
        can_interface=args.can_interface,
        can_channel=args.can_channel,
    )
    for prop in args.ELSTER_INDICES:
        rsp = bus.transceive(
            ElsterMessage(
                sender_id=ElsterCanId.DCF_MODULE,
                receiver_id=ElsterCanId.BOILER,
                elsterid=prop,
                data=0,
            )
        )
        logging.getLogger().debug(rsp)
        if rsp.data is not None or not args.skip_none:
            print(prop.name, rsp.data)  # noqa: T201
