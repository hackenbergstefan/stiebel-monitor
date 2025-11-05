import logging
import struct
from dataclasses import dataclass
from types import TracebackType
from typing import Self

import can

from .consts import ElsterCanId, ElsterIndex, ElsterMessageType


@dataclass
class ElsterMessage:
    ELSTER_MESSAGE_SIZE = 7

    sender_id: ElsterCanId
    receiver_id: ElsterCanId
    elsterid: ElsterIndex
    data: int | float
    extra: int = 0xFA
    typ: ElsterMessageType = ElsterMessageType.READ

    def __post_init__(self) -> None:
        """Convert data to the appropriate type based on message type and elsterid."""
        if (
            self.data is not None
            and self.typ == ElsterMessageType.RESPONSE
            and (converter := ElsterIndex._TYPE_CONVERSION.get(self.elsterid))  # noqa: SLF001
            is not None
        ):
            self.data = converter[0](self.data)

    @staticmethod
    def from_canmsg(msg: can.Message) -> Self:
        """Create an ElsterMessage from a CAN message."""
        canid, typ, elsterid, extra, value = ElsterMessage._decode_payload(msg.data)
        if value == 0x8000:  # noqa: PLR2004
            # Special value indicating no valid data
            # TODO: True in all cases?
            value = None
        return ElsterMessage(
            sender_id=ElsterCanId(msg.arbitration_id),
            receiver_id=ElsterCanId(canid),
            typ=ElsterMessageType(typ),
            elsterid=ElsterIndex(elsterid),
            extra=extra,
            data=value,
        )

    def to_canmsg(self) -> can.Message:
        """Convert the ElsterMessage to a CAN message."""
        value = self.data
        if converter := ElsterIndex._TYPE_CONVERSION.get(self.elsterid):  # noqa: SLF001
            value = converter[1](self.data)
        return can.Message(
            arbitration_id=self.sender_id,
            data=self._encode_payload(
                canid=self.receiver_id,
                elsterid=self.elsterid,
                value=value,
                is_write=self.typ == ElsterMessageType.WRITE,
            ),
            check=True,
            is_extended_id=False,
        )

    @staticmethod
    def _encode_payload(
        canid: int,
        elsterid: int,
        value: float | None,
        *,
        is_write: bool = False,
    ) -> bytearray:
        """
        Encode a payload for Elster CAN message.

        A detailed description of the payload structure can be found in
        [Telegramm-Aufbau.txt](http://juerg5524.ch/data/Telegramm-Aufbau.txt).
        """
        return bytes(
            [
                ((canid >> 3) & 0xF0) | (0x00 if is_write else 0x01),
                canid & 0x7F,
                0xFA,
            ]
        ) + struct.pack("!HH", elsterid, value)

    @staticmethod
    def _decode_payload(data: bytes) -> tuple[int, int, int, int, int]:
        """
        Decode a payload of Elster CAN message.

        A detailed description of the payload structure can be found in
        [Telegramm-Aufbau.txt](http://juerg5524.ch/data/Telegramm-Aufbau.txt).
        """
        assert len(data) == ElsterMessage.ELSTER_MESSAGE_SIZE
        id_hi, id_lo, extra, elsterid, value = struct.unpack("!BBBHH", data)
        canid = (id_hi & 0xF0) << 3 | (id_lo & 0x7F)

        return canid, id_hi & 0x0F, elsterid, extra, value


class ElsterBus:
    def __init__(
        self,
        can_interface: str = "slcan",
        can_channel: str = "/dev/ttyACM0",
        **kwargs: int,
    ) -> None:
        self.bus = can.Bus(
            interface=can_interface,
            channel=can_channel,
            bitrate=20000,
            **kwargs,
        )
        self.buffer = can.BufferedReader()
        self.notifier = can.Notifier(self.bus, listeners=[self.buffer])

    def transceive(
        self,
        msg: ElsterMessage,
        timeout: float = 10,
    ) -> ElsterMessage | None:
        """
        Send a message and wait for the corresponding response.

        NOTE: All messages in between are discarded!
        """
        self.bus.send(msg.to_canmsg())
        if msg.typ == ElsterMessageType.WRITE:
            return None  # No response expected for write messages
        while True:
            response = self.buffer.get_message(timeout=timeout)
            # Exit if no response is received within the timeout
            if response is None:
                return None
            # Skip messages that are not from the expected sender
            if response.arbitration_id != msg.receiver_id:
                continue
            # Decode the response and check if it matches the requested elsterid
            elster_response = ElsterMessage.from_canmsg(response)
            if elster_response.elsterid != msg.elsterid:
                continue
            logging.getLogger().debug(f"Raw response: {response}")
            return elster_response

    def __enter__(self) -> Self:
        self.bus.__enter__()
        self.notifier.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.notifier.__exit__(exc_type, exc_value, traceback)
        self.bus.__exit__(exc_type, exc_value, traceback)
