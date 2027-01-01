# onepiece-bot-fa

ربات تلگرامی اخبار فارسی «وان‌پیس» که روی GitHub Actions اجرا می‌شود؛ خبرها را از منابع مختلف می‌گیرد، فیلتر و ترجمه می‌کند و با ظاهر یکپارچه در کانال تلگرام منتشر می‌کند.

## امکانات

- جمع‌آوری اخبار از Bing News، Google News و سایت‌های Dexerto، AnimeHunch، OtakuKart، CBR، ScreenRant، ComicBook، FandomWire، GameRant، Siliconera، ComingSoon، Anime Corner، Anime News Network و MyAnimeList
- حذف موارد نامرتبط/تبلیغاتی/تکراری و جلوگیری از ارسال تکراری با `seen.json`
- ترجمه با Gemini (با مدل جایگزین) و در صورت نبود آن با Google Translate / MyMemory
- استایل حرفه‌ای پست‌ها: دسته‌بندی، نقل‌قول (blockquote)، منبع لینک‌دار، هشتگ و فوتر کانال
- **پست روزانه شخصیت وان‌پیس**: هر روز یک‌بار آلبوم ۶ عکسی از **یک شخصیت** با عکس‌های Pinterest + نام فارسی/انگلیسی، نقش، جمله معروف و هشتگ اسم شخصیت (در صورت خطای Pinterest، یک عکس از AniList به‌عنوان جایگزین استفاده می‌شود؛ تعداد عکس‌ها با `CHARACTERS_PER_DAY` قابل تنظیم است)
- پست خودکار تولد شخصیت‌ها (به وقت تهران) و قسمت جدید انیمه از AniList
- نمایش لینک/آیدی کانال در پایین همه‌ی پست‌ها
- محدودکردن طول کپشن به سقف تلگرام و ارسال متنی در صورت طولانی‌بودن
- تست‌های واحد بدون نیاز به شبکه (`tests/test_bot.py`)

## تنظیمات (GitHub Secrets)

| نام | الزامی | توضیح |
| --- | --- | --- |
| `BOT_TOKEN` | بله | توکن ربات تلگرام |
| `CHANNEL_ID` | بله | آی‌دی کانال مقصد (مثلاً `@channel` یا عدد `-100...`) |
| `CHANNEL_USERNAME` | خیر | یوزرنیم کانال برای لینک کلیک‌پذیر در فوتر (مثلاً `@channel`)؛ اگر `CHANNEL_ID` به شکل `@channel` باشد لازم نیست |
| `GEMINI_API_KEY` | خیر | کلید Gemini؛ اگر نباشد ترجمه ماشینی استفاده می‌شود |
| `GEMINI_MODEL` | خیر | نام مدل Gemini (پیش‌فرض: `gemini-flash-latest`) |

متغیرهای محیطی اختیاری: `MAX_POSTS` (پیش‌فرض `1`)، `CHARACTERS_PER_DAY` (تعداد عکس‌های پست روزانه شخصیت‌ها، پیش‌فرض `6` و حداکثر `10`)، `REQUIRE_GEMINI` (پیش‌فرض `1`؛ با `0` در صورت خطای Gemini ترجمه ماشینی جایگزین می‌شود)، `SEEN_FILE` (پیش‌فرض `seen.json`).

## اجرای محلی

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
# ویندوز (PowerShell)
$env:BOT_TOKEN="..."; $env:CHANNEL_ID="@..."; python bot.py
# لینوکس/مک
BOT_TOKEN="..." CHANNEL_ID="@..." python bot.py
```

## گردش کار

- فایل `.github/workflows/bot.yml` هر ۴ ساعت اجرا می‌شود (و با `workflow_dispatch` دستی هم قابل اجراست).
- ابتدا تست‌ها اجرا می‌شوند، سپس ربات و در پایان در صورت تغییر `seen.json` کامیت و پوش می‌شود.
- برای افزودن فید جدید به لیست `FEEDS`، کلمات مسدود به `BLOCK`، دسته‌بندی‌ها به `CATS`، ترجمه اسامی به `GLOSSARY`، تولدها به `BDAYS` و شخصیت‌های پست روزانه به `CHARACTERS` در `bot.py` اضافه کنید.
- پست روزانه شخصیت‌ها بر اساس تاریخ تهران یک‌بار در روز ساخته می‌شود (کلید `char:YYYY-MM-DD`)، هر روز یک شخصیت به‌ترتیب از لیست `CHARACTERS` انتخاب می‌شود و عکس‌های همان شخصیت از Pinterest جستجو و ارسال می‌شوند.
