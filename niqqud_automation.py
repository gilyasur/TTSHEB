#!/usr/bin/env python3
"""
אוטומציה להמרת טקסט לניקוד באמצעות כלי אינטרנט.
משתמש ב-Playwright לפתיחת הדף, הזנת הטקסט וחילוץ התוצאה.
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config_ui.json"

# Presets for known tools
PRESETS = {
    "nakdan": {
        "url": "https://nakdanpro.dicta.org.il/",
        "input_selector": ".ProseMirror, textarea",
        "output_selector": ".ProseMirror, .ce-block__content",
        "button_selector": "button:has-text('נקד'), button.btn-primary",
        "wait_sec": 8,
    },
    "nakdan-fast": {
        "url": "https://nakdan.dicta.org.il/",
        "input_selector": "#input-textarea, textarea.nikud-textarea, textarea",
        "output_selector": "#input-textarea, textarea.nikud-textarea, textarea, [class*='result'], [class*='output'], [class*='tag']",
        "button_selector": None,
        "wait_sec": 1.5,
        "auto_nikud": True,
    },
    "nakdimon": {
        "url": "https://nakdimon.org/",
        "input_selector": "textarea, [contenteditable=true]",
        "output_selector": "[contenteditable=true], .output, .result",
        "button_selector": "button, [type=submit]",
        "wait_sec": 4,
    },
}

def get_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}

def get_niqqud_config():
    cfg = get_config()
    auto = cfg.get("niqqud_automation") or {}
    preset_name = auto.get("preset")
    if preset_name and preset_name in PRESETS:
        base = PRESETS[preset_name].copy()
        base.update({k: v for k, v in auto.items() if k != "preset" and v is not None and v != ""})
        return base
    
    url = (auto.get("url") or "").strip()
    if not url:
        url = PRESETS["nakdan"]["url"]
    return {
        "url": url,
        "input_selector": (auto.get("input_selector") or ".ProseMirror, textarea").strip(),
        "output_selector": (auto.get("output_selector") or ".ProseMirror").strip(),
        "button_selector": (auto.get("button_selector") or "button:has-text('נקד')").strip(),
        "wait_sec": int(auto.get("wait_sec", 8)) or 8,
    }

def _log(msg: str) -> None:
    print(f"[NIQUD-AUTO] {msg}", flush=True)

def _strip_niqqud(s: str) -> str:
    """Remove niqqud (vowel points) so nakdan gets plain text and adds fresh vocalization."""
    return "".join(c for c in s if not ("\u05B0" <= c <= "\u05BD" or c == "\u05BF"))

def run_automation(text: str, wait_sec_override=None) -> str:
    """Run Playwright automation and return niqqud text."""
    _log("מתחיל run_automation")
    if any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in text[:500]):
        text = _strip_niqqud(text)
        _log("הסרתי ניקוד מהקלט – שולח טקסט גולמי לנקדן")
    try:
        from playwright.sync_api import sync_playwright
        _log("Playwright נטען בהצלחה")
    except ImportError as e:
        _log(f"ImportError: {e}")
        return json.dumps({"error": "התקן Playwright: pip install playwright && playwright install chromium"})

    cfg = get_niqqud_config()
    url = cfg["url"]
    input_sel = cfg["input_selector"]
    output_sel = cfg["output_selector"]
    button_sel = cfg.get("button_selector")
    wait_sec = wait_sec_override if wait_sec_override is not None else cfg.get("wait_sec", 8)
    if len(text) > 500:
        wait_sec = max(wait_sec, 3 + len(text) // 500)
    auto_nikud = cfg.get("auto_nikud", False)
    _log(f"config: url={url}, wait_sec={wait_sec}, auto_nikud={auto_nikud}")

    with sync_playwright() as p:
        _log("מפעיל Chromium...")
        headless = cfg.get("headless", True)
        browser = p.chromium.launch(headless=headless)
        try:
            page = browser.new_page()
            _log(f"פותח {url}...")
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
            _log("domcontentloaded, מחכה ל-networkidle...")
            page.wait_for_load_state("networkidle", timeout=10000)
            _log("הדף נטען")
            page.wait_for_timeout(800)

            # --- סגירת פופאפ "ברוכים הבאים" ---
            welcome = page.locator("#welcome-popup, .modal.show")
            if welcome.count() > 0:
                _log("מסגיר חלון ברוכים הבאים...")
                try:
                    clicked = page.evaluate("""() => {
                        const popup = document.getElementById('welcome-popup');
                        if (popup) {
                            const btn = popup.querySelector('button.btn-primary, .modal-footer button, button');
                            if (btn) { btn.click(); return true; }
                        }
                        return false;
                    }""")
                    if clicked:
                        _log("לחצתי (JS) על כפתור בפופאפ")
                    page.wait_for_timeout(1000)
                except Exception as ex:
                    _log(f"JS click נכשל: {ex}")
                
                # גיבוי לסגירת חלון
                try:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(300)
                except Exception:
                    pass
        except Exception as e:
            _log(f"שגיאה בטעינה: {e}")
            browser.close()
            return json.dumps({"error": f"שגיאה בטעינת הדף: {e}"})

        try:
            # --- שלב 1: הזנת הטקסט ---
            input_found = False
            _log(f"מחפש input: {input_sel}")
            for sel in input_sel.split(","):
                sel = sel.strip()
                if not sel: continue
                try:
                    el = page.locator(sel).first
                    cnt = el.count()
                    _log(f"  selector '{sel}': count={cnt}")
                    if cnt > 0:
                        el.click()
                        page.keyboard.press("Control+A")
                        page.keyboard.press("Backspace")
                        if "textarea" in sel.lower():
                            el.fill(text) # ב-textarea רגיל .fill זה מצוין
                        else:
                            page.keyboard.insert_text(text) # בעורך חכם עדיף הקלדה מדומה
                        
                        input_found = True
                        _log(f"  הזנתי טקסט ב-{sel}")
                        if auto_nikud:
                            try:
                                page.locator(sel).first.evaluate("el => { el.dispatchEvent(new Event('input', {bubbles: true})); el.blur(); }")
                            except Exception:
                                pass
                        break
                except Exception as ex:
                    _log(f"  selector '{sel}' שגיאה: {ex}")
                    continue
            
            # Fallback אחרון
            if not input_found:
                _log("fallback: מחפש textarea כללי")
                ta = page.locator("textarea").first
                if ta.count() > 0:
                    ta.fill(text)
                    input_found = True
                    _log("הזנתי ב-textarea כללי")
            
            if not input_found:
                _log("לא נמצא שדה קלט!")
                browser.close()
                return json.dumps({"error": "לא נמצא שדה להזנת טקסט."})

            # --- שלב 2: הגדרת "החל ניקוד" (רק בנקדן מקצועי) ---
            if not auto_nikud:
                _log("בוחר הגדרת 'החל ניקוד על הטקסט'...")
                try:
                    page.evaluate("""() => {
                        const input = document.getElementById('use-auto-nikud');
                        if (input) { input.checked = true; input.dispatchEvent(new Event('change', {bubbles: true})); }
                    }""")
                except Exception:
                    pass

            # --- שלב 3: לחיצה על כפתור (רק אם אין ניקוד אוטומטי) ---
            clicked = False
            if auto_nikud:
                _log("ניקוד אוטומטי – ממתין לעדכון (ללא לחיצת כפתור)")
                page.wait_for_timeout(500)
                clicked = True
            else:
                _log("מחפש כפתור הפעלה (Run)...")
                page.wait_for_timeout(500)
            
            if not auto_nikud:
                # JS חכם למציאת הכפתור הראשי (נקדן מקצועי: "נקד")
                try:
                    clicked = page.evaluate("""() => {
                    const isTarget = (el) => {
                        if (el.closest('.modal') || el.closest('#welcome-popup')) return false;
                        const t = (el.innerText || el.textContent || el.value || '').replace(/[\\u0591-\\u05C7]/g, '').trim();
                        return t === 'ניקוד' || t === 'נקד' || t === 'נקד!' || t === 'נַקֵּד' || t.includes('ניקוד') || t.includes('נקד');
                    };
                    let target = null;
                    for (const sel of ['button', '.btn', '[role="button"]', 'input[type="submit"]', 'a', 'span', 'div']) {
                        const els = document.querySelectorAll(sel);
                        target = Array.from(els).find(isTarget);
                        if (target) break;
                    }
                    if (!target) {
                        const candidates = Array.from(document.querySelectorAll('*')).filter(el => {
                            const t = (el.innerText || el.textContent || '').trim();
                            return (t === 'ניקוד' || t === 'נקד') && el.offsetParent && !el.closest('.modal') && 
                                !Array.from(el.children).some(c => (c.innerText||c.textContent||'').includes('ניקוד') || (c.innerText||c.textContent||'').includes('נקד'));
                        });
                        target = candidates.sort((a,b) => (a.innerText||'').length - (b.innerText||'').length)[0];
                    }
                    if (target) { 
                        target.click(); 
                        return true; 
                    }
                    return false;
                }""")
                    if clicked:
                        _log("לחצתי (JS) על כפתור הביצוע הראשי!")
                    else:
                        diag = page.evaluate("""() => {
                            const all = Array.from(document.querySelectorAll('*')).filter(el => {
                                const t = (el.innerText || el.textContent || '').trim();
                                return t === 'ניקוד' || t === 'נקד' || (t.length < 20 && (t.includes('ניקוד') || t.includes('נקד')));
                            }).map(el => ({ tag: el.tagName, text: (el.innerText||el.textContent||'').trim().slice(0,25), classes: el.className?.slice(0,40) }));
                            return JSON.stringify(all.slice(0, 15));
                        }""")
                        _log(f"כפתור לא נמצא. אלמנטים עם 'ניקוד'/'נקד': {diag}")
                except Exception as ex:
                    _log(f"שגיאה ב-JS click חכם: {ex}")

            # גיבוי: Playwright locator לפי טקסט
            if not clicked:
                for label in ["ניקוד", "נקד"]:
                    try:
                        btn = page.get_by_role("button", name=label)
                        if btn.count() > 0:
                            btn.first.click(timeout=3000)
                            _log(f"לחצתי על כפתור '{label}' (get_by_role)")
                            clicked = True
                            break
                    except Exception:
                        pass
                if not clicked:
                    for label in ["ניקוד", "נקד"]:
                        try:
                            btn = page.locator(f"button:has-text('{label}')")
                            if btn.count() > 0:
                                btn.first.click(timeout=3000)
                                _log(f"לחצתי על כפתור (has-text: {label})")
                                clicked = True
                                break
                        except Exception:
                            pass

            # גיבוי לסלקטורים רגילים מתוך הקונפיגורציה
            if not clicked and button_sel and not auto_nikud:
                for sel in button_sel.split(","):
                    sel = sel.strip()
                    if not sel or "החל ניקוד" in sel: continue # מדלג על הגדרות
                    try:
                        btn = page.locator(sel).first
                        if btn.count() > 0:
                            btn.click(timeout=3000, force=True)
                            _log(f"לחצתי על {sel}")
                            clicked = True
                            break
                    except Exception:
                        continue

            # --- שלב 4: המתנה לתוצאה (ניקוד או ProseMirror) ---
            _log(f"ממתין לתוצאה (עד {wait_sec} שניות)...")
            try:
                # נקדן מהיר: הטקסט מתעדכן באותו textarea עם ניקוד
                for _ in range(wait_sec * 2):
                    page.wait_for_timeout(500)
                    has_niqqud = page.evaluate("""() => {
                        const el = document.querySelector('#input-textarea') || document.querySelector('textarea') || document.querySelector('.ProseMirror');
                        if (!el) return false;
                        const t = (el.value !== undefined ? el.value : (el.innerText || el.textContent || '')) || '';
                        return /[\\u05B0-\\u05BD\\u05BF]/.test(t);
                    }""")
                    if has_niqqud:
                        _log("זיהיתי ניקוד בתוצאה!")
                        page.wait_for_timeout(1500)
                        break
                else:
                    page.wait_for_selector('.ProseMirror', state='attached', timeout=3000)
                page.wait_for_timeout(1200)
            except Exception:
                _log("ממשיך לחילוץ פלט...")
                page.wait_for_timeout(500)

            # --- שלב 5: חילוץ פלט ---
            result = ""
            _log(f"מחלץ פלט: {output_sel}")

            try:
                result = page.evaluate("""() => {
                    const getText = (el) => (el?.value !== undefined ? el.value : (el?.innerText || el?.textContent || '')) || '';
                    const hasNiqqud = (t) => /[\\u05B0-\\u05BD\\u05BF]/.test(t);
                    const candidates = [
                        document.querySelector('#input-textarea'),
                        document.querySelector('textarea.nikud-textarea'),
                        document.querySelector('textarea'),
                        document.querySelector('.ProseMirror'),
                        ...document.querySelectorAll('.ce-block__content'),
                        ...document.querySelectorAll('[contenteditable="true"]'),
                        ...document.querySelectorAll('[class*="result"], [class*="output"], [class*="tag"], [class*="chip"], [class*="badge"]')
                    ].filter(Boolean);
                    
                    let best = '';
                    for (const el of candidates) {
                        const t = getText(el).trim();
                        if (!t) continue;
                        if (hasNiqqud(t)) return t;
                        if (!best || t.length > best.length) best = t;
                    }
                    if (!best || !hasNiqqud(best)) {
                        const all = Array.from(document.querySelectorAll('*')).map(el => getText(el).trim()).filter(t => t && hasNiqqud(t) && t.length < 200);
                        best = all.sort((a,b) => a.length - b.length)[0] || best;
                    }
                    return best;
                }""")
                if result:
                    _log(f"  JS extraction: len={len(result)}, preview={repr(result[:80])}")
                    has_n = any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in result[:300])
                    same_as_input = result.strip() == text.strip()
                    _log(f"  extraction: has_niqqud={has_n} same_as_input={same_as_input}")
                    if same_as_input and not has_n and len(text) > 50:
                        _log("  התוצאה זהה לקלט – ממתין 2 שניות ומנסה שוב...")
                        page.wait_for_timeout(2000)
                        result2 = page.evaluate("""() => {
                            const el = document.querySelector('#input-textarea') || document.querySelector('textarea');
                            return el ? ((el.value !== undefined ? el.value : el.innerText || '') || '').trim() : '';
                        }""")
                        if result2 and (result2 != text.strip() or any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in (result2 or "")[:300])):
                            result = result2
                            has_n2 = any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in (result or "")[:300])
                            _log(f"  ניסיון חוזר: len={len(result)}, has_niqqud={has_n2}")
            except Exception as ex:
                _log(f"  JS extraction שגיאה: {ex}")

            if not result:
                for sel in output_sel.split(","):
                    sel = sel.strip()
                    try:
                        el = page.locator(sel).first
                        if el.count() > 0:
                            result = el.inner_text() or el.get_attribute("value") or ""
                            if result:
                                result = str(result).strip()
                                _log(f"  {sel}: len={len(result)}, preview={repr(result[:80])}")
                                break
                    except Exception:
                        continue

            _log(f"תוצאה סופית: len={len(result)}, success={bool(result)}")
            browser.close()
            return json.dumps({"text": result if result else text, "success": bool(result)})
            
        except Exception as e:
            _log(f"Exception: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            browser.close()
            return json.dumps({"error": str(e)})

if __name__ == "__main__":
    text = sys.stdin.read().strip() if not sys.argv[1:] else " ".join(sys.argv[1:])
    if not text:
        print(json.dumps({"error": "לא הוזן טקסט"}))
        sys.exit(1)
    print(run_automation(text))