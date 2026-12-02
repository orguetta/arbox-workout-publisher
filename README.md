# Arbox Workout Publisher

כלי קטן שלוקח קובץ תוכנית חודשי של HYPR ומפרסם אותו ל-Arbox, יום אחרי יום, דרך `POST /v3/workouts/publish` של ה-API הציבורי של Arbox ([תיעוד](https://arboxserver.arboxapp.com/docs/api)).
הכלי רץ מהמחשב שלך. אין שרת ואין תלויות חיצוניות: Python 3.9 ומעלה בלבד.

## מה חשוב לדעת לפני שמתחילים

- **אין מחיקה או עדכון של אימון ב-API.** אימון שנוצר לא נכון נמחק ידנית ב-Arbox.
- **אימון כפול לאותו תאריך ושיעור מחזיר שגיאה 500.**
- **מפתח ה-API נשאר בטרמינל שלך** כמשתנה `ARBOX_API_KEY`. הוא לא נכתב לקבצים ולא מודפס. כשעובדים עם עוזר AI, אתה מריץ את פקודות השליחה בעצמך.
- הפקודה `send_days.py` היא **dry run כברירת מחדל**. רק עם `--yes` היא שולחת.

## התהליך החודשי

### 1. הכנה חד-פעמית
```bash
cp config.example.json config.json
export ARBOX_API_KEY="..."        # בטרמינל שלך בלבד
python3 fetch_catalog.py          # מדפיס מזהי חלקים, סוגי אימון ושיעורים
```
מלא את `config.json` לפי הפלט:

| שדה | משמעות |
|---|---|
| `box_category_id` | השיעור שאליו נכנס האימון (למשל WOD) |
| `workout_type_id` | סוג האימון (למשל `General`) |
| `sections` | מזהי Strength, Skill, Technique, Metcon, Prep |
| `program_start` | התאריך הראשון בקובץ. משמש לקביעת השנה של כל יום |
| `from_date` | מאיזה תאריך לבנות. ימים קודמים כבר רשומים |
| `practice_overrides` | החלטה ידנית ליום, למשל `{"05-12": "skill"}` |

אם חסר חלק ב-Arbox (למשל Prep), צור אותו שם קודם והרץ שוב את `fetch_catalog.py`.

### 2. בנייה ובדיקה
```bash
python3 build_payloads.py "/path/to/HYPR דצמבר 2026.html"
```
נוצרים `payloads/` (קובץ לכל תאריך) ו-`preview.txt`. **קרא את `preview.txt` לפני שממשיכים.**
אם יש בלוק Practice שהכלי לא יודע לסווג, הוא עוצר ומדפיס את התאריכים. הוסף אותם ל-`practice_overrides` והרץ שוב.

### 3. שליחה
```bash
python3 send_days.py --all                  # dry run: רק רשימה
python3 send_days.py 2026-12-07 --yes       # תאריך אחד
```
בדוק את התאריך הראשון ב-Arbox. אם הוא נראה נכון:
```bash
python3 send_days.py --all --yes
```
הסקריפט עוצר בשגיאה הראשונה, רושם הצלחות ב-`sent.log`, ולא שולח תאריך פעמיים.

### 4. בדיקה ב-Arbox
`200` אומר שה-API קיבל את הבקשה, לא איך האימון נראה. עבור על הימים המיוחדים: Prep, Technique, ימים עם Metcon בלבד.

## כללי המיפוי

- חלק נפתח מתוך כותרת: `Strength:` ל-Strength, `Metcon:` / `Heavy Metcon:` / `Partner Metcon:` ל-Metcon, `Prep:` ל-Prep.
- `Practice:` מסווג לפי התנועות: התעמלות (BMU, TTB, HSPU, kipping) ל-Skill, מוט והרמות (snatch, clean, complex) ל-Technique. אם לא ברור, הכלי שואל.
- יום בלי כותרת חלק נכנס כ-Metcon אחד.
- בכל חלק: האימון, אחריו `Scaling:`, אחריו `Stimulus:`, עם שורות ריקות ביניהם. `Int` ו-`Rx / Int / Beg` נשארים בטקסט.
- מוסרים בלוקים שמיועדים למאמן בלבד: `Notes:` ו-`Coaching Goals:`.
- בלי `title` ובלי `total_time`. Arbox מציג את שם החלק עם סוג האימון.

## תקלות נפוצות

| סימן | סיבה ופתרון |
|---|---|
| `500` על תאריך שכבר נשלח | האימון כבר קיים. מחק אותו ב-Arbox או דלג |
| `403 error code: 1010` | Cloudflare חוסם את ה-User-Agent של Python. הסקריפטים כבר שולחים User-Agent משלהם |
| `400` | פרמטר חסר או לא תקין. בדוק מול [תיעוד ה-API](https://arboxserver.arboxapp.com/docs/api) |
| `500` מיד ב-curl ידני | בפקודה `--data @קובץ` נכתב תו `@` רחב. השתמש בסקריפט |
| בלוק Practice לא מסווג | הוסף אותו ל-`practice_overrides` |

## מאיפה מגיע הקובץ

את התוכנית החודשית מקבלים כדף HTML בשם "HYPR <חודש> <שנה>", שמפורסם בקישור (Claude artifact). פותחים את הקישור, מייצאים את הדף כקובץ HTML ומעבירים אותו ל-`build_payloads.py`.
הנתונים שבתוך הקובץ המיוצא זהים לנתונים שבדף החי. כשההייפר מעדכנים את התוכנית באמצע החודש, מייצאים שוב ובונים מחדש. `send_days.py` לא שולח שוב תאריך שנרשם ב-`sent.log`, ולכן לתאריך שכבר נשלח צריך לעדכן את האימון ב-Arbox ידנית.

### בלי חשבון Claude: קובץ טקסט

הייצוא של הדף דורש להעתיק אותו לחשבון Claude שלך. מי שאין לו חשבון כזה, או שעובד עם GPT, יכול להשתמש בקובץ טקסט רגיל (`.txt` או `.md`). כל יום מתחיל בשורת כותרת `## DD-MM יום`, ואחריה שורות האימון כמו שהן בתוכנית:

```text
## 07-12 Monday
Strength:
Every 2:30 x 5
5 Bench Press
Metcon:
For Time:
20 Burpees
Stimulus:
- fast
## 08-12 Tuesday
Metcon:
...
```

אפשר להעתיק את הטקסט של התוכנית מהמקור שקיבלת (דף, הודעה או PDF) ולבקש מ-GPT להמיר אותו לפורמט הזה. דוגמה לבקשה:

> המר את תוכנית האימונים הבאה לטקסט שבו כל יום מתחיל בשורה `## DD-MM יום`. אל תשנה, תתרגם או תקצר שום שורה. שמור על הכותרות `Strength:`, `Practice:`, `Metcon:`, `Scaling:`, `Stimulus:` ו-`Notes:` כמו שהן.

לאחר מכן הרץ: `python3 build_payloads.py program.txt` וקרא את `preview.txt` לפני שליחה. כשמעבירים טקסט דרך מודל חייבים להשוות כמה ימים לקובץ המקור, כי המודל עלול לשנות שורות.

## מבנה הקובץ שהכלי מצפה לו

אובייקט `DAYS` בתוך ה-HTML (או קובץ JSON באותו מבנה):

```json
{"07-12": {"weekday": "Monday", "lines": ["Strength:", "Every 2:30 x 5", "Metcon:", "For Time:", "Stimulus:", "- fast"]}}
```

הכותרות שהכלי מזהה מוגדרות בראש `build_payloads.py` (`LEAD` ו-`MARKERS`). אם הקובץ שלך שונה, התאם שם את הכותרות או המר אותו למבנה הזה.

## עבודה עם Claude או GPT

תן לעוזר את `AGENT.md`. הוא כתוב לכל מודל וקובע כללים קשיחים: הוא לא קורא את המפתח, לא מריץ שליחה בעצמו, ושולח תאריך אחד לפני השאר.

## בדיקות

```bash
python3 -m unittest -v test_build
```
