"""ngspice 배치 실행: 넷리스트 템플릿 → 조건별 넷리스트 생성 → 실행 → 수렴한 결과만 추출.

백엔드 우선순위 (auto):
  1) ngspice 공유 라이브러리 (KiCad 동봉 ngspice.dll 또는 NGSPICE_DLL 환경변수)
  2) ngspice CLI (PATH의 ngspice / ngspice_con)
  3) analytic: benchlab.dut의 같은 식을 파이썬으로 풀이 (ngspice 없는 PC에서 바로 시험용)
"""
from __future__ import annotations

import ctypes as c
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .dut import LdoParams, solve


def render(template: str, values: dict) -> str:
    # 첫 줄(SPICE 제목)만 남기고 * 주석 줄은 버린다 — 주석 속 {예시}가 치환 검사에 걸리지 않게
    lines = template.splitlines()
    out = "\n".join(lines[:1] + [l for l in lines[1:] if not l.lstrip().startswith("*")])
    for k, v in values.items():
        out = out.replace("{" + k + "}", f"{v:.9g}" if isinstance(v, float) else str(v))
    left = re.findall(r"\{([a-z_0-9]+)\}", out)
    if left:
        raise KeyError(f"치환 안 된 자리: {left}")
    return out


def netlist_for(template: str, p: LdoParams, vin: float, iload: float) -> str:
    vals = p.as_dict()
    vals.update(vin=vin, iload=iload, rsrc_eff=max(p.rsrc, 1e-6))
    return render(template, vals)


# ---------------------------------------------------------------- backend 1: shared lib
class _SharedNgspice:
    def __init__(self, dll: Path):
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(dll.parent))
        self.ng = c.CDLL(str(dll))
        self.msgs: list[str] = []
        SEND = c.CFUNCTYPE(c.c_int, c.c_char_p, c.c_int, c.c_void_p)
        EXIT = c.CFUNCTYPE(c.c_int, c.c_int, c.c_bool, c.c_bool, c.c_int, c.c_void_p)
        self._send = SEND(lambda m, i, u: (self.msgs.append(m.decode(errors="replace")), 0)[1])
        self._exit = EXIT(lambda *a: 0)
        self.ng.ngSpice_Init.argtypes = [c.c_void_p] * 7
        if self.ng.ngSpice_Init(self._send, None, self._exit, None, None, None, None) != 0:
            raise RuntimeError("ngSpice_Init 실패")
        self.ng.ngSpice_Command.argtypes = [c.c_char_p]
        self.ng.ngSpice_Circ.argtypes = [c.POINTER(c.c_char_p)]

        class Cplx(c.Structure):
            _fields_ = [("real", c.c_double), ("imag", c.c_double)]

        class Vec(c.Structure):
            _fields_ = [("name", c.c_char_p), ("type", c.c_int), ("flags", c.c_short),
                        ("rd", c.POINTER(c.c_double)), ("cd", c.POINTER(Cplx)), ("length", c.c_int)]

        self.ng.ngGet_Vec_Info.argtypes = [c.c_char_p]
        self.ng.ngGet_Vec_Info.restype = c.POINTER(Vec)

    def op(self, net: str) -> dict | None:
        self.ng.ngSpice_Command(b"destroy all")
        self.msgs.clear()
        lines = [x for x in net.strip().splitlines()]
        arr = (c.c_char_p * (len(lines) + 1))(*[x.encode() for x in lines], None)
        if self.ng.ngSpice_Circ(arr) != 0:
            return None
        if self.ng.ngSpice_Command(b"op") != 0 or any("no convergence" in m.lower() for m in self.msgs):
            return None
        out = {}
        for name, key in (("v(vout)", "vout"), ("v(vin_dut)", "vin_dut"), ("i(v1)", "i_v1")):
            q = self.ng.ngGet_Vec_Info(name.encode())
            if not q:
                return None
            out[key] = q.contents.rd[0]
        return out


# ---------------------------------------------------------------- backend 2: CLI
def _cli_op(exe: str, net: str) -> dict | None:
    body = net.replace(".end", ".control\nop\nprint v(vout) v(vin_dut) i(v1)\n.endc\n.end")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "run.cir"
        f.write_text(body, encoding="ascii", errors="replace")
        r = subprocess.run([exe, "-b", str(f)], capture_output=True, text=True, timeout=60)
    txt = r.stdout + r.stderr
    vals = {}
    for key, pat in (("vout", r"v\(vout\)\s*=\s*([-\d.eE+]+)"),
                     ("vin_dut", r"v\(vin_dut\)\s*=\s*([-\d.eE+]+)"),
                     ("i_v1", r"i\(v1\)\s*=\s*([-\d.eE+]+)")):
        m = re.search(pat, txt, re.I)
        if not m:
            return None
        vals[key] = float(m.group(1))
    return vals


def find_backend(pref: str = "auto"):
    if pref in ("auto", "dll"):
        cands = [os.environ.get("NGSPICE_DLL", "")]
        local = os.environ.get("LOCALAPPDATA", "")
        for ver in ("10.0", "9.0", "8.0"):
            cands.append(str(Path(local) / f"Programs/KiCad/{ver}/bin/ngspice.dll"))
            cands.append(f"C:/Program Files/KiCad/{ver}/bin/ngspice.dll")
        cands += ["/usr/lib/x86_64-linux-gnu/libngspice.so.0", "/usr/lib/libngspice.so", "/opt/homebrew/lib/libngspice.dylib"]
        for cnd in cands:
            if cnd and Path(cnd).exists():
                try:
                    return "ngspice-dll", _SharedNgspice(Path(cnd))
                except OSError:
                    pass
    if pref in ("auto", "cli"):
        for exe in ("ngspice_con", "ngspice"):
            path = shutil.which(exe)
            if path:
                return "ngspice-cli", path
    if pref in ("auto", "analytic"):
        return "analytic", None
    raise RuntimeError(f"백엔드 {pref} 를 찾지 못함")


def run_point(backend, template: str, p: LdoParams, vin: float, iload: float) -> dict:
    kind, h = backend
    if kind == "analytic":
        op = solve(p, vin, iload)
        return {**op, "vdo": p.vdo0 + p.rdo * iload, "converged": True, "backend": kind}
    net = netlist_for(template, p, vin, iload)
    raw = h.op(net) if kind == "ngspice-dll" else _cli_op(h, net)
    if raw is None:
        return {"vin": vin, "iload": iload, "converged": False, "backend": kind}
    iin = -raw["i_v1"]  # 전원 전류는 SPICE 부호상 음수
    vout = raw["vout"]
    ref = solve(p, vin, iload)  # 드롭아웃·열 판정 플래그는 같은 식으로
    pd = (raw["vin_dut"] - vout) * iload + raw["vin_dut"] * p.iq
    return {
        "vin": vin, "iload": iload, "vin_dut": raw["vin_dut"], "vout": vout, "iin": iin,
        "pd": pd, "eff": vout * iload / (vin * iin) if vin * iin > 0 else 0.0,
        "dropout": ref["dropout"], "thermal_risk": pd > p.pd_max, "vdo": p.vdo0 + p.rdo * iload,
        "converged": True, "backend": kind,
    }
