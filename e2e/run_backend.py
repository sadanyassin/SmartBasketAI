"""מפעיל את ה-Backend לבדיקות E2E בלי secrets.toml, כדי שלא ייגעו במסד או במפתח AI אמיתיים.

עם --fake-accounts: התחברות ושמירה פועלות מול תחליפים בזיכרון (tests/fakes.py), בלי רשת.

הרצה (מתוך e2e_smoke.py בלבד):  python -m e2e.run_backend <port> [--fake-accounts]
"""
import sys
from pathlib import Path

import uvicorn

from backend import main

main.SECRETS_PATH = Path("no-secrets-in-e2e")
if "--fake-accounts" in sys.argv:
    from tests import fakes

    fakes.install(setattr)
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]))
