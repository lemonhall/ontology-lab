from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]          # apps/erp
DATA_DIR = Path(os.environ.get("ERP_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("ERP_DB", DATA_DIR / "erp.db"))

APP_NAME = "雁塔精密机械"
APP_SUBTITLE = "实验性 ERP · 本体论实验底座"
COMPANY_LEGAL_NAME = "西安雁塔精密机械有限公司"
