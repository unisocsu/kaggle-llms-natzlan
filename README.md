# צ'אט AI דרך Kaggle Benchmarks + GitHub Issues + GitHub Pages

ממשק צ'אט בעברית. השיחות נשמרות כ-GitHub Issues, אבל יצירת התשובות מתבצעת ישירות מול **Kaggle Benchmarks מתוך מחברת Kaggle** — ללא Kaggle Model Proxy וללא מפתחות API של ספקים חיצוניים.

## הארכיטקטורה

1. אתר GitHub Pages מציג את הצ'אט.
2. כל שיחה והודעות המשתמש נשמרות ב-GitHub Issue.
3. מחברת Kaggle מריצה שרת HTTP קטן ומתחברת ל-Kaggle Benchmarks SDK.
4. האתר שולח למחברת בקשות OpenAI-compatible, והמחברת מחזירה תשובה מהמודל שנבחר.
5. רשימת המודלים נטענת בזמן אמת מ-`kbench.llms.keys()`.

המחברת משתמשת במנהרת Cloudflare Quick Tunnel כדי לחשוף כתובת HTTPS זמנית. **המחברת חייבת להישאר פעילה בזמן השימוש באתר**; עצירת המחברת מפסיקה את השרת.

## קבצים עיקריים

- `notebooks/kaggle_benchmarks_api.ipynb` — מחברת Kaggle שמציגה את המודלים, מפעילה שרת API ופותחת מנהרת HTTPS.
- `site/index.html` — אתר הצ'אט; כולל הגדרות לכתובת השרת, מפתח הגישה ובחירת מודל.
- `.github/workflows/pages.yml` — פרסום האתר ב-GitHub Pages.
- `.github/workflows/setup.yml` — יצירת תווית `chat` ב-GitHub.
- `system_prompt.txt` — הנחיות המערכת; קובץ זה מועתק לאתר ונשלח למחברת בכל בקשה.

## התקנה והפעלה

### 1. הפעלת GitHub Pages

במאגר GitHub פתח Settings → Pages ובחר:
Build and deployment → Source → GitHub Actions.

### 2. יצירת תווית השיחות

פתח Actions → Initial setup for Kaggle Benchmarks API → Run workflow.
ההרצה יוצרת את התווית `chat` שבה האתר משתמש.

### 3. הפעלת שרת Kaggle

1. פתח את [Kaggle Benchmarks](https://www.kaggle.com/benchmarks/tasks/new) ויצור מחברת Benchmarks חדשה, שבה הספרייה `kaggle_benchmarks` זמינה.
2. ייבא או העתק למחברת את התאים מתוך `notebooks/kaggle_benchmarks_api.ipynb`.
3. ודא שהאפשרות Internet מופעלת במחברת.
4. הרץ את התאים לפי הסדר.
5. בתא הראשון תופיע רשימת המודלים הזמינים במחברת.
6. בתא הפעלת השרת יופיעו כתובת HTTPS זמנית ומפתח API. שמור אותם; אין לפרסם את המפתח.

רשימת המודלים נשלפת באמצעות:

```python
import kaggle_benchmarks as kbench
models = list(kbench.llms.keys())
print(models)
```

### 4. חיבור אתר הצ'אט

1. פתח את אתר GitHub Pages.
2. פתח הגדרות באמצעות סמל גלגל השיניים.
3. הזן Fine-grained GitHub Personal Access Token עם הרשאת Issues: Read and write למאגר הזה.
4. הזן את כתובת השרת שהמחברת הציגה ואת מפתח ה-API הזמני.
5. לחץ שמור והתחבר. האתר יטען את רשימת המודלים מהמחברת.
6. בחר מודל ולחץ שמור והתחבר.

טוקן GitHub, כתובת השרת ומפתח ה-API נשמרים ב-localStorage של הדפדפן המקומי.

### 5. שימוש שוטף

- השיחות נשמרות כ-GitHub Issues.
- האתר שולח את היסטוריית השיחה למחברת ומוסיף את תשובת המודל כתגובה ל-Issue.
- אפשר לבחור מודל אחר דרך ההגדרות.
- אם המחברת נעצרת או פגה, יש להפעיל אותה מחדש ולהעתיק לאתר את כתובת השרת והמפתח החדשים.

## אבטחה ומגבלות

- אין צורך ב-`KAGGLE_API_TOKEN`, ב-`KAGGLE_KEY` או במפתח של ספק מודלים חיצוני עבור זרימת הצ'אט החדשה.
- מפתח השרת נוצר באקראי בכל הפעלה ואינו נשמר במאגר.
- כתובת Cloudflare Quick Tunnel משתנה בכל הפעלה. יש לעדכן את הגדרות האתר לאחר הפעלה מחדש.
- המחברת אינה שירות שרת קבוע: היא תלויה בזמן הפעילות, במגבלות ובמכסה של Kaggle.
- רשימת המודלים נקבעת על ידי `kbench.llms` בסביבת המחברת; לא כל מודל בקטלוג Kaggle בהכרח זמין.
- השימוש במודלים כפוף למכסת Kaggle ולתנאי השירות שלה. אין להניח שמכסה מסוימת מובטחת לכל חשבון.
- אם המאגר ציבורי, ה-Issues והתוכן שבהם ציבוריים. לשיחות פרטיות יש להשתמש במאגר פרטי, בכפוף לזמינות GitHub Pages בתוכנית החשבון.
- אין לשתף את טוקן GitHub או את מפתח ה-API של המחברת.

## הערה על קוד ישן

הקבצים `scripts/model.py`, `scripts/reply.py` ו-`scripts/refresh_creds.sh` נשארו במאגר לעיון ותאימות היסטורית. זרימת הצ'אט החדשה אינה משתמשת בהם ואינה מפעילה את Kaggle Model Proxy.
