"""争用失败测（骨签 kiln-bug-01-硬度小数截断）：双写互盖。

两路争窑压同一坑：双写硬度互盖截断结果。本支亦亮红。
修后同一入窑编号只许一路落库，唯一约束兜底，快照拒回刷，
读回口径一致且保全精度。截断补丁救不了互盖，须约束与凭证齐上。
"""
from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服
from app.services import 统计 as 统计服

骨签 = "kiln-bug-01-硬度小数截断"


def _造链(suffix: str, 最低硬度: float = 7.5) -> None:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-DEC-{suffix}", "釉系": "影青", "泥料": "高岭泥", "件数": 5, "备注": 骨签}
    )
    工艺服.新建(
        {
            "编号": f"CRV-DEC-{suffix}",
            "名称": "争用测",
            "峰值温度": 1240,
            "保温分钟": 40,
            "升温斜率": 2.0,
            "最低硬度": 最低硬度,
        }
    )
    入窑服.装载(
        {
            "编号": f"IN-DEC-{suffix}",
            "坯批编号": f"BP-DEC-{suffix}",
            "工艺编号": f"CRV-DEC-{suffix}",
            "窑位": f"窑位-争用{suffix}",
            "实测峰值": 1243,
        }
    )


def test_入窑编号唯一约束挡双写():
    """库层双轨互盖：两连接同坑双写，第二路必须被唯一约束顶回。"""
    _造链("C1")
    c1, c2 = 连接(), 连接()
    try:
        for c in (c1, c2):
            assert not c.execute(
                "SELECT 1 FROM 出窑检 WHERE 入窑编号=?", ("IN-DEC-C1",)
            ).fetchall()
        c1.execute(
            "INSERT INTO 出窑检(编号,入窑编号,硬度,色差,结论,检于,备注) "
            "VALUES (?,?,?,?,?,?,?)",
            ("CK-DEC-C1A", "IN-DEC-C1", 7.6, 1.0, "合格", "2026-11-30T01:00:00", "轨一"),
        )
        c1.commit()
        with pytest.raises(sqlite3.IntegrityError):
            c2.execute(
                "INSERT INTO 出窑检(编号,入窑编号,硬度,色差,结论,检于,备注) "
                "VALUES (?,?,?,?,?,?,?)",
                ("CK-DEC-C1B", "IN-DEC-C1", 7.0, 1.0, "合格", "2026-11-30T01:00:01", "轨二互盖"),
            )
        c2.rollback()
        rows = c1.execute(
            "SELECT * FROM 出窑检 WHERE 入窑编号=?", ("IN-DEC-C1",)
        ).fetchall()
        assert len(rows) == 1, "双写互盖：同一入窑编号落了两条"
        assert abs(float(rows[0]["硬度"]) - 7.6) < 1e-9
    finally:
        c1.close()
        c2.close()


def test_并发贯验只一路落库且保全精度():
    """多线程压同一入窑编号：恰一路胜，库内即胜方全精度小数，快照唯一。"""
    _造链("C2", 最低硬度=7.5)
    硬度谱 = {f"CK-DEC-C2-{i}": round(7.6 + i * 0.1, 1) for i in range(6)}

    def _冲(项):
        编号, 硬度 = 项
        try:
            贯验服.提交({"编号": 编号, "入窑编号": "IN-DEC-C2", "硬度": 硬度, "色差": 1.0})
            return ("胜", 编号)
        except ValueError:
            return ("拒", 编号)

    with ThreadPoolExecutor(max_workers=6) as 池:
        果 = list(池.map(_冲, 硬度谱.items()))
    胜 = [编号 for 态, 编号 in 果 if 态 == "胜"]
    assert len(胜) == 1, f"争用失控：{果}"
    胜者 = 胜[0]
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 出窑检 WHERE 入窑编号=?", ("IN-DEC-C2",)
        ).fetchall()
        assert len(rows) == 1, "双写互盖落了两条以上"
        库值 = float(rows[0]["硬度"])
        assert rows[0]["编号"] == 胜者
        assert abs(库值 - 硬度谱[胜者]) < 1e-9, f"胜方小数被截断/互盖：{库值}"
        snaps = conn.execute(
            "SELECT * FROM 贯验快照 WHERE 入窑编号=?", ("IN-DEC-C2",)
        ).fetchall()
        assert len(snaps) == 1, "快照被回刷或多写"
        assert abs(float(snaps[0]["硬度"]) - 硬度谱[胜者]) < 1e-9
    finally:
        conn.close()


def test_争用后读回口径一致():
    """争用落定后：列表/详情/对拍/快照同口径，截断影不沾胜行。"""
    _造链("C3", 最低硬度=7.5)
    贯验服.提交({"编号": "CK-DEC-C3", "入窑编号": "IN-DEC-C3", "硬度": 7.8, "色差": 1.0})
    with pytest.raises(ValueError):
        贯验服.提交({"编号": "CK-DEC-C3B", "入窑编号": "IN-DEC-C3", "硬度": 7.0, "色差": 1.0})
    详 = 贯验服.详情("CK-DEC-C3")
    assert abs(float(详["硬度"]) - 7.8) < 1e-9
    assert abs(float(详["快照硬度"]) - 7.8) < 1e-9
    行 = [r for r in 贯验服.列表() if r["编号"] == "CK-DEC-C3"]
    assert 行 and abs(float(行[0]["硬度"]) - 7.8) < 1e-9
    拍 = 贯验服.对拍("IN-DEC-C3")
    assert 拍["账实"] == "已出合格"
    assert abs(float(拍["出窑检"]["硬度"]) - 7.8) < 1e-9
    水位 = 统计服.硬度水位()
    assert "CK-DEC-C3" not in [x["编号"] for x in 水位["截断影"]]
