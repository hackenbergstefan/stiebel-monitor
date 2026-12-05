import can
import pytest
from stiebel_monitor import (
    ElsterCanId,
    ElsterIndex,
    ElsterMessage,
)


def test_encode_decode():
    payload = bytes.fromhex("3100FA01260000")
    msg = ElsterMessage.from_canmsg(
        can.Message(arbitration_id=ElsterCanId.DCF_MODULE, data=payload)
    )

    msg2 = ElsterMessage(
        sender_id=ElsterCanId.DCF_MODULE,
        receiver_id=ElsterCanId.BOILER,
        elsterid=ElsterIndex.MINUTE,
        data=0,
    )

    assert msg == msg2
    assert msg.to_canmsg().data == payload


def test_stillstandzeit_0_response_converts_seconds_to_minutes():
    msg = ElsterMessage.from_canmsg(
        can.Message(
            arbitration_id=ElsterCanId.MANAGER,
            data=bytes.fromhex("f200fa01cc04e8"),
        )
    )

    assert msg.elsterid == ElsterIndex.STILLSTANDZEIT_0
    assert msg.data == pytest.approx(1256 / 60)
