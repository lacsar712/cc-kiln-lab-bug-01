"""贯验硬度小数截断审计汇总。"""
from __future__ import annotations

from app.services import dectrunc as core
from app.services import dectrunc_cutover as cut
from app.services import dectrunc_dualwrite as dual


def audit_summary():
    return {
        "core": core.dashboard(),
        "cutover": cut.board(),
        "dual": dual.dual_board(),
        "half": core.half_fix_display(),
    }
