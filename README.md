# צ'אט AI דרך Kaggle Model Proxy + GitHub Actions + GitHub Issues

ממשק צ'אט בעברית. השיחות נשמרות ב-GitHub Issues. מודלי ה-AI נצרכים דרך Kaggle Model Proxy, מתוך סביבת GitHub Actions.

## ארכיטקטורה

1. אתר GitHub Pages מציג את ממשק הצ'אט ושומר הודעות ב-GitHub Issues.
2. **Workflow סשן אחד** מופעל ידנית או לפי לוח זמנים. הוא סורק את כל השיחות הפתוחות עם התווית `chat` ומגיב להודעות חדשות.
3. הסשן מרענן פעם אחת את פרטי הגישה ל-Kaggle Model Proxy באמצעות `kaggle benchmarks init`.
4. לכל שיחה נשמרת סביבת Bash זמנית נפרדת, לאורך חיי הסשן. המודל יכול לבקש פקודות Bash באמצעות tool calling, לקבל את הפלט ולהמשיך.
5. היסטוריית השיחה נבנית מה-Issue ומהתגובות הקודמות ונשלחת למודל בכל פנייה.

## הפעלה

1. באתר הצ'אט לחץ על **הפעל סשן**. הכפתור שולח בקשת `workflow_dispatch` ל-GitHub Actions.
2. השאר את הריצה פעילה. היא תטפל בכל השיחות הפתוחות עם התווית `chat`.
3. אתר הצ'אט ממשיך ליצור Issues ולהוסיף תגובות; הוא אינו מפעיל Workflow לכל הודעה.
4. ממשק הצ'אט מסתנכרן ברקע מול GitHub: רשימת השיחות מתעדכנת, והתגובות בשיחה הפתוחה נטענות מחדש אוטומטית. הסנכרון מתבצע כל 4 שניות בזמן שממתינים לתשובה, כל 12 שניות במצב רגיל, וכל 30 שניות כשהלשונית ברקע.
4. אפשר גם להפעיל ידנית דרך Actions → **Persistent Kaggle Model Proxy Chat Session** → Run workflow. הסשן מתחדש אוטומטית לפי לוח הזמנים.

## הגדרה ראשונית

### GitHub Pages

במאגר GitHub פתח Settings → Pages ובחר:
Build and deployment → Source → GitHub Actions.

### Secrets

ב-Settings → Secrets and variables → Actions הוסף:

- `KAGGLE_API_TOKEN` — או לחלופין `KAGGLE_USERNAME` וגם `KAGGLE_KEY` (נדרש עבור Kaggle Model Proxy).
- `KADO_API_KEY` — מפתח שרת של Kado (אופציונלי; נדרש רק אם בוחרים Kado API בממשק).

הקובץ `.env.proxy` נוצר זמנית בכל ריצה ואינו נשמר במאגר. בחירת Kado אינה תלויה בפרטי הגישה של Kaggle; היא משתמשת ב-`https://api.kado.so/v1` ובמודל `kado`.

### הרשאות אתר

באתר יש להזין GitHub Fine-grained Personal Access Token עם הרשאות **Issues: Read and write** וגם **Actions: Read and write** למאגר. הרשאת Actions נדרשת לכפתור **הפעל סשן**, והרשאת Issues נדרשת לניהול השיחות.

## זיכרון שיחה

ההודעות והתשובות נשמרות ב-Issue המתאים. בכל פנייה, `scripts/reply.py` בונה את רצף ההודעות הקודם ושולח אותו למודל (עד 40 הודעות ועד 60,000 תווים). לכן המודל מקבל את ההקשר של השיחה ולא רק את ההודעה האחרונה. היסטוריה ישנה יותר נשארת ב-GitHub גם כאשר היא חורגת מהחלון שנשלח למודל.

## ספקי מודלים

בממשק אפשר לבחור בין Kaggle Model Proxy לבין Kado API. עבור Kado יש להגדיר את `KADO_API_KEY` ב-GitHub Actions Secrets. בקשות נשלחות ל-`https://api.kado.so/v1/chat/completions` עם המודל `kado`; לכל Issue נוצר `safety_identifier` יציב ואנונימי באמצעות SHA-256 של מזהה המאגר ומספר השיחה. המפתח נשאר בצד השרת ואינו נחשף בדפדפן. Kado תומך ב-OpenAI-compatible tool calling. כאשר חיפוש האינטרנט כבוי, נשלח גם `x-kado-web-search: off`.

## כלי אינטרנט ו-GitHub

- כאשר מסמנים באתר **חיפוש באינטרנט**, המודל מקבל כלי `web_search` לחיפוש חי וכלי `web_fetch` לקריאת דפי HTTPS. החיפוש מתבצע לפי הצורך במהלך השיחה, ולא רק פעם אחת לפני הפנייה.
- כלי `github_clone` מאפשר למשוך מאגר GitHub לתיקיית העבודה של השיחה. הוא משתמש בהרשאת GitHub Actions של המאגר, בלי לחשוף את הטוקן לסביבת Bash.
- Bash מקבל גישת רשת יוצאת, ולכן אפשר להשתמש ישירות ב-`git clone`, `curl`, `wget` ולהתקין חבילות.
- זמינות הכלים תלויה בתמיכת tool calling של המודל שנבחר. אם הספק אינו תומך בכך, המודל לא יוכל להפעיל אותם באותה תשובה.

## סביבת Bash

- לכל Issue יש סביבת עבודה נפרדת שנשמרת לאורך חיי ה-Workflow.
- פקודות רצות בתוך Docker עם רשת יוצאת (`--network bridge`), ללא מפתחות או משתני סוד של ה-runner, עם מגבלת 1 CPU, 512 MB RAM ו-60 שניות לפקודה.
- סביבת העבודה זמנית ונמחקת בסיום ריצת ה-Workflow.
- Bash זמין רק אם מודל/ספק Kaggle Model Proxy תומך ב-OpenAI tool calling. אם אינו תומך, הצ'אט ממשיך ללא Bash.
- Bash יכול לגשת לאינטרנט. המכולה עדיין מבודדת ממשתני הסביבה והסודות של ה-runner ומוגבלת במשאבים.

## מגבלות ותפעול

- GitHub Actions מגביל ריצה בודדת לשש שעות. הסשן מסיים לאחר כ-5 שעות ו-45 דקות; תזמון כל חמש שעות מבטיח ריצה עוקבת, בכפוף לתורי GitHub Actions ולמגבלות החשבון.
- יש רק Workflow סשן פעיל אחד בכל זמן.
- אם הסשן נכשל, אפשר להפעיל אותו מחדש דרך Actions.
- שיחות ציבוריות במאגר ציבורי גלויות לציבור. אין לכתוב בהן מידע סודי.
- לוגי Actions אינם אמורים לכלול תוכן הודעות, פקודות Bash או פלטי כלים.

## קבצים עיקריים

- `.github/workflows/ai-reply.yml` — סשן הצ'אט המתמשך (השם נשמר כדי לא לשבור קישורים קיימים; טריגרים של issue/comment הוסרו).
- `scripts/session.py` — סריקת שיחות, זיהוי הודעות חדשות וניהול סביבת הסשן.
- `scripts/reply.py` — בניית היסטוריה ופרסום תשובות.
- `scripts/model.py` — Kaggle Model Proxy ו-Bash tool.
- `scripts/refresh_creds.sh` — רענון הרשאות Kaggle Model Proxy.
- `site/index.html` — ממשק הצ'אט.
- `system_prompt.txt` — הנחיות המערכת.

