"""SCPI 전송 계층: 시리얼(OWON 계열 USB-CDC) / VISA(USBTMC·LAN) / 가상(mock)."""
from __future__ import annotations

import time


class SerialSCPI:
    """OWON SPE·XDM·OEL은 USB 연결 시 가상 COM 포트로 잡히고 줄바꿈 종료 SCPI를 받는다."""

    def __init__(self, port: str, baud: int = 115200, timeout: float = 2.0, eol: str = "\n"):
        import serial  # pyserial

        self.ser = serial.Serial(port, baud, timeout=timeout)
        self.eol = eol
        time.sleep(0.2)
        self.ser.reset_input_buffer()

    def write(self, cmd: str) -> None:
        self.ser.write((cmd + self.eol).encode("ascii"))
        time.sleep(0.03)

    def query(self, cmd: str) -> str:
        self.ser.reset_input_buffer()
        self.write(cmd)
        line = self.ser.readline().decode("ascii", errors="replace").strip()
        if not line:
            raise TimeoutError(f"응답 없음: {cmd}")
        return line

    def close(self) -> None:
        self.ser.close()


class VisaSCPI:
    def __init__(self, resource: str, timeout_ms: int = 3000):
        import pyvisa

        try:
            rm = pyvisa.ResourceManager()
        except OSError:
            rm = pyvisa.ResourceManager("@py")
        self.inst = rm.open_resource(resource)
        self.inst.timeout = timeout_ms

    def write(self, cmd: str) -> None:
        self.inst.write(cmd)

    def query(self, cmd: str) -> str:
        return self.inst.query(cmd).strip()

    def close(self) -> None:
        self.inst.close()


def open_transport(spec: dict):
    """spec 예: {type: serial, port: COM5, baud: 115200} / {type: visa, resource: USB0::...}"""
    kind = spec.get("type", "serial")
    if kind == "serial":
        return SerialSCPI(spec["port"], spec.get("baud", 115200), spec.get("timeout", 2.0))
    if kind == "visa":
        return VisaSCPI(spec["resource"], spec.get("timeout_ms", 3000))
    raise ValueError(f"알 수 없는 전송 방식: {kind}")
