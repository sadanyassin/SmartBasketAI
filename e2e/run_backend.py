"""מפעיל את ה-Backend לבדיקות E2E בלי secrets.toml, כדי שלא ייגעו במסד או במפתח AI אמיתיים.

עם --fake-accounts: התחברות, שמירה ו-AI פועלים מול תחליפים (tests/fakes.py), בלי רשת.

הרצה (מתוך e2e_smoke.py בלבד):  python -m e2e.run_backend <port> [--fake-accounts]
"""
import os
import sys
from pathlib import Path

import uvicorn

from backend import main

main.SECRETS_PATH = Path("no-secrets-in-e2e")
if "--fake-accounts" in sys.argv:
    from tests import fakes

    fakes.install(setattr)
    fakes.install_ai(setattr)  # גם שירות ה-AI מדומה, עם מפתח מזויף
    os.environ["GEMINI_API_KEY"] = "fake-key-for-e2e"
    os.environ["SMARTBASKET_AI_PER_MINUTE"] = "5"  # כמה בדיקות חולקות שרת אחד
    os.environ["SMARTBASKET_AI_PER_DAY"] = "20"
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]))
