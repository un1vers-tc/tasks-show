"""System data, collected in a background thread so the interface never waits for it.

psutil provides the system-wide figures. The per-process loop reads /proc directly:
with hundreds of processes every second it is several times lighter.
"""

from __future__ import annotations

import os
import pwd
import shutil
import signal
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from .canvas import clean

HISTORY = 400  # samples kept for the charts
_TICKS = os.sysconf("SC_CLK_TCK")
_PAGE = os.sysconf("SC_PAGE_SIZE")
_MAIN_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "cpu-thermal", "acpitz")


@dataclass(slots=True)
class Process:
    pid: int
    name: str
    user: str
    uid: int
    cpu: float  # % of one core, like htop
    mem: float
    rss: int
    state: str
    command: str
    started: int  # kernel start time: tells apart two processes that reuse a PID


@dataclass(slots=True)
class Connection:
    local: str
    remote: str
    status: str
    pid: int | None
    name: str


@dataclass(slots=True)
class Snapshot:
    time: float = 0.0
    cpu: float = 0.0
    cores: list[float] = field(default_factory=list)
    freq: float = 0.0
    load: tuple[float, float, float] = (0.0, 0.0, 0.0)
    temp: float | None = None
    mem_used: int = 0
    mem_total: int = 1
    swap_used: int = 0
    swap_total: int = 0
    disk_used: int = 0
    disk_total: int = 1
    down: float = 0.0
    up: float = 0.0
    processes: list[Process] = field(default_factory=list)

    @property
    def mem(self) -> float:
        return self.mem_used / self.mem_total * 100

    @property
    def swap(self) -> float:
        return self.swap_used / self.swap_total * 100 if self.swap_total else 0.0

    @property
    def disk(self) -> float:
        return self.disk_used / self.disk_total * 100


def _distro() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return "Linux"


def read_stat(pid: int) -> tuple[str, str, int, int, int] | None:
    """(name, state, cpu ticks, start time, resident pages) or None if the process is gone."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as file:
            raw = file.read()
        # The name is in parentheses and may itself contain spaces and parentheses.
        left, right = raw.index(b"("), raw.rindex(b")")
        rest = raw[right + 2 :].split()
        return (
            raw[left + 1 : right].decode("utf-8", "replace"),
            rest[0].decode(),
            int(rest[11]) + int(rest[12]),
            int(rest[19]),
            int(rest[21]),
        )
    except (OSError, ValueError, IndexError):
        return None


def send_signal(pid: int, started: int, sig: signal.Signals) -> str:
    """Signal a process. Returns "ok", "gone" or "denied".

    The start time must match, so a PID reused by another process is never signalled.
    """
    stat = read_stat(pid)
    if stat is None or stat[3] != started:
        return "gone"
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        return "gone"
    except PermissionError:
        return "denied"
    return "ok"


class GpuReader:
    """GPU usage from one long-lived nvidia-smi, or from sysfs on AMD."""

    def __init__(self):
        self.value: dict | None = None
        self._process: subprocess.Popen | None = None
        self._amd = next(iter(Path("/sys/class/drm").glob("card*/device/gpu_busy_percent")), None)

    def start(self) -> None:
        if self._process or not shutil.which("nvidia-smi"):
            return
        query = "name,utilization.gpu,temperature.gpu,memory.used,memory.total"
        try:
            self._process = subprocess.Popen(
                ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits", "-l", "2"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
        except OSError:
            return
        threading.Thread(target=self._read, args=(self._process,), daemon=True).start()

    def _read(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            parts = [part.strip() for part in line.split(",")]
            if len(parts) < 5:
                continue

            def number(text: str) -> float | None:
                try:
                    return float(text)
                except ValueError:  # "[N/A]" on some models
                    return None

            usage = number(parts[-4])
            if usage is not None:
                name = parts[0].replace("NVIDIA ", "").replace("GeForce ", "").replace(" Laptop GPU", "")
                self.value = {"name": clean(name), "usage": usage, "temp": number(parts[-3]),
                              "used": number(parts[-2]), "total": number(parts[-1])}

    def poll_amd(self) -> None:
        if self._amd and not self._process:
            try:
                self.value = {"name": "AMD", "usage": float(self._amd.read_text()), "temp": None, "used": None, "total": None}
            except (OSError, ValueError):
                pass  # keep the last reading

    def stop(self) -> None:
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(1)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None


class Collector:
    """Samples the system every `interval` seconds and publishes `latest`."""

    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self.latest = Snapshot()
        self.count = 0  # increases with every sample; the interface watches it
        self.paused = False
        self.want_gpu = False  # styles switch on only what they show
        self.want_network_details = False
        self.connections: list[Connection] = []
        self.connections_note = ""
        self.events: deque[tuple[float, str, str]] = deque(maxlen=300)  # time, kind, text
        self.history = {name: deque([0.0] * 2, maxlen=HISTORY) for name in ("cpu", "mem", "down", "up", "gpu")}
        self.gpu = GpuReader()
        self.host, self.kernel = os.uname().nodename, os.uname().release
        self.distro = _distro()
        self.boot = psutil.boot_time()
        self.error = ""
        self._cpu_times: dict[int, tuple[int, int]] = {}
        self._details: dict[int, tuple[int, str, str, int]] = {}  # pid: start, name, command, uid
        self._users: dict[int, str] = {}
        self._last_time = time.monotonic()
        self._last_net: tuple[int, int] | None = None
        self._freq, self._temp = 0.0, None
        self._next_slow = self._next_connections = 0.0
        self._names: dict[int, str] | None = None
        self._spiking = self._bursting = False
        self._wake = threading.Event()
        self._stopped = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        psutil.cpu_percent(percpu=True)
        self._thread = threading.Thread(target=self._run, name="datos", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopped = True
        self._wake.set()
        self.gpu.stop()

    def poke(self) -> None:
        """Take a new sample soon (after a setting changes)."""
        self._wake.set()

    def _run(self) -> None:
        self._wake.wait(0.15)  # a first short interval gives real CPU figures quickly
        while not self._stopped:
            self._wake.clear()
            if not self.paused:
                try:
                    self.sample()
                    self.error = ""
                except Exception as error:  # keep monitoring whatever a single sample hits
                    self.error = f"{type(error).__name__}: {error}"
            self._wake.wait(self.interval)

    # --- One sample -------------------------------------------------------------------

    def sample(self) -> None:
        now = time.monotonic()
        elapsed = max(0.05, now - self._last_time)
        self._last_time = now
        if now >= self._next_slow:
            self._next_slow = now + 4
            self._read_sensors()

        cores = psutil.cpu_percent(percpu=True)
        memory, swap = psutil.virtual_memory(), self._swap()
        try:
            disk = shutil.disk_usage("/")
            disk_used, disk_total = disk.used, disk.total or 1
        except OSError:
            disk_used, disk_total = 0, 1
        down, up = self._network(elapsed)
        snapshot = Snapshot(
            time=now, cpu=sum(cores) / max(1, len(cores)), cores=cores, freq=self._freq, load=os.getloadavg(),
            temp=self._temp, mem_used=memory.total - memory.available, mem_total=memory.total,
            swap_used=swap[0], swap_total=swap[1], disk_used=disk_used, disk_total=disk_total,
            down=down, up=up, processes=self._processes(elapsed, memory.total),
        )
        for name in ("cpu", "mem", "down", "up"):
            self.history[name].append(getattr(snapshot, name))
        if self.gpu.value:
            self.history["gpu"].append(self.gpu.value["usage"])
        self._log_events(snapshot)
        if self.want_network_details and now >= self._next_connections:
            self._next_connections = now + 3
            self._read_connections(snapshot)
        if self.want_gpu:
            self.gpu.start()
            self.gpu.poll_amd()
        else:
            self.gpu.stop()
        self.latest = snapshot
        self.count += 1

    @staticmethod
    def _swap() -> tuple[int, int]:
        try:
            swap = psutil.swap_memory()
            return swap.used, swap.total
        except (OSError, RuntimeError):
            return 0, 0

    def _read_sensors(self) -> None:
        try:
            freq = psutil.cpu_freq()
            self._freq = freq.current if freq else 0.0
        except (OSError, NotImplementedError, AttributeError):
            self._freq = 0.0
        self._temp = None
        try:
            sensors = psutil.sensors_temperatures()
            for name in _MAIN_SENSORS:
                if sensors.get(name):
                    self._temp = sensors[name][0].current
                    break
        except (OSError, AttributeError, ValueError):
            pass

    def _network(self, elapsed: float) -> tuple[float, float]:
        received = sent = 0
        try:
            for name, card in psutil.net_io_counters(pernic=True).items():
                # Skip loopback and virtual cards, which would count the same traffic twice.
                if name != "lo" and not name.startswith(("veth", "br-", "docker", "virbr")):
                    received += card.bytes_recv
                    sent += card.bytes_sent
        except OSError:
            pass
        last, self._last_net = self._last_net, (received, sent)
        if last is None:
            return 0.0, 0.0
        return max(0.0, (received - last[0]) / elapsed), max(0.0, (sent - last[1]) / elapsed)

    def _user(self, uid: int) -> str:
        if uid not in self._users:
            try:
                self._users[uid] = clean(pwd.getpwuid(uid).pw_name)
            except KeyError:
                self._users[uid] = str(uid)
        return self._users[uid]

    def _processes(self, elapsed: float, total_memory: int) -> list[Process]:
        result, times, details = [], {}, {}
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            pid = int(entry)
            stat = read_stat(pid)
            if stat is None:
                continue
            name, state, ticks, started, pages = stat
            known = self._details.get(pid)
            if known is None or known[0] != started or known[1] != name:  # new, or it ran exec()
                try:
                    uid = os.stat(f"/proc/{pid}").st_uid
                    with open(f"/proc/{pid}/cmdline", "rb") as file:
                        raw = file.read(4096)
                except OSError:
                    continue
                command = raw.replace(b"\0", b" ").decode("utf-8", "replace").strip()
                known = (started, name, clean(command) or f"[{clean(name)}]", uid)
            details[pid] = known
            times[pid] = (started, ticks)
            before = self._cpu_times.get(pid)
            cpu = (ticks - before[1]) / _TICKS / elapsed * 100 if before and before[0] == started else 0.0
            rss = pages * _PAGE
            result.append(Process(pid, clean(name), self._user(known[3]), known[3], cpu,
                                  rss / total_memory * 100, rss, state, known[2], started))
        self._cpu_times, self._details = times, details
        return result

    # --- Event log and connections (Consola) --------------------------------------------

    def _log_events(self, snapshot: Snapshot) -> None:
        stamp = time.time()
        names = {p.pid: p.name for p in snapshot.processes}
        if self._names is not None:
            new = [pid for pid in names if pid not in self._names]
            gone = [pid for pid in self._names if pid not in names]
            for kind, pids, source in (("+", new, names), ("-", gone, self._names)):
                verb = "PROC.NUEVO" if kind == "+" else "PROC.FIN"
                for pid in pids[:4]:
                    self.events.append((stamp, kind, f"{verb} {source[pid]} [{pid}]"))
                if len(pids) > 4:
                    self.events.append((stamp, kind, f"{verb} y {len(pids) - 4} más"))
        else:
            self.events.append((stamp, "i", f"MONITOR ACTIVO: {len(names)} procesos"))
        self._names = names
        spiking = snapshot.cpu > 75
        if spiking and not self._spiking:
            self.events.append((stamp, "!", f"PICO.CPU {snapshot.cpu:.0f}%"))
        bursting = snapshot.down + snapshot.up > 2_000_000
        if bursting and not self._bursting:
            self.events.append((stamp, "!", f"RÁFAGA.RED {(snapshot.down + snapshot.up) / 1e6:.1f} MB/s"))
        self._spiking, self._bursting = spiking, bursting

    def _read_connections(self, snapshot: Snapshot) -> None:
        names = {p.pid: p.name for p in snapshot.processes}
        try:
            found = psutil.net_connections(kind="inet")
        except (psutil.Error, OSError):
            self.connections, self.connections_note = [], "SIN PERMISO PARA VER CONEXIONES"
            return

        def address(value) -> str:
            if not value:
                return "*"
            ip = value.ip.removeprefix("::ffff:")
            return f"[{ip}]:{value.port}" if ":" in ip else f"{ip}:{value.port}"

        order = {"ESTABLISHED": 0, "LISTEN": 2}
        found = sorted(found, key=lambda c: (order.get(c.status, 1 if c.raddr else 3), c.pid or 0))[:60]
        self.connections = [
            Connection(address(c.laddr), address(c.raddr), "UDP" if c.status == "NONE" else c.status, c.pid,
                       names.get(c.pid, "?") if c.pid else "-")
            for c in found
        ]
        self.connections_note = ""
