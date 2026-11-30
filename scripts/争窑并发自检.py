"""两路争窑并发自检（骨签 kiln-bug-01-硬度小数截断 · 窑火修口甲）。

两路争窑压同一坑：
  1) 两路并发装载同一窑位 —— 同窑位禁复装，恰一路落位；
  2) 两路并发贯验同一入窑编号、各带不同小数硬度 —— 唯一约束兜底，
     恰一路落库，库内即胜方全精度小数，快照凭证唯一且拒回刷；
  3) 匣册对账：对拍四面联查，正式簿（出窑检）与快照凭证同口径，
     截断影单列清零，勿冒充正式。

用法：backend/.venv/bin/python scripts/争窑并发自检.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

_tmp = tempfile.mkdtemp(prefix="窑火争窑_")
os.environ["数据目录"] = str(Path(_tmp) / "data")
os.environ["夹具目录"] = str(ROOT / "fixtures")

from app.seed import 确保种子  # noqa: E402
from app.services import 入窑 as 入窑服  # noqa: E402
from app.services import 坯批 as 坯批服  # noqa: E402
from app.services import 工艺 as 工艺服  # noqa: E402
from app.services import 贯验 as 贯验服  # noqa: E402
from app.services import 统计 as 统计服  # noqa: E402

骨签 = "kiln-bug-01-硬度小数截断"
断言数 = 0


def 断言(条件: bool, 文案: str) -> None:
    global 断言数
    断言数 += 1
    if not 条件:
        print(f"FAIL · {文案}")
        sys.exit(1)
    print(f"PASS · {文案}")


def 造料(后缀: str) -> None:
    坯批服.新建({"编号": f"BP-RACE-{后缀}", "釉系": "青瓷", "泥料": "高岭泥", "件数": 6, "备注": 骨签})
    工艺服.新建(
        {
            "编号": f"CRV-RACE-{后缀}",
            "名称": "争窑测",
            "峰值温度": 1240,
            "保温分钟": 40,
            "升温斜率": 2.0,
            "最低硬度": 7.5,
        }
    )


def 主() -> None:
    确保种子()

    # ── 第一坑：两路争同一窑位 ─────────────────────────
    造料("P1A")
    造料("P1B")

    def 装(后缀: str):
        try:
            入窑服.装载(
                {
                    "编号": f"IN-RACE-{后缀}",
                    "坯批编号": f"BP-RACE-{后缀}",
                    "工艺编号": f"CRV-RACE-{后缀}",
                    "窑位": "窑位-争一",
                    "实测峰值": 1242,
                }
            )
            return ("胜", 后缀)
        except ValueError:
            return ("拒", 后缀)

    with ThreadPoolExecutor(max_workers=2) as 池:
        果 = list(池.map(装, ["P1A", "P1B"]))
    胜 = [s for 态, s in 果 if 态 == "胜"]
    断言(len(胜) == 1, f"两路争窑压同一坑：恰一路落位（{果}）")

    # ── 第二坑：两路争同一入窑编号的贯验双写 ─────────────
    造料("P2")
    入窑服.装载(
        {
            "编号": "IN-RACE-P2",
            "坯批编号": "BP-RACE-P2",
            "工艺编号": "CRV-RACE-P2",
            "窑位": "窑位-争二",
            "实测峰值": 1243,
        }
    )
    硬度谱 = {f"CK-RACE-{i}": round(7.6 + i * 0.1, 1) for i in range(8)}

    def 贯(项):
        编号, 硬度 = 项
        try:
            贯验服.提交({"编号": 编号, "入窑编号": "IN-RACE-P2", "硬度": 硬度, "色差": 1.0})
            return ("胜", 编号)
        except ValueError:
            return ("拒", 编号)

    with ThreadPoolExecutor(max_workers=8) as 池:
        果 = list(池.map(贯, 硬度谱.items()))
    胜 = [n for 态, n in 果 if 态 == "胜"]
    断言(len(胜) == 1, f"双写争用：恰一路贯验落库（{len(胜)} 胜）")
    胜者 = 胜[0]

    详 = 贯验服.详情(胜者)
    断言(abs(float(详["硬度"]) - 硬度谱[胜者]) < 1e-9, f"胜方小数未被互盖截断：{详['硬度']}")
    断言(abs(float(详["快照硬度"]) - 硬度谱[胜者]) < 1e-9, "快照凭证与库内同口径")

    # ── 匣册对账：正式簿 vs 快照凭证 vs 旁路匣 ───────────
    拍 = 贯验服.对拍("IN-RACE-P2")
    断言(拍["账实"] == "已出合格", "对拍账实：已出合格")
    断言(拍["旁路匣"] is None, "旁路匣未误收合格批")
    断言(
        abs(float(拍["出窑检"]["硬度"]) - float(拍["贯验快照"]["硬度"])) < 1e-9,
        "正式簿（出窑检）与快照凭证同小数口径",
    )
    行 = [r for r in 贯验服.列表() if r["入窑编号"] == "IN-RACE-P2"]
    断言(len(行) == 1, "贯验列表同坑只一行，无双写互盖影")

    水位 = 统计服.硬度水位()
    断言(水位["截断影数"] == 0, "截断影单列清零")
    断言(水位["齐套灯"] == "绿", "无影才准齐套灯绿")
    总 = 统计服.水位()
    断言(总["硬度灯"] == "绿" and 总["硬度截断影"] == 0, "总览硬度芯片与截断影数一致")

    print(f"耗时自检：通过 · 断言 {断言数} 条 · 骨签 {骨签}")


if __name__ == "__main__":
    主()
