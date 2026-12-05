import argparse
import configparser
import logging
import time

import paho.mqtt.client as mqtt

from stiebel_monitor.elster import (
    ElsterBus,
    ElsterCanId,
    ElsterIndex,
    ElsterMessage,
    ElsterMessageType,
)

logging.basicConfig(level=logging.DEBUG)


def parse_elster_property(value: str) -> tuple[ElsterCanId, ElsterIndex]:
    value = value.strip()
    if not (value.startswith("(") and value.endswith(")")):
        raise ValueError(value)

    try:
        receiver, elster_index = value[1:-1].split(",")
    except ValueError as exc:
        raise ValueError(value) from exc

    receiver = receiver.strip().upper()
    elster_index = elster_index.strip().upper()
    try:
        return ElsterCanId[receiver], ElsterIndex[elster_index]
    except KeyError as exc:
        raise ValueError(value) from exc


def mqtt_connect(broker: str, user: str, password: str) -> mqtt.Client:
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="stiebel-monitor",
        clean_session=False,
    )
    client.username_pw_set(user, password)
    client.connect(broker)
    client.subscribe("heating/set/+", qos=2)
    client.loop_start()
    return client


def can_connect(interface: str, channel: str) -> ElsterBus:
    return ElsterBus(can_interface=interface, can_channel=channel)


def mqtt_message_callback(msg: mqtt.MQTTMessage, bus: ElsterBus) -> None:
    if not msg.topic.startswith("heating/set/"):
        return

    try:
        data = float(msg.payload)
    except ValueError:
        data = msg.payload.decode()
    msg = ElsterMessage(
        sender_id=ElsterCanId.DCF_MODULE,
        receiver_id=ElsterCanId.BOILER,
        elsterid=ElsterIndex[msg.topic.split("/")[-1].upper()],
        data=data,
        typ=ElsterMessageType.WRITE,
    )
    logging.getLogger().debug(f"Sending {msg}")
    bus.transceive(msg)


def main_loop(
    mqttc: mqtt.Client,
    bus: ElsterBus,
    elster_properties: list[tuple[ElsterCanId, ElsterIndex]],
    publish_interval: int,
) -> None:
    with bus:
        mqttc.on_message = lambda _client, _userdata, msg: mqtt_message_callback(
            msg, bus
        )
        while True:
            for receiver, prop in elster_properties:
                try:
                    rsp = bus.transceive(
                        ElsterMessage(
                            sender_id=ElsterCanId.DCF_MODULE,
                            receiver_id=receiver,
                            elsterid=prop,
                            data=0,
                        )
                    )
                    logging.getLogger().debug(rsp)
                    mqttc.publish(f"heating/{prop.name.lower()}", rsp.data, qos=1)
                except Exception:
                    logging.getLogger().exception(f"Error reading {prop.name}")
            time.sleep(publish_interval)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "elster_properties",
        metavar="(RECEIVER, ELSTER_INDEX)",
        nargs="*",
        type=parse_elster_property,
        help="Receiver and Elster index pairs to query",
    )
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
    group = parser.add_argument_group("MQTT settings")
    group.add_argument(
        "--mqtt-broker",
        help="MQTT broker address",
    )
    group.add_argument(
        "--mqtt-user",
        help="MQTT username",
    )
    group.add_argument(
        "--mqtt-password",
        help="MQTT password",
    )
    group.add_argument(
        "--mqtt-publish-interval",
        help="Interval in seconds between publishing values",
        type=int,
        default=30,
    )
    config = configparser.ConfigParser()
    config.read("config.ini")
    parser.set_defaults(
        can_interface=config.get("can", "interface", fallback=None),
        can_channel=config.get("can", "channel", fallback=None),
        mqtt_broker=config.get("mqtt", "broker", fallback=None),
        mqtt_user=config.get("mqtt", "user", fallback=None),
        mqtt_password=config.get("mqtt", "password", fallback=None),
        elster_properties=[
            parse_elster_property(stripped)
            for line in indices.splitlines()
            if (stripped := line.strip())
        ]
        if (indices := config.get("main", "elster_indices", fallback=None))
        else None,
    )
    args = parser.parse_args()
    mqttc = mqtt_connect(args.mqtt_broker, args.mqtt_user, args.mqtt_password)
    bus = can_connect(args.can_interface, args.can_channel)
    main_loop(mqttc, bus, args.elster_properties, args.mqtt_publish_interval)
