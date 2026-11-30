"""窑火失败测乙（骨签 kiln-bug-01-硬度小数截断）：读硬粉饰。

硬度尺把截断影误标「完整小数绿」：库内整值无凭证也亮绿，齐套灯常绿。
本支再亮红。修后读硬层必须全精度直读，截断影单列，拒回刷粉饰。
"""
from __future__ import annotations

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服
from app.services import 统计 as 统计服
from app.services import 硬度尺 as 硬度尺服

骨签 = "kiln-bug-01-硬度小数截断"


def _造链(suffix: str, 最低硬度: float = 7.0) -> None:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-DEC-{suffix}", "釉系": "钧红", "泥料": "紫金土", "件数": 4, "备注": 骨签}
    )
    工艺服.新建(
        {
            "编号": f"CRV-DEC-{suffix}",
            "名称": "读硬测",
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
            "窑位": f"窑位-读硬{suffix}",
            "实测峰值": 1241,
        }
    )


def test_截断影不得误标完整小数绿():
    """无快照凭证的整值硬度是截断影，不得标完整小数绿，灯不得绿。"""
    r = 硬度尺服.读硬(7.0)
    assert r["截断影"] is True
    assert r["展示"] != "完整小数绿"
    assert r["齐套灯"] != "绿"


def test_全精度小数读硬亮绿():
    """有快照凭证且与库内一致的小数硬度才配完整小数绿。"""
    r = 硬度尺服.读硬(7.6, 快照硬度=7.6)
    assert r["截断影"] is False
    assert r["展示"] == "完整小数绿"
    assert r["齐套灯"] == "绿"
    整值有凭证 = 硬度尺服.读硬(7.0, 快照硬度=7.0)
    assert 整值有凭证["截断影"] is False
    assert 整值有凭证["齐套灯"] == "绿"


def test_库内整值对快照现形():
    """库内 7.0 对快照 7.6：截断影必须现形，不得粉饰。"""
    r = 硬度尺服.读硬(7.0, 快照硬度=7.6)
    assert r["截断影"] is True
    assert r["齐套灯"] != "绿"
    assert abs(float(r["快照硬度"]) - 7.6) < 1e-9


def test_水位截断影单列不粉饰():
    """水位统计：截断影单列成册，齐套灯不得常绿粉饰。"""
    _造链("B4", 最低硬度=7.0)
    贯验服.提交({"编号": "CK-DEC-B4", "入窑编号": "IN-DEC-B4", "硬度": 7.4, "色差": 1.0})
    # 手工埋一条历史截断影：整数硬度、无快照凭证
    _造链("B5", 最低硬度=7.0)
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 出窑检(编号,入窑编号,硬度,色差,结论,检于,备注) "
            "VALUES (?,?,?,?,?,?,?)",
            ("CK-DEC-B5", "IN-DEC-B5", 7.0, 1.0, "合格", "2026-11-30T00:00:00", "历史截断影"),
        )
        conn.commit()
    finally:
        conn.close()
    水位 = 统计服.硬度水位()
    assert 水位["条数"] >= 2
    影编号 = [x["编号"] for x in 水位["截断影"]]
    assert "CK-DEC-B5" in 影编号, "截断影未单列"
    assert "CK-DEC-B4" not in 影编号, "全精度小数被误列截断影"
    assert 水位["齐套灯"] != "绿", "有截断影仍亮绿，属粉饰"
