# צ'אט AI דרך Kaggle Model Proxy + GitHub Actions + GitHub Issues

ממשק צ'אט בעברית. השיחות נשמרות ב-GitHub Issues. **כל בקשת מודל וכל חיפוש אינטרנט מתבצעים מתוך GitHub Actions**. המודל עצמו נצרך דרך **Kaggle Model Proxy** — אין שימוש במחברת Kaggle ואין צורך להשאיר notebook פועל.

## ארכיטקטורה

1. אתר GitHub Pages מציג את ממשק הצ'אט ושומר הודעות ב-GitHub Issues.
2. פתיחת Issue או הוספת תגובה מפעילה את `.github/workflows/ai-reply.yml`.
3. GitHub Actions מרענן את פרטי הגישה ל-Kaggle Model Proxy באמצעות `kaggle benchmarks init` ו-`scripts/refresh_creds.sh`.
4. `scripts/reply.py` בונה את היסטוריית השיחה, מבצע חיפוש אינטרנט אם המשתמש ביקש, וקורא ל-`scripts/model.py`.
5. `scripts/model.py` שולח בקשת OpenAI-compatible לכתובת `/openapi/v1/chat/completions` של Kaggle Model Proxy.
6. תשובת המודל מתפרסמת כתגובה ל-Issue, יחד עם שם המודל ורשימת המודלים הזמינים באותה הרצה.

## הגדרה ראשונית

### 1. GitHub Pages

במאגר GitHub פתח Settings → Pages ובחר:
Build and deployment → Source → GitHub Actions.

### 2. Secrets ל-GitHub Actions

פתח Settings → Secrets and variables → Actions והוסף:

- `KAGGLE_API_TOKEN` — מומלץ, לפי מסך API של Kaggle. לחלופין, אפשר להגדיר `KAGGLE_USERNAME` וגם `KAGGLE_KEY`.
- אין צורך לשמור `MODEL_PROXY_URL` או `MODEL_PROXY_API_KEY` כ-Secrets קבועים: הם נוצרים/מתרעננים על ידי `kaggle benchmarks init` בכל הרצת Action ונשמרים רק בקובץ זמני `.env.proxy` בתוך סביבת הריצה.

### 3. יצירת תווית לשיחות

פתח Actions → **Initial setup for Kaggle Model Proxy Chat** → Run workflow. הפעולה יוצרת את תווית `chat` שבה האתר משתמש.

### 4. שימוש בצ'אט

1. פתח את אתר GitHub Pages.
2. בהגדרות הזן GitHub Fine-grained Personal Access Token עם הרשאת Issues: Read and write למאגר.
3. שלח הודעה. GitHub Actions יופעל אוטומטית ויפרסם את תשובת המודל ב-Issue.
4. בחר מודל בתפריט שבשורת הכתיבה. רשימת המודלים מתעדכנת מתוך הרשימה שה-Model Proxy מספקת, ומופיעה גם בסוף כל תשובת AI.
5. סמן **חיפוש באינטרנט** כדי שה-Action יבצע חיפוש DuckDuckGo ויעביר למודל את הכותרות, התקצירים והקישורים שמצא.

בפעם הראשונה, לפני שהתקבלה תשובת AI, עדיין אין באתר רשימה שניתן לאכלס ממנה את תפריט בחירת המודל. לאחר התשובה הראשונה, רשימת המודלים תופיע בתגובה ותהיה זמינה לבחירה בהמשך השיחה.

## קבצים עיקריים

- `.github/workflows/ai-reply.yml` — מפעיל את הבוט בעת פתיחת שיחה או הוספת הודעה.
- `scripts/refresh_creds.sh` — מרענן הרשאות Kaggle Model Proxy ורשימת מודלים.
- `scripts/model.py` — לקוח Kaggle Model Proxy.
- `scripts/reply.py` — בניית היסטוריית שיחה, חיפוש אינטרנט ופרסום תשובה.
- `site/index.html` — ממשק הצ'אט.
- `.github/workflows/pages.yml` — פרסום GitHub Pages.
- `system_prompt.txt` — הנחיות המערכת שנשלחות למודל.

## חיפוש באינטרנט

החיפוש מתבצע מתוך סביבת GitHub Actions מול DuckDuckGo. הוא אינו דורש מפתח API נוסף, אך תלוי בכך ש-GitHub Actions יוכל לגשת לשירות החיפוש. כאשר החיפוש נכשל או אינו מחזיר תוצאות, המודל מקבל הוראה לציין זאת ולא להציג את התשובה כאילו אומתה ברשת.

## אבטחה ומגבלות

- מפתחות Kaggle ו-Model Proxy אינם נשלחים לדפדפן ואינם נכתבים ל-Issue.
- `.env.proxy` הוא קובץ זמני בסביבת GitHub Actions ואינו נשמר ב-repository.
- טוקן GitHub של המשתמש נשמר ב-localStorage בדפדפן ומאפשר גישה ל-Issues בהתאם להרשאות שהוענקו לו.
- אם המאגר ציבורי, ה-Issues והתוכן שבהם ציבוריים.
- כל הודעה מפעילה GitHub Actions, ולכן השימוש כפוף למכסות GitHub Actions ולמכסות Kaggle Model Proxy.
- GitHub אינו מפעיל workflow נוסף בעקבות תגובת הבוט שנכתבה באמצעות `GITHUB_TOKEN`, כדי למנוע לולאת תגובות.

