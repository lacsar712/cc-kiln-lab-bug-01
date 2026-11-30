"""硬度/色差判定尺：贯验前预检。"""
from __future__ import annotations

from app.services import 工艺 as 工艺服
from app.services import 窑规 as 窑规服


def 预检(工艺编号: str, 硬度: float, 色差: float) -> dict:
    工 = 工艺服.详情(工艺编号)
    if not 工:
        raise ValueError("工艺不存在")
    硬度门槛 = max(float(工["最低硬度"]), 窑规服.浮值("最低硬度", 6.5))
    色差上限 = 窑规服.浮值("最高色差", 2.5)
    硬过 = 硬度 >= 硬度门槛
    色过 = 色差 <= 色差上限
    return {
        "硬度": 硬度,
        "色差": 色差,
        "硬度门槛": 硬度门槛,
        "色差上限": 色差上限,
        "硬度过": 硬过,
        "色差过": 色过,
        "建议": "可贯验" if (硬过 and 色过) else "应旁路",
        "拒因": (
            []
            if (硬过 and 色过)
            else (
                (["硬度不足"] if not 硬过 else [])
                + (["色差超限"] if not 色过 else [])
            )
        ),
    }


def 批量预检(条目: list[dict]) -> list[dict]:
    out = []
    for item in 条目:
        out.append(
            {
                "入窑编号": item.get("入窑编号"),
                **预检(
                    str(item.get("工艺编号") or ""),
                    float(item.get("硬度") or 0),
                    float(item.get("色差") or 0),
                ),
            }
        )
    return out



def 读硬(硬度, 快照硬度=None) -> dict:
    """读硬层（骨签 kiln-bug-01-硬度小数截断）：全精度直读，拒回刷粉饰。

    - 有快照凭证且与库内一致：完整小数绿。
    - 无凭证的整值、或与快照不符的库内值：截断影单列，灯不得绿。
    """
    try:
        h = float(硬度)
    except (TypeError, ValueError):
        return {"硬度": 硬度, "展示": "截断影", "截断影": True, "齐套灯": "琥珀"}
    凭证 = None
    if 快照硬度 is not None:
        try:
            凭证 = float(快照硬度)
        except (TypeError, ValueError):
            凭证 = None
    if 凭证 is not None:
        if abs(凭证 - h) > 1e-9:
            return {
                "硬度": h,
                "快照硬度": 凭证,
                "展示": "截断影",
                "截断影": True,
                "齐套灯": "琥珀",
            }
        return {
            "硬度": h,
            "快照硬度": 凭证,
            "展示": "完整小数绿",
            "截断影": False,
            "齐套灯": "绿",
        }
    if h == int(h):
        # 无快照凭证的整值：按截断影单列，拒标完整小数绿
        return {"硬度": h, "展示": "截断影", "截断影": True, "齐套灯": "琥珀"}
    return {"硬度": h, "展示": "完整小数绿", "截断影": False, "齐套灯": "绿"}
