# צ'אט AI דרך Kaggle + GitHub Issues + GitHub Pages

ממשק צ'אט בעברית. כל שיחה נשמרת כ-GitHub Issue, וכל הודעה חדשה מפעילה GitHub Actions. ה-Action מקבל פרטי גישה קצרי-חיים ל-Kaggle Model Proxy באמצעות Kaggle CLI, שולח את היסטוריית השיחה למודל ומפרסם את התשובה כתגובה ב-Issue. אתר GitHub Pages מציג את השיחות.

## מה נמצא במאגר

- .github/workflows/chat.yml — הפעלת המודל כאשר נפתחת שיחה חדשה או מתווספת תגובה.
- .github/workflows/setup.yml — יצירת תווית chat, בדיקת התחברות ל-Kaggle ובדיקת קריאה למודל.
- .github/workflows/pages.yml — פרסום אתר הצ'אט ב-GitHub Pages.
- scripts/ — אימות מול Kaggle, קריאה למודל ותגובה ל-Issue.
- site/ — אתר הצ'אט בעברית.
- system_prompt.txt — הנחיות המערכת למודל.

## התקנה חד-פעמית

### 1. הוספת סודות Kaggle

במאגר GitHub פתח:
Settings → Secrets and variables → Actions → New repository secret

הוסף אחת משתי האפשרויות:

| שם הסוד | מה להכניס |
|---|---|
| KAGGLE_API_TOKEN | טוקן API של Kaggle (מומלץ) |

או לחלופין, אם אתה משתמש בפרטי הגישה הישנים:

| שם הסוד | מה להכניס |
|---|---|
| KAGGLE_USERNAME | שם המשתמש שלך ב-Kaggle |
| KAGGLE_KEY | מפתח ה-API הישן של Kaggle |

אין להכניס את הסודות לקובצי הפרויקט או לכתוב אותם בקוד.

### 2. הפעלת GitHub Pages

פתח Settings → Pages ובחר:
Build and deployment → Source → GitHub Actions.

### 3. בדיקת החיבור והכנת המאגר

פתח Actions → Initial setup and model test → Run workflow.

ההרצה:
1. תיצור את התווית chat.
2. תתקין את Kaggle CLI ואת ספריות Python.
3. תריץ `kaggle benchmarks init`, שמפיק פרטי גישה זמניים וגם את רשימת מזהי המודלים המורשים לטוקן.
4. תבחר מודל מתוך הרשימה הזאת ותשלח אליו הודעת בדיקה.

אם הבדיקה נכשלת, פתח את ההרצה ב-Actions ובדוק את הלוג של השלב שנכשל.

### 4. פרסום האתר

פתח Actions → Deploy chat site → Run workflow. לאחר הצלחה, כתובת האתר תהיה:

https://<GITHUB-USERNAME>.github.io/<REPOSITORY-NAME>/

### 5. חיבור האתר ל-GitHub

בכניסה הראשונה לאתר תתבקש להדביק Fine-grained Personal Access Token:
- בחר Only select repositories.
- בחר את המאגר הזה בלבד.
- תן הרשאת Issues: Read and write.

הטוקן נשמר ב-localStorage של הדפדפן שלך. הוא אינו נכלל בקובצי האתר ואינו נשלח ל-Kaggle. אפשר למחוק אותו דרך חלון ההגדרות.

## שימוש

1. פתח את אתר Pages.
2. צור שיחה חדשה וכתוב הודעה.
3. כל שיחה היא Issue עם התווית chat.
4. התשובה תופיע כתגובה ב-Issue ותוצג באתר אוטומטית.
5. כדי להמשיך, כתוב הודעה נוספת באותה שיחה.

האתר מרענן את השיחה אוטומטית. אם לא מגיעה תשובה, בדוק את לשונית Actions במאגר.

## בחירת מודל

כברירת מחדל, הקוד בוחר מודל מתוך `LLMS_AVAILABLE` — רשימת המודלים ש-Kaggle CLI מפיק עבור טוקן ה-Model Proxy הנוכחי. הוא מעדיף את `LLM_DEFAULT`, ואם הוא אינו ברשימה בוחר מודל Flash זמין או את הראשון ברשימה.

אפשר להגדיר משתנה מאגר בשם `CHAT_MODEL` דרך:
Settings → Secrets and variables → Actions → Variables → New repository variable.

אם מגדירים אותו, הערך חייב להיות מזהה מדויק שמופיע ב-`LLMS_AVAILABLE` של הטוקן. הקוד לא ינסה מזהה מומצא אם הרשימה חסרה או אם המודל שהוגדר אינו מורשה.

## התאמת האישיות

ערוך את system_prompt.txt ושמור את השינוי. ההנחיות האלה נשלחות למודל בכל שיחה.

## אבטחה ופרטיות — חשוב לקרוא

- הסודות של Kaggle נשארים ב-GitHub Actions Secrets. בכל הרצה נוצר מפתח Model Proxy זמני; הוא אינו נשמר במאגר.
- אין דרך בטוחה להגדיר סוד Kaggle אוטומטית מתוך Workflow ללא סוד או הרשאה קיימים. לכן את פרטי Kaggle מוסיפים פעם אחת ידנית בהגדרות המאגר.
- טוקן GitHub שמודבק באתר נשמר בדפדפן המקומי בלבד. השתמש בטוקן Fine-grained עם הרשאה מינימלית למאגר הזה.
- אם המאגר ציבורי, ה-Issues והתוכן שבהם ציבוריים. לשיחות פרטיות יש להפוך את המאגר לפרטי; הזמינות של GitHub Pages במאגר פרטי תלויה בתוכנית GitHub.
- ה-Workflow מגביל הפעלה לבעל המאגר, לחברים ולמשתפי פעולה. משתמשים חיצוניים אינם אמורים להפעיל את המודל ולצרוך את המכסה.
- אין לשתף את טוקן GitHub או את מפתחות Kaggle עם אחרים.

## מגבלות

- תשובה נוצרת רק כאשר GitHub Actions מצליח לרוץ ו-Kaggle Model Proxy זמין.
- המכסה נצרכת לפי השימוש במודל דרך Kaggle Model Proxy. היא נפרדת ממכסת שעות GPU/TPU של Kaggle.
- אין כרגע תמיכה בהעלאת קבצים, תמונות או שיחות פרטיות שאינן Issues.
