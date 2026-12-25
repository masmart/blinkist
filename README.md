<div align="center">
  <img src="static/images/logo.png" alt="Blinkist logo" width="180">

  # Blinkist فارسی

  **خلاصه‌ی کتاب‌های ارزشمند؛ کوتاه، خواندنی و همیشه در دسترس.**

  یک وب‌اپلیکیشن فارسی برای کشف، مطالعه و ذخیره‌ی خلاصه‌ی کتاب‌ها؛ ساخته‌شده با Flask و PostgreSQL.

  ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
  ![Flask](https://img.shields.io/badge/Flask-2.2-000000?logo=flask&logoColor=white)
  ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15%2B-4169E1?logo=postgresql&logoColor=white)
  ![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3-06B6D4?logo=tailwindcss&logoColor=white)
</div>

---

## درباره‌ی پروژه

Blinkist فارسی تجربه‌ای ساده و راست‌به‌چپ برای مرور ایده‌های مهم کتاب‌ها فراهم می‌کند. کاربران می‌توانند کتاب‌ها را بر اساس دسته‌بندی و نویسنده پیدا کنند، خلاصه‌ها را بخوانند و کتاب‌های موردعلاقه‌شان را در کتابخانه شخصی ذخیره کنند. پروژه همچنین یک پنل مدیریت محافظت‌شده برای مدیریت محتوا دارد.

## امکانات

- 📚 نمایش تازه‌ترین کتاب‌ها، دسته‌بندی‌ها و پیشنهادهای روز
- 🔎 جست‌وجوی کتاب و نویسنده
- 💡 مطالعه‌ی ایده‌ها و خلاصه‌ی هر کتاب در نمای Reader
- 🔖 نشان‌کردن کتاب‌ها و نگهداری آن‌ها در کتابخانه‌ی شخصی
- 📈 ثبت پیشرفت مطالعه، ادامه از همان‌جا و فهرست تمام‌شده‌ها
- 🖍️ هایلایت متن و مرور هایلایت‌ها
- 🎧 پخش صوت با تنظیم سرعت و رفتن خودکار به ایدهٔ بعدی
- 🎁 کتاب رایگان هر روز، بدون نیاز به ثبت‌نام
- 🎯 پیشنهاد بر اساس علاقه‌مندی‌ها و موضوع‌های دنبال‌شده
- ⭐ امتیازدهی به کتاب‌ها
- 📲 نصب روی گوشی و مطالعهٔ آفلاین
- 📱 اپ نیتیو آی‌فون و آی‌پد در پوشهٔ [`ios`](ios/README.md)
- 🌙 تایمر خواب و پلیری که بین صفحه‌ها قطع نمی‌شود
- 👤 ثبت‌نام، ورود، تنظیمات حساب و بازیابی رمز با ایمیل
- ✍️ مدیریت کتاب‌ها، نویسندگان، دسته‌بندی‌ها، ایده‌ها، صوت‌ها، مجموعه‌ها و موضوع‌ها
- 🗂️ ذخیره‌سازی کاور و صوت روی هر سرویس سازگار با S3
- 🛡️ محافظت CSRF، کنترل دسترسی ادمین و اعتبارسنجی آپلودها
- 🇮🇷 رابط فارسی و راست‌به‌چپ

## فناوری‌ها

| بخش | ابزارها |
| --- | --- |
| Backend | Python، Flask، SQLAlchemy |
| Database | PostgreSQL، Alembic / Flask-Migrate |
| Frontend | Jinja2، Tailwind CSS، JavaScript |
| Authentication | Flask-Login |
| Object storage | SeaweedFS یا هر سرویس سازگار با S3 |
| Tests | Pytest |

## راه‌اندازی سریع در Windows

### پیش‌نیازها

- Python 3.11
- PostgreSQL 15 یا جدیدتر
- Node.js 18 یا جدیدتر؛ فقط برای بازسازی فایل‌های CSS

### ۱. ساخت محیط مجازی

```powershell
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### ۲. نصب وابستگی‌ها

```powershell
python -m pip install -r requirements.txt
npm install
```

### ۳. تنظیم متغیرهای محیطی

فایل نمونه را کپی کنید و مقادیر آن را با اطلاعات محیط خودتان جایگزین کنید:

```powershell
Copy-Item .env.example .env
```

برای اجرای سریع در همان پنجره‌ی PowerShell، حداقل این مقادیر را تنظیم کنید:

```powershell
$env:SECRET_KEY = "یک-رشته-تصادفی-و-طولانی"
$env:DATABASE_URL = "postgresql://USER:PASSWORD@127.0.0.1:5432/blinkist"
```

> اگر رمز دیتابیس دارای `@`، `#`، `%` یا `:` است، آن را URL-encode کنید. هیچ رمز یا کلید واقعی را در Git ثبت نکنید.

### ۴. آماده‌سازی دیتابیس

ابتدا دیتابیس خالی `blinkist` را بسازید. ساختار دیتابیس فقط از migrationها ایجاد می‌شود و دادهٔ نمونه اختیاری است:

```powershell
python -m flask --app app db upgrade
python -m seeds.seed
```

سپس ادمین را بسازید. اگر حساب از قبل باشد فقط دسترسی می‌گیرد:

```powershell
python -m flask --app app make-admin you@example.com
```

برای گرفتن دسترسی، `revoke-admin` را به همین شکل اجرا کنید.

فایل `public.sql` صرفاً snapshot قدیمی محتواست و دیگر برای ساخت یا ارتقای schema استفاده نمی‌شود.

### ۵. اجرای برنامه

```powershell
python app.py
```

حالا مرورگر را روی [http://127.0.0.1:5000](http://127.0.0.1:5000) باز کنید. 🎉

## اشتراک پولی

قفل اشتراک به‌صورت پیش‌فرض خاموش است و همهٔ اعضا همه‌چیز را می‌خوانند.

1. در پنل مدیریت، بخش «اشتراک‌ها»، طرح‌ها و قیمت‌ها (به تومان) را بسازید.
2. با `SUBSCRIPTION_REQUIRED=true` قفل را روشن کنید. کتاب رایگان روز برای همه باز می‌ماند.
3. با `PAYMENT_GATEWAY` درگاه را انتخاب کنید. تا وقتی خالی است، ادمین می‌تواند اشتراک را دستی بدهد.

کد تخفیف را در همان بخش «اشتراک‌ها» بسازید. برای دورهٔ آزمایشی، `TRIAL_DAYS` را مثلاً `7` بگذارید. دستور `flask daily` یادآوری پایان اشتراک را می‌فرستد و در Docker هر روز خودکار اجرا می‌شود.

برای آزمایش کل مسیر خرید بدون پول، در محیط `development` مقدار `PAYMENT_GATEWAY=test` را بگذارید. این درگاه در محیط `production` اجرا نمی‌شود.

برای افزودن درگاه واقعی، در `services/payments.py` یک کلاس از `Gateway` با دو متد `start` و `verify` بسازید و آن را به `GATEWAYS` اضافه کنید.

## انتشار روی سرور

یک سرور لینوکس با Docker لازم است و دو رکورد DNS که به آن اشاره کنند: `example.com` و `files.example.com`. درگاه‌های ۸۰ و ۴۴۳ باید باز باشند.

```bash
cp .env.example .env
# در .env حتماً پر کنید: DOMAIN، SECRET_KEY، DB_PASSWORD، MINIO_ACCESS_KEY، MINIO_SECRET_KEY
docker compose up --detach --build
docker compose exec web flask make-admin you@example.com
```

گواهی HTTPS خودکار گرفته می‌شود و migrationها در هر بار بالا آمدن اجرا می‌شوند. برای نسخهٔ تازه، `git pull` و دوباره همان `docker compose up` را اجرا کنید.

**ایمیل:** تا `MAIL_SERVER` تنظیم نشده، تأیید ایمیل، بازیابی رمز و یادآوری اشتراک خاموش‌اند.

**پشتیبان:** هر روز از دیتابیس و فایل‌ها در پوشهٔ `backups` نسخه گرفته می‌شود و نسخه‌های دیتابیس ۱۴ روز می‌مانند. این پوشه روی همان سرور است؛ حتماً آن را به جای دیگری هم کپی کنید. کاورها و صوت‌ها هم به‌شکل فایل معمولی در `backups/media` هستند.

```bash
docker compose exec backup /bin/sh /backup.sh now
# بازگرداندن: داده‌های فعلی دیتابیس با نسخهٔ پشتیبان جایگزین می‌شوند
docker compose stop web daily
docker compose exec backup /bin/sh /restore.sh /backups/db/NAME.dump
docker compose up --detach
# بازگرداندن کاورها و صوت‌ها، فقط اگر فضای ذخیره‌سازی از دست رفته باشد
docker compose exec daily flask restore-media /backups/media
```

فایل‌ها روی SeaweedFS نگه داشته می‌شوند. نام تنظیمات `MINIO_` مانده است، چون برنامه با هر سرویس سازگار با S3 کار می‌کند.

## ورود گروهی کتاب

در پنل مدیریت، «ورود گروهی»، قالب اکسل را بگیرید، پر کنید و اول «بررسی» را بزنید. اگر حتی یک ردیف ایراد داشته باشد، چیزی ذخیره نمی‌شود.

## قوانین و حریم خصوصی

پیش‌نویس هر دو صفحه در داشبورد مدیریت است. تا جاهای خالی `[[ ]]` پر و متن منتشر نشود، کاربران آن را نمی‌بینند.

## توسعه و تست

برای بازسازی خودکار Tailwind هنگام ویرایش قالب‌ها:

```powershell
npm run watch-css
```

برای ساخت نسخهٔ نهایی CSS، `npm run build-css` را اجرا کنید.

برای اجرای تست‌ها:

```powershell
python -m pytest -v
```


## ساختار پروژه

```text
blinkist/
├── app.py              # نقطه‌ی ورود برنامه
├── config.py           # تنظیمات و اتصال سرویس‌ها
├── controllers/        # منطق درخواست‌ها
├── models/             # مدل‌های دیتابیس
├── services/           # منطق اصلی برنامه
├── routes/             # مسیرها و Blueprintها
├── templates/          # رابط کاربری Jinja2
├── static/             # CSS، JavaScript، فونت و تصاویر
├── migrations/         # نسخه‌بندی ساختار دیتابیس
└── tests/              # تست‌های خودکار
```

## نکات امنیتی

- فایل `.env`، رمز دیتابیس و کلیدهای ذخیره‌سازی را commit نکنید.
- دسترسی پنل مدیریت فقط با دستور `make-admin` داده می‌شود. متغیر `ADMIN_EMAILS` دیگر اثری ندارد.
- وقتی سایت روی HTTPS است، `COOKIE_SECURE=true` بگذارید.
- بازیابی رمز تا وقتی `MAIL_SERVER` تنظیم نشده خاموش است.
- برای محیط production از یک WSGI server مناسب استفاده کنید؛ سرور داخلی Flask فقط برای توسعه است.
- هر کلیدی که قبلاً وارد تاریخچه‌ی Git شده باید تعویض شود؛ حذف آن از فایل فعلی کافی نیست.

## مشارکت

پیشنهادها و بهبودها خوش‌آمدند. برای تغییرات بزرگ، ابتدا یک Issue باز کنید و هدف تغییر را توضیح دهید؛ سپس یک branch مجزا بسازید و Pull Request بفرستید.

---

<div align="center">
  ساخته‌شده برای دوست‌داران کتاب و یادگیری 📖
</div>
