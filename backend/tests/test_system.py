"""Heartbeat, Quit, idle shutdown and the Start with Windows shortcut (step 1f)."""

from __future__ import annotations

import socket

from offerloop.lifecycle import IDLE_SECONDS, Lifecycle
from offerloop.serve import pick_port


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_shuts_down_only_when_idle_and_not_busy():
    clock = FakeClock()
    life = Lifecycle(clock)
    clock.now += IDLE_SECONDS - 1
    assert not life.should_shut_down(busy=False)  # window closed, but not long enough yet
    clock.now += 2
    assert life.should_shut_down(busy=False)
    assert not life.should_shut_down(busy=True)  # never while Claude is working
    life.beat()  # the window is back
    assert not life.should_shut_down(busy=False)


def test_heartbeat_and_quit_in_dev_mode(client):
    assert client.post("/api/heartbeat").json() == {"can_quit": False}
    reply = client.post("/api/system/quit")
    assert reply.status_code == 409
    assert "developer mode" in reply.json()["detail"]


def test_quit_stops_a_launched_backend(client):
    stopped = []
    client.app.state.lifecycle.on_quit = lambda: stopped.append(True)
    assert client.post("/api/heartbeat").json() == {"can_quit": True}
    assert client.post("/api/system/quit").json() == {"ok": True}
    client.app.state.lifecycle.quit()  # what the 0.5 s timer will do
    assert stopped


def test_start_with_windows_makes_and_removes_the_shortcut(client):
    link = client.app.state.startup.link  # inside the test's temporary folder
    settings = client.get("/api/settings").json()

    on = client.put("/api/settings", json=settings | {"start_with_windows": True})
    assert on.status_code == 200 and on.json()["start_with_windows"] is True
    assert link.is_file()

    off = client.put("/api/settings", json=settings | {"start_with_windows": False})
    assert off.json()["start_with_windows"] is False
    assert not link.exists()


def test_pick_port_avoids_a_taken_port():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        busy_port = taken.getsockname()[1]
        assert pick_port(busy_port) != busy_port
