# SmartBasket AI

סימולטור רווחיות לסל קנייה אחד (עסקה אחת) במכולת שכונתית. ממשק בעברית, Python + Streamlit.
התוצאה היא **רווח תרומתי משוער** ולא רווח נקי. כל המחירים ללא מע"מ.

## פתיחת האפליקציה
**[לפתיחת האפליקציה באתר](https://smartbasket-production-c4ea685c.up.railway.app)** - בלי להתקין כלום. נתוני המוצרים והמחירים הם להדגמה בלבד.

כדי להריץ במחשב שלכם, המשיכו להוראות ההתקנה.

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
הדפדפן ייפתח בכתובת http://localhost:8501 (אם לא, פתחו אותה ידנית). הכתובת הזו עובדת רק במחשב שלכם, וכל עוד האפליקציה רצה.

## בדיקות
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

בדיקות End-to-End מריצות את שני השרתים ובודקות את האפליקציה ב-Microsoft Edge, ברקע. הן לא משתמשות ב-`secrets.toml`, ולכן לא נוגעות במסד הנתונים או בשירות AI.
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```
```powershell
.\.venv\Scripts\python.exe -m pytest e2e/e2e_smoke.py
```

## הגדרת מפתח API להסבר ה-AI (בטוח)
1. העתיקו את `.streamlit/secrets.toml.example` לקובץ חדש בשם `.streamlit/secrets.toml`.
2. הדביקו בו את המפתח שלכן. הקובץ הזה כבר מוחרג ב-`.gitignore`, ולכן לא יעלה ל-GitHub.
3. לעולם אל תכתבו מפתח בקוד, בצ'אט או בהודעת commit.
בלי מפתח האפליקציה עובדת, וההסבר יוצג כהסבר מבוסס כללים שמסומן "לא AI".

## שמירת סלים (לא חובה)
אפשר לשמור סל ולטעון אותו שוב, בלשונית "בניית סל". השמירה באתר היא במסד נתונים בשם Neon, ובסביבת הפיתוח ב-Railway היא ב-Postgres של Railway.
- כדי להפעיל, מוסיפים `DATABASE_URL` לקובץ `.streamlit/secrets.toml`. בלי זה האפליקציה עובדת כרגיל, רק בלי שמירה.
- בכתובת יש סיסמה. לא שמים אותה בקוד, בצ'אט או בצילום מסך.
- אין חשבונות משתמש: כל מי שפותח את האפליקציה רואה את כל הסלים השמורים. לא שומרים פרטים אישיים.

## נתוני הבסיס ב-Neon
האפליקציה קוראת את המוצרים, הספקים ורעיונות המס מהקבצים בתיקייה `data`. ב-Neon יש העתק שלהם בארבע טבלאות.
אחרי שינוי בקובץ מריצים שוב, כש-`DATABASE_URL` מוגדר כמשתנה סביבה:
```powershell
.\.venv\Scripts\python.exe -m scripts.load_data_to_neon
```

## האתר
גרסת הדגמה רצה ב-Railway. היא לא מתעדכנת לבד מ-GitHub, וצריך להעלות אותה אחרי מיזוג.
מאז הפיצול צריך שם שני services (‏frontend ו-backend). לפני העלאה של הגרסה הזו מעדכנים את ההגדרות, אחרת האתר לא יעלה.

## ספקים ותכנון מס
- ציון הספק מראה התאמה ולא מחיר. חיסכון מחושב רק מהנחה שהוזנה מהצעת מחיר אמיתית.
- תכנון המס הוא מידע כללי לשנת 2026 ולא ייעוץ מס.
- המשקלים והברקודים של מוצרי ההדגמה מדומים.

## מבנה
`core/` חישובים, בדיקות קלט ושמירה · `backend/` שרת FastAPI ורכיב ההסבר (`backend/ai/`) · `frontend/` מסכי Streamlit (`frontend/ui/`) · `data/` מוצרי הדגמה, ספקים ומס · `scripts/` העתקת הנתונים ל-Neon · `tests/` בדיקות

ה-Frontend לא מחשב ולא ניגש למסד הנתונים בעצמו: הוא פונה ל-Backend (`BACKEND_URL`, ברירת מחדל `http://127.0.0.1:8000`).
