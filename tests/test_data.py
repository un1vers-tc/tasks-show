import os
import signal
import subprocess
import time

import psutil

from tareas import data


def test_sample_lists_this_process_with_sane_figures():
    collector = data.Collector()
    collector.want_network_details = True
    collector.sample()
    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        pass
    collector.sample()
    snap = collector.latest
    me = next(p for p in snap.processes if p.pid == os.getpid())
    assert 40 < me.cpu < 160
    assert abs(me.rss - psutil.Process().memory_info().rss) < 30e6
    assert 0 <= snap.mem <= 100 and 0 <= snap.disk <= 100 and len(snap.cores) == psutil.cpu_count()
    assert collector.count == 2 and collector.events


def test_signal_only_reaches_the_expected_process():
    child = subprocess.Popen(["sleep", "30"])
    started = data.read_stat(child.pid)[3]
    assert data.send_signal(child.pid, started + 1, signal.SIGTERM) == "gone"  # PID reused
    assert child.poll() is None
    assert data.send_signal(child.pid, started, signal.SIGTERM) == "ok"
    child.wait(2)
    assert data.send_signal(child.pid, started, signal.SIGTERM) == "gone"


def test_permission_denied_is_reported():
    if os.geteuid() == 0:
        return
    assert data.send_signal(1, data.read_stat(1)[3], signal.SIGTERM) == "denied"


def test_connections_access_denied(monkeypatch):
    def deny(kind):
        raise psutil.AccessDenied()

    monkeypatch.setattr(psutil, "net_connections", deny)
    collector = data.Collector()
    collector.want_network_details = True
    collector.sample()
    assert collector.connections == [] and "PERMISO" in collector.connections_note


def test_strange_process_name(tmp_path):
    path = tmp_path / "a) R (漢"
    path.write_bytes(open("/bin/sleep", "rb").read())
    path.chmod(0o755)
    child = subprocess.Popen([str(path), "30"])
    try:
        time.sleep(0.1)
        assert data.read_stat(child.pid)[0].startswith("a) R (")
        collector = data.Collector()
        collector.sample()
        assert any(p.pid == child.pid and "漢" not in p.name for p in collector.latest.processes)
    finally:
        child.kill()
        child.wait()
