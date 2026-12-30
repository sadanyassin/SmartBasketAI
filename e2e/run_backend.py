"""מפעיל את ה-Backend לבדיקות E2E בלי secrets.toml, כדי שלא ייגעו במסד או במפתח AI אמיתיים.

הרצה (מתוך e2e_smoke.py בלבד):  python -m e2e.run_backend <port>
"""
import sys
from pathlib import Path

import uvicorn

from backend import main

main.SECRETS_PATH = Path("no-secrets-in-e2e")
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]))
