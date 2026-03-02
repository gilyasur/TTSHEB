# ניקוד אוטומטי – אוטומציה לכלי אינטרנט

כפתור "ניקוד אוטומטי" בממשק משתמש ב-Playwright כדי לפתוח כלי ניקוד באינטרנט, להזין את הטקסט ולחלץ את התוצאה.

## התקנה

```bash
pip install playwright
playwright install chromium
```

## הגדרה

ב־`config_ui.json`:

```json
"niqqud_automation": {
  "preset": "nakdan",
  "url": null,
  "input_selector": null,
  "output_selector": null,
  "button_selector": null,
  "wait_sec": 5
}
```

### Presets מובנים

- **nakdan-fast** – הנקדן המהיר (nakdan.dicta.org.il) – פשוט ומהיר, מומלץ
- **nakdan** – נקדן מקצועי (nakdanpro.dicta.org.il)
- **nakdimon** – Nakdimon (nakdimon.org)

### כלי מותאם אישית

אם אתה משתמש בכלי אחר:

1. הגדר `"preset": null` או השאר ריק
2. הוסף `"url": "https://your-tool.com/"`
3. אם צריך, עדכן את ה־selectors:
   - `input_selector` – CSS selector לשדה הקלט (למשל `#text-input`)
   - `output_selector` – CSS selector לשדה הפלט
   - `button_selector` – CSS selector לכפתור ההמרה (אם יש)

### איך למצוא selectors

1. פתח את כלי הניקוד בדפדפן
2. לחץ F12 (Developer Tools)
3. השתמש ב־Inspector כדי לבדוק את ה־id או class של שדה הקלט והפלט

## שימוש

במודאל עריכת הגייה: הזן מילה או טקסט, ולחץ על "ניקוד אוטומטי". התוצאה תופיע בשדה ההגייה.
