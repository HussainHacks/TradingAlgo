from pathlib import Path
import secrets

Path(".local").mkdir(exist_ok=True)
with open(".env", "x", encoding="ascii") as f:
    for name in (
        "DB_PASSWORD",
        "APP_PASSWORD",
        "APEX_ADMIN",
        "APEX_VIEW",
        "GRAFANA_PASSWORD",
    ):
        print(name + "=" + secrets.token_hex(32), file=f)
