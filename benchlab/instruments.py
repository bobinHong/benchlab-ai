"""계측기 드라이버. SCPI 명령은 config의 commands 표로 덮어쓸 수 있다
(OWON 펌웨어 버전마다 명령 철자가 다를 수 있어 코드가 아니라 설정에 둔다)."""
from __future__ import annotations

import csv
import shutil
import subprocess
from pathlib import Path

DEFAULT_CMDS = {
    "psu": {  # OWON SPE8205
        "idn": "*IDN?", "set_v": "VOLT {v:.3f}", "set_i": "CURR {i:.3f}",
        "out_on": "OUTP ON", "out_off": "OUTP OFF",
        "meas_v": "MEAS:VOLT?", "meas_i": "MEAS:CURR?",
    },
    "dmm": {  # OWON XDM1241
        "idn": "*IDN?", "conf_vdc": "CONF:VOLT:DC AUTO", "read": "MEAS:VOLT:DC?",
    },
    "load": {  # OWON OEL1530 전자부하
        "idn": "*IDN?", "mode_cc": "FUNC CURR", "set_i": "CURR {i:.4f}",
        "in_on": "INP ON", "in_off": "INP OFF",
        "meas_v": "MEAS:VOLT?", "meas_i": "MEAS:CURR?",
    },
}


def _f(s: str) -> float:
    return float(s.split(",")[0].strip())


class _Scpi:
    role = ""

    def __init__(self, tr, cmds: dict | None = None):
        self.tr = tr
        self.c = {**DEFAULT_CMDS[self.role], **(cmds or {})}

    def idn(self) -> str:
        return self.tr.query(self.c["idn"])

    def close(self):
        self.tr.close()


class PowerSupply(_Scpi):
    role = "psu"

    def set(self, v: float, ilim: float):
        self.tr.write(self.c["set_v"].format(v=v))
        self.tr.write(self.c["set_i"].format(i=ilim))

    def output(self, on: bool):
        self.tr.write(self.c["out_on" if on else "out_off"])

    def measure(self) -> tuple[float, float]:
        return _f(self.tr.query(self.c["meas_v"])), _f(self.tr.query(self.c["meas_i"]))


class Multimeter(_Scpi):
    role = "dmm"

    def setup_vdc(self):
        self.tr.write(self.c["conf_vdc"])

    def read(self, n: int = 3) -> float:
        vals = [_f(self.tr.query(self.c["read"])) for _ in range(n)]
        return sum(vals) / len(vals)


class ElectronicLoad(_Scpi):
    role = "load"

    def set_cc(self, i: float):
        self.tr.write(self.c["mode_cc"])
        self.tr.write(self.c["set_i"].format(i=i))

    def input(self, on: bool):
        self.tr.write(self.c["in_on" if on else "in_off"])

    def measure(self) -> tuple[float, float]:
        return _f(self.tr.query(self.c["meas_v"])), _f(self.tr.query(self.c["meas_i"]))


class LogicAnalyzer:
    """DSLogic Plus: sigrok-cli(드라이버 dreamsourcelab-dslogic)로 CSV 캡처.
    capture_async()로 먼저 걸어 두고 전원을 켠 뒤 wait()로 회수한다."""

    def __init__(self, cfg: dict):
        self.exe = cfg.get("exe") or shutil.which("sigrok-cli") or "sigrok-cli"
        self.driver = cfg.get("driver", "dreamsourcelab-dslogic")
        self.samplerate = cfg.get("samplerate", "1m")
        self.time_ms = cfg.get("time_ms", 50)
        self.channels = cfg.get("channels", {"EN": 0, "PG": 1})
        self.proc = None

    def capture_async(self, out_csv: Path):
        chs = ",".join(f"{idx}={name}" for name, idx in self.channels.items())
        cmd = [self.exe, "-d", self.driver, "--config", f"samplerate={self.samplerate}",
               "--channels", chs, "--time", f"{self.time_ms}ms", "-O", "csv:header=true", "-o", str(out_csv)]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.out = out_csv

    def wait(self) -> Path:
        _, err = self.proc.communicate(timeout=30)
        if self.proc.returncode != 0:
            raise RuntimeError(f"sigrok-cli 실패: {err.decode(errors='replace')[-300:]}")
        return self.out


def read_logic_csv(path: Path) -> tuple[float, dict[str, list[int]]]:
    """sigrok CSV(또는 samples/ 형식) → (샘플 주기 s, {채널: [0/1...]}).
    헤더 주석 '; Samplerate: 1 MHz' 를 읽고, 없으면 첫 열 time 차이로 구한다."""
    rate = None
    rows: list[list[str]] = []
    header = None
    with open(path, newline="", encoding="utf-8") as f:
        for line in f:
            if line.startswith(";"):
                low = line.lower()
                if "samplerate" in low:
                    num = float(low.split(":")[1].split()[0])
                    mult = {"khz": 1e3, "mhz": 1e6, "ghz": 1e9}.get(low.split()[-1], 1)
                    rate = num * mult
                continue
            parts = next(csv.reader([line]))
            if header is None:
                header = [p.strip() for p in parts]
                continue
            rows.append(parts)
    if header[0].lower().startswith("time"):
        dt = float(rows[1][0]) - float(rows[0][0])
        names = header[1:]
        data = {n: [int(r[i + 1]) for r in rows] for i, n in enumerate(names)}
    else:
        dt = 1.0 / rate
        data = {n: [int(r[i]) for r in rows] for i, n in enumerate(header)}
    return dt, data
