# SmartBasket AI

סימולטור רווחיות לסל קנייה אחד (עסקה אחת) במכולת שכונתית. ממשק בעברית, Python + Streamlit.
התוצאה היא **רווח תרומתי משוער** ולא רווח נקי. כל המחירים ללא מע"מ.

## התקנה (פעם אחת)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## הרצה
האפליקציה מורכבת משני חלקים שרצים במקביל, בשני חלונות טרמינל, מתוך תיקיית הפרויקט.

חלון 1, ה-Backend (חישובים ו-AI):
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```
חלון 2, ה-Frontend (המסכים):
```powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```
הדפדפן ייפתח בכתובת http://localhost:8501 (אם לא, פתחו אותה ידנית).

## בדיקות
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## הגדרת מפתח API להסבר ה-AI (בטוח)
1. העתיקו את `.streamlit/secrets.toml.example` לקובץ חדש בשם `.streamlit/secrets.toml`.
2. הדביקו בו את המפתח שלכן. הקובץ הזה כבר מוחרג ב-`.gitignore`, ולכן לא יעלה ל-GitHub.
3. לעולם אל תכתבו מפתח בקוד, בצ'אט או בהודעת commit.
בלי מפתח האפליקציה עובדת, וההסבר יוצג כהסבר מבוסס כללים שמסומן "לא AI".

## ספקים ותכנון מס
- ציון הספק מראה התאמה ולא מחיר. חיסכון מחושב רק מהנחה שהוזנה מהצעת מחיר אמיתית.
- תכנון המס הוא מידע כללי לשנת 2026 ולא ייעוץ מס.
- המשקלים והברקודים של מוצרי ההדגמה מדומים.

## מבנה
`core/` חישובים ובדיקות קלט · `backend/` שרת FastAPI ורכיב ההסבר (`backend/ai/`) · `frontend/` מסכי Streamlit (`frontend/ui/`) · `data/` קטלוג הדגמה · `tests/` בדיקות

ה-Frontend לא מחשב בעצמו: הוא שולח את הסל ל-Backend (`BACKEND_URL`, ברירת מחדל `http://127.0.0.1:8000`).
