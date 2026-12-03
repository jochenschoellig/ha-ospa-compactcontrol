"""Wire format, checked against the test vectors and the recorded messages of the API repository."""

import json

import pytest

from custom_components.ospa_compactcontrol.ospa import BY_NAME, DATAPOINTS, protocol

from .conftest import MESSAGES, load_messages


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("", "c4b96d3875475a4d957d1e25e5fb870ed3f6d739"),
        ("secret", "de59e196f6c9511eeaa186aede1b0108688d5bcd"),
    ],
)
def test_access_key_back(password: str, expected: str) -> None:
    assert protocol.access_key_back("848873933", password) == expected


def test_login_answer_matches_recording() -> None:
    frames = load_messages("login.jsonl")
    challenge = json.loads(frames[0]["data"])["accessKey"]
    answer = next(f["data"] for f in frames if f["dir"] == "out" and "accessKeyBack" in f["data"])
    assert json.loads(protocol.login_answer(challenge)) == json.loads(answer)


def test_url() -> None:
    assert protocol.url("192.0.2.10") == "ws://192.0.2.10:56525/user"
    assert protocol.url("2001:db8::1", 1234) == "ws://[2001:db8::1]:1234/user"


def test_datapoints_strips_prefix_and_protocol_keys() -> None:
    message = {"m_TempIst_1_2": 20.3, "accessAllowed": True, "code": 200}
    assert protocol.datapoints(message) == {"TempIst_1_2": 20.3}


def test_write_frame() -> None:
    assert protocol.write_frame("TempSoll_1", 28.2) == '{"m_TempSoll_1":28.2}'


def test_recorded_full_state_has_every_catalog_datapoint() -> None:
    state: dict = {}
    for frame in load_messages("login.jsonl"):
        if frame["dir"] == "in":
            state.update(protocol.datapoints(json.loads(frame["data"])))
    assert set(state) == {dp.name for dp in DATAPOINTS}


@pytest.mark.parametrize("path", sorted(MESSAGES.glob("*.jsonl")), ids=lambda p: p.name)
def test_every_recorded_datapoint_is_in_the_catalog(path) -> None:
    for frame in load_messages(path.name):
        for name in protocol.datapoints(json.loads(frame["data"])):
            assert name in BY_NAME, name
