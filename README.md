[![Tests](https://github.com/dalyas2/compus-event/actions/workflows/tests.yml/badge.svg)](https://github.com/dalyas2/compus-event/actions/workflows/tests.yml)

# Campus Events

سامانه‌ای برای انتشار رویدادهای دانشگاه، ثبت‌نام دانشجویان و مدیریت ظرفیت و فهرست انتظار. دسترسی‌ها بر اساس نقش‌های Student، Organizer و Admin کنترل می‌شوند.

## امکانات

دسترسی به فهرست و جزئیات رویدادها برای کاربران واردشده فراهم است. امکانات اختصاصی هر نقش:

- **Student:** جست‌وجو و فیلتر رویدادهای آینده، مشاهده وضعیت ثبت‌نام و جایگاه فهرست انتظار، ثبت‌نام و لغو ثبت‌نام، و مشاهده رویدادهای خود.
- **Organizer:** ایجاد رویداد، ویرایش یا لغو رویدادهای متعلق به خود، مشاهده رویدادهای خود و تعداد شرکت‌کنندگان، و مشاهده فهرست شرکت‌کنندگان و انتظار.
- **Admin:** مدیریت کاربران از طریق Django Admin و اعطای نقش Organizer به کاربران Student.

## فناوری‌ها

| بخش | فناوری |
|---|---|
| Backend | Python 3.11+ و Django 5.2.20 |
| پایگاه داده | SQLite به‌صورت پیش‌فرض؛ PostgreSQL با `psycopg[binary]` و `dj-database-url` |
| رابط کاربری | قالب‌های Django و Bootstrap 5.3.3 از CDN |
| تست | Django `TestCase` و `TransactionTestCase` |
| CI | GitHub Actions؛ Python 3.12 و PostgreSQL 16 |
| استقرار | Gunicorn و WhiteNoise؛ تنظیمات پایگاه داده از متغیرهای محیطی |

## معماری

پروژه از الگوی Django MTV و لایه خدمات استفاده می‌کند. مدل‌ها ساختار داده و محدودیت‌های پایگاه داده را تعریف می‌کنند. قواعد کسب‌وکار در `events/services/` و `accounts/services.py` قرار دارند. Viewها درخواست را دریافت می‌کنند، دسترسی را بررسی می‌کنند و سرویس‌ها را فراخوانی می‌کنند. Formها ورودی را اعتبارسنجی می‌کنند و Templateها فقط داده‌های آماده‌شده را نمایش می‌دهند.

ساختار اصلی پروژه:

```text
.
├── .github/
│   └── workflows/
│       └── tests.yml
├── accounts/
│   ├── migrations/
│   ├── tests/
│   │   ├── test_admin.py
│   │   └── test_authentication.py
│   ├── admin.py
│   ├── admin_site.py
│   ├── apps.py
│   ├── forms.py
│   ├── models.py
│   ├── services.py
│   ├── urls.py
│   └── views.py
├── campus_events/
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── events/
│   ├── management/
│   │   └── commands/
│   │       └── seed_demo.py
│   ├── migrations/
│   ├── services/
│   │   ├── event_service.py
│   │   ├── exceptions.py
│   │   ├── queries.py
│   │   └── registration_service.py
│   ├── tests/
│   │   ├── test_event_service.py
│   │   ├── test_registration_concurrency.py
│   │   ├── test_registration_service.py
│   │   ├── test_seed_demo.py
│   │   └── test_views.py
│   ├── admin.py
│   ├── forms.py
│   ├── models.py
│   ├── permissions.py
│   ├── urls.py
│   └── views.py
├── templates/
│   ├── accounts/
│   │   ├── login.html
│   │   └── signup.html
│   ├── events/
│   └── base.html
├── .env.example
├── .gitignore
├── AGENTS.md
├── manage.py
└── requirements.txt
```

## قواعد کسب‌وکار R1 تا R7

| قاعده | توضیح | تابع پیاده‌ساز | تست پوشش‌دهنده |
|---|---|---|---|
| R1 | تعداد ثبت‌نام‌های تأییدشده از ظرفیت رویداد بیشتر نمی‌شود. | `events/services/registration_service.py` — `register_for_event` | `test_r1_confirmed_never_exceeds_capacity`؛ `test_concurrent_registrations_respect_event_capacity` |
| R2 | در رویداد پر، ثبت‌نام جدید به انتهای فهرست انتظار می‌رود؛ جایگاه بر اساس زمان ثبت و سپس شناسه است. | `events/services/registration_service.py` — `register_for_event`, `get_registration_state` | `test_r2_full_event_puts_new_registration_at_end_of_waitlist`؛ `test_get_registration_state_returns_waitlist_position` |
| R3 | با لغو ثبت‌نام تأییدشده، نخستین فرد فهرست انتظار تأیید می‌شود. افزایش ظرفیت نیز افراد منتظر را ارتقا می‌دهد. | `events/services/registration_service.py` — `cancel_registration`, `promote_from_waitlist`؛ `events/services/event_service.py` — `update_event` | `test_r3_cancel_confirmed_promotes_first_waitlisted`؛ `test_r3_cancelling_waitlisted_does_not_promote_anyone`؛ `test_increasing_capacity_promotes_waitlisted_users` |
| R4 | هر دانشجو برای هر رویداد فقط یک ثبت‌نام دارد؛ محدودیت یکتایی در پایگاه داده نیز اعمال شده است. | `events/services/registration_service.py` — `register_for_event`؛ `events/models.py` — `Registration.Meta.constraints` | `test_r4_duplicate_registration_rejected`؛ `test_student_duplicate_registration_shows_error_without_duplicate_row` |
| R5 | ثبت‌نام و لغو ثبت‌نام پس از شروع رویداد رد می‌شوند. | `events/services/registration_service.py` — `register_for_event`, `cancel_registration` | `test_r5_cannot_register_or_cancel_after_start` |
| R6 | ظرفیت رویداد را نمی‌توان از تعداد ثبت‌نام‌های تأییدشده کمتر کرد. | `events/services/event_service.py` — `update_event` | `test_r6_cannot_reduce_capacity_below_confirmed`؛ `test_reducing_capacity_below_confirmed_shows_error_without_saving` |
| R7 | رویداد لغوشده در فهرست عمومی نیست؛ ثبت‌نام دانشجویان برای نمایش وضعیت لغو باقی می‌ماند. | `events/services/event_service.py` — `cancel_event`؛ `events/services/queries.py` — `list_upcoming_events`, `get_student_registrations`؛ `events/services/registration_service.py` — `get_registration_state` | `test_r7_cancelled_event_hidden_from_list_but_in_student_registrations_as_cancelled`؛ `test_cancelling_event_hides_it_but_keeps_student_registration_cancelled` |

## کنترل دسترسی

همه بررسی‌های دسترسی در سمت سرور انجام می‌شوند. کاربران ناشناس برای صفحه‌های نیازمند ورود به Login هدایت می‌شوند و نقش نامجاز برای Viewهای محدودشده پاسخ 403 می‌گیرد.

| نقش | دسترسی‌های اختصاصی |
|---|---|
| Student | مشاهده فهرست و جزئیات رویدادها؛ ثبت‌نام، لغو ثبت‌نام و مشاهده ثبت‌نام‌های خود |
| Organizer | ایجاد رویداد؛ ویرایش و لغو رویدادهای متعلق به خود؛ مشاهده رویدادها و شرکت‌کنندگان همان رویدادها |
| Admin | ورود به `/admin/`، مدیریت کاربران و اعطای نقش Organizer |

`event_list` و `event_detail` برای هر کاربر واردشده در دسترس‌اند. صفحه `my_events` و عملیات ثبت‌نام فقط برای نقش‌های مشخص‌شده در `events/views.py` فعال‌اند. Admin سفارشی علاوه بر کنترل Django، نقش ADMIN را نیز بررسی می‌کند.

## هم‌زمانی

ثبت‌نام و لغو ثبت‌نام در `transaction.atomic()` اجرا می‌شوند و پیش از شمارش ظرفیت، ردیف رویداد را با `select_for_update()` قفل می‌کنند. ارتقای افراد فهرست انتظار نیز در تراکنش مربوط به همان رویداد انجام می‌شود. این ترتیب از عبور ثبت‌نام‌های هم‌زمان از ظرفیت جلوگیری می‌کند. تست هم‌زمانی در `events/tests/test_registration_concurrency.py` فقط روی PostgreSQL اجرا می‌شود.

## نصب و اجرای محلی (Windows PowerShell)

از PowerShell در مسیری که مخزن را می‌خواهید:

```powershell
git clone https://github.com/dalyas2/compus-event.git
cd compus-event
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

مقدار نمونه `SECRET_KEY` را در `.env` با یک کلید مناسب محیط محلی جایگزین کنید. برای تولید مقدار تصادفی می‌توانید اجرا کنید و خروجی را در `.env` قرار دهید:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

سپس پایگاه داده را آماده و داده‌های آزمایشی را بسازید:

```powershell
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

صفحه رویدادها در `http://127.0.0.1:8000/events/` و Django Admin در `http://127.0.0.1:8000/admin/` قرار دارد. مسیر `/` در حال حاضر به `/admin/` هدایت می‌شود. اگر فعال‌سازی محیط مجازی در PowerShell مسدود بود، به‌جای `python` از مسیر مستقیم زیر استفاده کنید:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

## متغیرهای محیطی

تنظیمات ابتدا `.env.local` و سپس `.env` را می‌خواند؛ متغیرهای از قبل تنظیم‌شده در محیط سیستم اولویت دارند. فایل `.env.example` فقط مقادیر نمونه دارد.

| نام | کاربرد | نمونه placeholder | الزام |
|---|---|---|---|
| `SECRET_KEY` | کلید امضای Django | `<generated-secret>` | در حالت `DEBUG=False` الزامی است؛ در حالت توسعه، اگر خالی باشد مقدار محلی پیش‌فرض استفاده می‌شود. |
| `DEBUG` | فعال یا غیرفعال‌کردن حالت اشکال‌زدایی | `False` | اختیاری؛ پیش‌فرض `False` است. |
| `ALLOWED_HOSTS` | فهرست نام میزبان‌های مجاز، جداشده با کاما | `<render-host>` | اختیاری در محلی؛ مقدار پیش‌فرض شامل `localhost` و آدرس‌های loopback است. برای استقرار باید تنظیم شود. |
| `DATABASE_URL` | نشانی اتصال پایگاه داده؛ در صورت نبودن، SQLite استفاده می‌شود | `<NEON_CONNECTION_STRING>` یا مقدار خالی برای SQLite | اختیاری در توسعه؛ برای پایگاه داده پایدار در استقرار تنظیم شود. |
| `CSRF_TRUSTED_ORIGINS` | مبدأهای مورد اعتماد CSRF، جداشده با کاما | `https://<render-host>` | اختیاری؛ پیش‌فرض خالی است. |
| `TIME_ZONE` | منطقه زمانی Django | `UTC` | اختیاری؛ پیش‌فرض `UTC` است. |

## اجرای تست‌ها

فرمان کامل مجموعه تست:

```powershell
python manage.py test
```

تست‌ها قواعد سرویس‌ها، دسترسی‌ها، فرم‌ها و Viewها، احراز هویت، داده‌های seed و هم‌زمانی ثبت‌نام را پوشش می‌دهند. تست هم‌زمانی به قفل ردیف PostgreSQL نیاز دارد و روی SQLite رد می‌شود. گردش‌کار واقعی در `.github/workflows/tests.yml` روی هر `push` و `pull_request` اجرا می‌شود؛ از Python 3.12 و سرویس PostgreSQL 16 استفاده می‌کند.

## حساب‌های آزمایشی

فرمان `python manage.py seed_demo` این حساب‌ها را تعریف می‌کند. رمز مشترک زیر فقط برای داده‌های آزمایشی است؛ آن را برای حساب واقعی یا استقرار عمومی استفاده نکنید.

| نقش | نام کاربری | رمز آزمایشی |
|---|---|---|
| Student | `student_demo` | `demo12345` |
| Student | `student2_demo` | `demo12345` |
| Organizer | `organizer_demo` | `demo12345` |
| Admin | `admin_demo` | `demo12345` |

## استقرار (Render + Neon)

مخزن تنظیم اختصاصی Render ندارد؛ موارد زیر فرمان‌های مناسب برای ساختار فعلی Django هستند:

1. در Neon یک پایگاه داده PostgreSQL و شاخه موردنظر بسازید. از بخش اتصال پروژه، نشانی اتصال pooled را بردارید و فقط در متغیر `DATABASE_URL` سرویس Render قرار دهید. نشانی اتصال را در مخزن یا README ذخیره نکنید.
2. یک Web Service در Render برای مخزن ایجاد کنید. مقدار `ALLOWED_HOSTS` را با نام میزبان واقعی سرویس و `CSRF_TRUSTED_ORIGINS` را با مبدأ HTTPS واقعی آن تنظیم کنید.
3. فرمان ساخت را در Render روی این مقدار قرار دهید:

   ```sh
   pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate --noinput && python manage.py seed_demo
   ```

4. فرمان شروع سرویس:

   ```sh
   gunicorn campus_events.wsgi:application
   ```

5. این متغیرها را در تنظیمات محیطی Render وارد کنید: `SECRET_KEY`، `DEBUG=False`، `ALLOWED_HOSTS`، `DATABASE_URL`، `CSRF_TRUSTED_ORIGINS` و `TIME_ZONE=UTC`.
6. اگر به داده نمونه در محیط آزمایشی نیاز دارید، پس از استقرار از Render Shell اجرا کنید:

   ```sh
   python manage.py seed_demo
   ```

   این فرمان حساب‌های آزمایشی و رمزهای آن‌ها را می‌سازد یا بازنشانی می‌کند؛ آن را روی داده‌های واقعی اجرا نکنید. اگر `DATABASE_URL` تنظیم نشود، برنامه به SQLite برمی‌گردد؛ برای استقرار پایدار، اتصال Neon را تنظیم کنید.
7. سرویس رایگان Render ممکن است پس از بی‌فعالیتی به خواب برود؛ در این حالت بارگذاری نخست می‌تواند کندتر باشد.

نشانی زنده: [TODO: live URL]

## استفاده از هوش مصنوعی

- ابزارهای هوش مصنوعی استفاده‌شده: GitHub Copilot (حالت Agent در VS Code) برای تولید و تغییر کد؛ Claude (در گفت‌وگو) برای برنامه‌ریزی مراحل، نوشتن پیش‌نویس `AGENTS.md` و پرامپت‌ها، و بازبینی کد تولیدشده.
- بخش‌های تولیدشده یا اصلاح‌شده با هوش مصنوعی: بخش عمده‌ی کد برنامه (مدل‌ها، سرویس‌ها، ویوها، قالب‌ها و تست‌ها) توسط Copilot تولید شد. بعد از بازبینی، این اشکال‌ها پیدا و اصلاح شدند: [dj_database_url import نشده بود و DEBUG از .env خوانده نمی‌شد

* sslmode=require اجباری بود و CI را قرمز می‌کرد
* AGENTS.md در پوشه‌ی events/ بود و باید در ریشه می‌بود
* نوار بالا لینک My Events و Create event نداشت
* آدرس ناموجود به‌جای 404 خطای 500 می‌داد].

## نکات و محدودیت‌ها

- نقش هر حساب یک فیلد تکی و الزامی است؛ کاربر هنگام ثبت‌نام نمی‌تواند نقش خود را انتخاب کند.
- دانشجویانی که هنگام ثبت‌نام درخواست دسترسی Organizer را فعال کنند، به‌عنوان Student باقی می‌مانند و درخواست آنان تا اعطای نقش توسط Admin در پنل Django Admin ثبت می‌شود.
- افزایش ظرفیت رویداد می‌تواند افراد فهرست انتظار را به‌صورت خودکار تأیید کند.
- با لغو رویداد، ثبت‌نام‌های دانشجویان حذف نمی‌شوند و در `My Events` با وضعیت لغو نمایش داده می‌شوند.
- رویدادهای شروع‌شده امکان ثبت‌نام یا لغو ثبت‌نام جدید ندارند.
- اجرای `seed_demo` رمز حساب‌های آزمایشی را دوباره تنظیم می‌کند؛ این فرمان برای داده‌های نمایشی است.
- فایل `PROMPTS.md`، پیکربندی Render و نشانی عمومی سرویس در مخزن فعلی وجود ندارند یا قابل تأیید نیستند.

## موارد نیازمند تکمیل و اطلاعات تأییدنشده

### TODOها

- نشانی زنده سرویس: `[TODO: live URL]`
- وضعیت `PROMPTS.md`: `[TODO: وضعیت PROMPTS.md را مشخص کنید و در صورت نیاز آن را اضافه کنید.]`
- ابزارهای هوش مصنوعی: `[TODO: ابزارهای استفاده‌شده را خودتان دقیق تکمیل کنید.]`
- بخش‌های تولید یا اصلاح‌شده با هوش مصنوعی: `[TODO: بخش‌های مربوط را خودتان دقیق تکمیل کنید.]`

### مواردی که از کد قابل تأیید نیستند

- وجود یا وضعیت یک سرویس فعال Render و نشانی زنده آن؛ مخزن فایل پیکربندی Render ندارد.
- اتصال واقعی محیط استقرار به Neon؛ کد فقط متغیر `DATABASE_URL` را می‌خواند و مقدار محرمانه اتصال در این مستند درج نشده است.
- ابزارهای دقیق هوش مصنوعی استفاده‌شده و سهم آن‌ها در تولید یا اصلاح کد؛ این اطلاعات از فایل‌های پروژه قابل استنتاج نیستند.
- محتوای promptهای قبلی؛ فایل `PROMPTS.md` در مخزن فعلی وجود ندارد.
