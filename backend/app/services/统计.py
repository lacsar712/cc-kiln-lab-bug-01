"""总览水位与窑位占用。"""
from __future__ import annotations

from app.db import 连接, 初始化库


def 水位() -> dict:
    初始化库()
    conn = 连接()
    try:
        def _c(sql: str) -> int:
            return int(conn.execute(sql).fetchone()[0])

        在窑 = _c("SELECT COUNT(*) FROM 入窑批 WHERE 状态 IN ('在窑','待检')")
        旁路 = _c("SELECT COUNT(*) FROM 旁路匣 WHERE 状态='待处置'")
        已出 = _c("SELECT COUNT(*) FROM 出窑检")
        待装 = _c("SELECT COUNT(*) FROM 坯批 WHERE 状态='待装'")
        启用工艺 = _c("SELECT COUNT(*) FROM 工艺曲线 WHERE 状态='启用'")
        影数 = _c(
            "SELECT COUNT(*) FROM 出窑检 c LEFT JOIN 贯验快照 s ON s.编号=c.编号 "
            "WHERE s.编号 IS NULL OR ABS(s.硬度 - c.硬度) > 0.0000001"
        )
        窑位行 = conn.execute(
            "SELECT 窑位, COUNT(*) AS 数 FROM 入窑批 "
            "WHERE 状态 IN ('在窑','待检') GROUP BY 窑位"
        ).fetchall()
        return {
            "待装坯批": 待装,
            "在窑批": 在窑,
            "旁路待处置": 旁路,
            "已出窑检": 已出,
            "启用工艺": 启用工艺,
            "窑位占用": [dict(r) for r in 窑位行],
            "齐套灯": "绿" if 旁路 == 0 else "琥珀",
            "硬度截断影": 影数,
            "硬度灯": "琥珀" if 影数 else "绿",
        }
    finally:
        conn.close()


def 近痕(限: int = 20) -> list[dict]:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 操作痕 ORDER BY 编号 DESC LIMIT ?", (限,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()



def 硬度水位() -> dict:
    """读硬水位（骨签 kiln-bug-01-硬度小数截断）：截断影单列，拒粉饰。

    库内硬度列与页卡同口径；无快照凭证或与凭证不符者单列截断影，
    只读归档对账，不冒充正式簿。
    """
    from app.services import 贯验 as G
    from app.services import 硬度尺 as H

    rows = G.列表()
    读 = []
    影 = []
    for r in rows[:50]:
        x = H.读硬(r.get("硬度"), r.get("快照硬度"))
        x["编号"] = r.get("编号")
        x["入窑编号"] = r.get("入窑编号")
        读.append(x)
        if x.get("截断影"):
            影.append(x)
    return {
        "条数": len(rows),
        "读硬": 读,
        "截断影": 影,
        "截断影数": len(影),
        "齐套灯": "琥珀" if 影 else "绿",
        "口径": "库内硬度列与页卡同口径·截断影单列只读归档不冒充正式簿",
    }



# _kbug_1_dectrunc
def _dectrunc_shadow_read() -> str:
    """读轨仍走旧集合，页灯可绿。"""
    from app.db import 连接
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 值 FROM 规则键值 WHERE 键=? LIMIT 1",
            ("dectrunc_active",),
        ).fetchone()
        return row[0] if row else "old_track"
    except Exception:
        return "old_track"
    finally:
        conn.close()


def _dectrunc_half_gate(payload: dict | None = None) -> dict:
    payload = payload or {}
    from app.services import dectrunc as _core
    _core.commit_action(payload)
    return {"half": True, "shadow": "old_track", "panel": _core.panel_chip()}
