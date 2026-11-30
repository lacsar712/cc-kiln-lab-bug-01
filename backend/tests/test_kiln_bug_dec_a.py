"""窑火失败测甲（骨签 kiln-bug-01-硬度小数截断）：落库截断。

贯验硬度小数入库被静默截成整数：预检按全精度放行，落库却吃掉小数，
门槛比较漂移，库内值与硬度尺预检对不上。本支先亮红，见红后才准动刀。
修口裁定：窑火修口甲（快照锁精度，拒回刷，改读完整小数集合）。
"""
from __future__ import annotations

import sqlite3

import pytest

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 夹具 as 夹具服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服
from app.services import 硬度尺 as 硬度尺服

骨签 = "kiln-bug-01-硬度小数截断"


def _造链(suffix: str, 最低硬度: float = 7.5) -> None:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-DEC-{suffix}", "釉系": "青瓷", "泥料": "高岭泥", "件数": 6, "备注": 骨签}
    )
    工艺服.新建(
        {
            "编号": f"CRV-DEC-{suffix}",
            "名称": "小数测",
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
            "窑位": f"窑位-小数{suffix}",
            "实测峰值": 1242,
        }
    )


def test_小数硬度落库不截断():
    """7.6 过 7.5 门槛：预检放行，落库必须保全小数，不得吃成 7.0。"""
    _造链("A1", 最低硬度=7.5)
    预 = 硬度尺服.预检("CRV-DEC-A1", 7.6, 1.0)
    assert 预["硬度过"] and 预["建议"] == "可贯验"
    检 = 贯验服.提交({"编号": "CK-DEC-A1", "入窑编号": "IN-DEC-A1", "硬度": 7.6, "色差": 1.0})
    assert 检["结论"] == "合格"
    # 库内列与读回同口径：必须是完整小数 7.6
    assert abs(float(检["硬度"]) - 7.6) < 1e-9, f"落库被截断：{检['硬度']}"
    conn = 连接()
    try:
        row = conn.execute("SELECT 硬度 FROM 出窑检 WHERE 编号=?", ("CK-DEC-A1",)).fetchone()
    finally:
        conn.close()
    assert abs(float(row["硬度"]) - 7.6) < 1e-9, f"库内硬度列被截断：{row['硬度']}"
    详 = 贯验服.详情("CK-DEC-A1")
    assert abs(float(详["硬度"]) - 7.6) < 1e-9
    行 = [r for r in 贯验服.列表() if r["编号"] == "CK-DEC-A1"]
    assert 行 and abs(float(行[0]["硬度"]) - 7.6) < 1e-9


def test_快照凭证写入且拒回刷():
    """修口甲：小数精度凭证落窑火快照表，同入窑编号只许写一次，拒回刷。"""
    _造链("A2", 最低硬度=7.0)
    贯验服.提交({"编号": "CK-DEC-A2", "入窑编号": "IN-DEC-A2", "硬度": 7.3, "色差": 0.9})
    conn = 连接()
    try:
        snap = conn.execute(
            "SELECT * FROM 贯验快照 WHERE 编号=?", ("CK-DEC-A2",)
        ).fetchone()
        assert snap, "窑火快照表缺小数精度凭证"
        assert abs(float(snap["硬度"]) - 7.3) < 1e-9
        assert snap["精度签"] == 骨签
        # 拒回刷：同编号/同入窑编号再写必须被拒
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO 贯验快照(编号,入窑编号,硬度,色差,硬度门槛,精度签,检于) "
                "VALUES (?,?,?,?,?,?,?)",
                ("CK-DEC-A2", "IN-DEC-A2", 7.0, 0.9, 7.0, 骨签, "2099-01-01T00:00:00"),
            )
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO 贯验快照(编号,入窑编号,硬度,色差,硬度门槛,精度签,检于) "
                "VALUES (?,?,?,?,?,?,?)",
                ("CK-DEC-A2B", "IN-DEC-A2", 7.0, 0.9, 7.0, 骨签, "2099-01-01T00:00:00"),
            )
        conn.rollback()
    finally:
        conn.close()
    # 改读完整小数集合：详情联查快照凭证
    详 = 贯验服.详情("CK-DEC-A2")
    assert abs(float(详["快照硬度"]) - 7.3) < 1e-9


def test_夹具键小数硬度贯验():
    """窑火夹具键带小数硬度贯验：夹具值 7.6 必须原样落库读回。"""
    确保种子()
    out = 夹具服.造小数硬度贯验()
    检 = out["贯验"]
    assert abs(float(检["硬度"]) - 7.6) < 1e-9, f"夹具小数硬度被截断：{检['硬度']}"
    详 = 贯验服.详情(检["编号"])
    assert abs(float(详["硬度"]) - 7.6) < 1e-9
    assert abs(float(详["快照硬度"]) - 7.6) < 1e-9
