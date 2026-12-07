# Iranian Payment Gateway Sandbox (IPGS)

**شبیه‌ساز درگاه پرداخت ایران**

**An independent, local sandbox for Iranian-style payment integrations.**\
**شبیه‌ساز مستقل و محلی برای توسعه و تست اتصال به درگاه‌های پرداخت ایرانی.**

Python 3.11+ · FastAPI · SQLite · Persian RTL · REST API · v2.0

[MIT License](LICENSE)

[Source](https://github.com/MrAmiram/iranian-payment-gateway-sandbox) · [Tests](https://github.com/MrAmiram/iranian-payment-gateway-sandbox/actions/workflows/tests.yml) · [Issues](https://github.com/MrAmiram/iranian-payment-gateway-sandbox/issues)

[فارسی](#فارسی) · [English](#english) · [API reference / مرجع API](docs/API.md) · [Merchant example / فروشگاه نمونه](examples/merchant_app.py)

![IPGS developer workspace / میز کار توسعه‌دهنده](docs/screenshots/dashboard.jpg)

> **Sandbox only. No real money, bank connection, settlement, or real card information.**\
> **فقط برای آزمایش؛ بدون جابه‌جایی پول، اتصال بانکی، تسویه یا دریافت اطلاعات کارت واقعی.**

## فارسی

### IPGS چه کاری انجام می‌دهد؟

IPGS روند «درخواست پرداخت ← ورود به درگاه ← بازگشت به فروشگاه ← تأیید سمت سرور» را روی سیستم خودت شبیه‌سازی می‌کند. می‌توانی بدون حساب درگاه واقعی، اتصال پروژه، موفقیت، انصراف، رد بانکی، انقضا، خطاهای شبکه و بازگشت وجه را تست کنی.

هر پذیرنده مرچنت‌کد و کلید API مستقل دارد. پروژه از طریق HTTP به IPGS وصل می‌شود و هیچ دیتابیس یا مدلی با فروشگاهت به اشتراک نمی‌گذارد. بک‌اند را با هر زبانی که HTTP و JSON دارد می‌توانی بنویسی.

این پروژه API اختصاصی خودش را دارد و جایگزین مستقیم API زرین‌پال، زیبال یا PSP مشخصی نیست. برای انتشار، آداپتور درگاه واقعی را مطابق مستندات همان ارائه‌دهنده پیاده کن. جزئیات مهاجرت در ادامه آمده است.

### امکانات

- ساخت پذیرنده با UUID، کلید تصادفی، ذخیره هش کلید، چرخش کلید و غیرفعال‌سازی پذیرنده.
- درخواست، تأیید، استعلام، فهرست تراکنش‌ها و بازگشت کامل وجه با API.
- درخواست تکرارپذیر با `Idempotency-Key`، تأیید مجدد با کد `101` و جلوگیری از تغییر نتیجه نهایی پرداخت.
- پشتیبانی از مبلغ صحیح در `toman` و `rial`، بدون تبدیل خودکار واحد پول.
- صفحه پرداخت فارسی، راست‌به‌چپ، سازگار با موبایل، فونت Vazirmatn محلی و زمان انقضا.
- پنل مرورگری برای ساخت پذیرنده، تست پرداخت، دیدن پاسخ JSON و تراکنش‌های اخیر.
- سناریوهای خطا و مغایرت برای آزمایش رفتار بک‌اند در شرایط غیرعادی.
- دیتابیس مستقل SQLite، راه‌اندازی با Python یا Docker، تست‌های خودکار و GitHub Actions.

### راه‌اندازی سریع

Python 3.11 یا بالاتر لازم است. پس از دانلود یا clone پروژه، ترمینال را در پوشه پروژه باز کن:

```bash
git clone https://github.com/MrAmiram/iranian-payment-gateway-sandbox.git
cd iranian-payment-gateway-sandbox
```

```bash
python -m venv .venv
```

فعال‌سازی محیط در PowerShell ویندوز:

```powershell
.\.venv\Scripts\Activate.ps1
```

در Linux / macOS:

```bash
source .venv/bin/activate
```

سپس:

```bash
python -m pip install -e ".[test]"
python -m ipgs.cli init
python -m uvicorn ipgs.main:app --host 127.0.0.1 --port 8200
```

دستور `init` فایل خصوصی `.env` را با دو کلید تصادفی و مستقل می‌سازد. اگر این فایل موجود باشد، آن را بازنویسی نمی‌کند. در نسخه‌ای که از قبل `.env` دارد، تنظیمات همان فایل استفاده می‌شود؛ برای اصلاح دستی از `.env.example` کمک بگیر. کلیدهای نمونه عمداً قابل اجرا نیستند.

- آزمایشگاه: <http://localhost:8200>
- مستندات تعاملی و دکمه Authorize: <http://localhost:8200/docs>
- OpenAPI: <http://localhost:8200/openapi.json>
- سلامت سرویس و اتصال دیتابیس: <http://localhost:8200/health>

برای شروع، در پنل «ساخت پذیرنده»، مقدار `ADMIN_API_KEY` فایل `.env`، نام فروشگاه و آدرس بازگشت پروژه‌ات را وارد کن. مرچنت‌کد و کلید تازه را ذخیره کن؛ کلید فقط یک بار نمایش داده می‌شود. «استفاده در تست پرداخت» را بزن، لینک بساز و وارد درگاه شو. پس از انتخاب نتیجه، به تب پنل برگرد و «تأیید» یا «استعلام» را بزن.

پذیرنده اولیه با `MERCHANT_ID` و `MERCHANT_API_KEY` فایل `.env` نیز قابل استفاده است؛ این پذیرنده در فهرست پذیرنده‌های دیتابیس نمایش داده نمی‌شود و از همان فایل مدیریت می‌شود.

### اتصال پروژه با API

#### دریافت مرچنت‌کد و کلید اتصال

1. پس از اجرای IPGS، <http://localhost:8200> را باز کن و وارد تب **«ساخت پذیرنده»** شو.
2. مقدار `ADMIN_API_KEY` را از فایل `.env` خودِ شبیه‌ساز بردار و در فیلد کلید مدیر وارد کن. این کلید فقط برای مدیریت IPGS است و نباید به پروژه مشتری داده شود.
3. نام پروژه یا فروشگاه و آدرس callback آن را وارد کن؛ مثلاً `http://localhost:3000/callback`. برای چند آدرس، هر کدام را در یک خط بنویس.
4. **«ساخت پذیرنده و دریافت کلید»** را بزن. IPGS خودش یک `merchant_id` و یک `api_key` اختصاصی تولید می‌کند؛ نیازی نیست آن‌ها را دستی بسازی.
5. هر دو مقدار را ذخیره کن. **کلید API فقط یک بار نمایش داده می‌شود.** اگر آن را از دست دادی، از API چرخش کلید استفاده کن؛ کلید قبلی باطل می‌شود.
6. برای امتحان سریع در همین پنل، **«استفاده در تست پرداخت»** را بزن. برای اتصال پروژه خودت، اطلاعات را در تنظیمات بک‌اند آن قرار بده.

آدرس API برای پذیرنده‌ها مشترک است؛ چیزی که برای هر پذیرنده تولید می‌شود مرچنت‌کد و کلید API است. مثال تنظیمات در **پروژه متصل‌شونده**:

```dotenv
IPGS_BASE_URL=http://localhost:8200
IPGS_MERCHANT_ID=your-issued-merchant-id
IPGS_API_KEY=your-issued-api-key
```

این نام متغیرها پیشنهادی‌اند؛ کد اتصال بک‌اند پروژه‌ات باید آن‌ها را بخواند. آن‌ها را جایگزین تنظیمات مدیریتی خود IPGS نکن. نمونه فروشگاه آماده این مخزن از متغیرهای `DEMO_MERCHANT_ID`، `DEMO_API_KEY` و در صورت نیاز `DEMO_GATEWAY_URL` استفاده می‌کند که در بخش بعد توضیح داده شده‌اند.

در درخواست API، مقدار `IPGS_MERCHANT_ID` را در فیلد JSON به نام `merchant_id` و مقدار `IPGS_API_KEY` را در هدر `X-API-Key` بفرست. درخواست ساخت پرداخت به `IPGS_BASE_URL` به‌علاوه مسیر `/api/v1/payment/request` ارسال می‌شود. کلید پذیرنده را در فرانت‌اند یا callback قرار نده.

#### روند اتصال و تأیید پرداخت

۱. در بک‌اند، `merchant_id`، کلید API و آدرس سرویس IPGS را در تنظیمات محیط نگه دار.\
۲. `POST /api/v1/payment/request` را با مبلغ و مشخصات سفارش سمت سرور ارسال کن.\
۳. مرورگر مشتری را به `payment_url` پاسخ هدایت کن.\
۴. در callback، `Authority` را با تلاش پرداخت ذخیره‌شده تطبیق بده.\
۵. از بک‌اند `POST /api/v1/payment/verify` را با **مبلغ و واحد پول ذخیره‌شده سفارش** فراخوانی کن.\
۶. پس از کنترل پاسخ و شناسه‌ها، سفارش را فقط یک بار تحویل بده.

**`Status=OK` در callback مدرک پرداخت نیست.** کنترل `is_paid`، کد `100/101`، مبلغ، واحد پول، پذیرنده، سفارش، authority، مرجع، `provider` و `mode` در سمت سرور لازم است. سناریوهای مغایرت عمداً پاسخ نامعتبر می‌سازند تا همین کنترل‌ها را تست کنی.

مثال‌های قابل کپی با cURL، احراز هویت، ورودی‌ها، کدهای پاسخ و سناریوها در [مرجع دوزبانه API](docs/API.md) آمده‌اند. در PowerShell برای اجرای مثال‌های Bash از Git Bash/WSL استفاده کن، یا در `/docs` دکمه Try it out را بزن.

### فروشگاه نمونه قابل اجرا

[examples/merchant_app.py](examples/merchant_app.py) یک بک‌اند مستقل است: قیمت را از سرور می‌خواند، سفارش را در SQLite خودش ذخیره می‌کند، از طریق HTTP درخواست می‌فرستد و callback را با verify بررسی می‌کند. بازخوانی callback باعث تحویل دوباره سفارش نمی‌شود.

در پنل یک پذیرنده با callback برابر `http://localhost:3000/callback` بساز. در ترمینال دوم، با محیط مجازی فعال:

```powershell
$env:DEMO_MERCHANT_ID = "مرچنت‌کد دریافت‌شده"
$env:DEMO_API_KEY = "کلید API دریافت‌شده"
python -m uvicorn examples.merchant_app:app --host 127.0.0.1 --port 3000
```

برای Bash:

```bash
export DEMO_MERCHANT_ID='your-issued-merchant-id'
export DEMO_API_KEY='your-issued-api-key'
python -m uvicorn examples.merchant_app:app --host 127.0.0.1 --port 3000
```

سپس <http://localhost:3000> را باز کن. دیتابیس فروشگاه نمونه در `data/demo-shop.db` جدا از `data/ipgs.db` است. این مثال برای آموزش اتصال است؛ احراز هویت مشتری، مدیریت موجودی، پنل سفارش و زمان‌بندی بازیابی پرداخت‌های مبهم را برای محصول واقعی خودت اضافه کن.

### اجرای Docker

ابتدا `.env` را با `python -m ipgs.cli init` بساز، یا با دو کلید تصادفی معتبر به‌صورت دستی تنظیم کن. سپس:

```bash
docker compose up --build -d
docker compose logs -f ipgs
```

پورت پیش‌فرض فقط روی `127.0.0.1:8200` منتشر می‌شود. دیتابیس در volume نام‌دار `ipgs_data` باقی می‌ماند؛ `docker compose down` آن را حفظ می‌کند و افزودن `-v` داده‌ها را پاک می‌کند. فایل `.env` و دیتابیس در image کپی نمی‌شوند.

`BASE_URL` آدرسی است که **مرورگر مشتری** می‌بیند؛ آدرس ارتباط سرور به سرور در شبکه Docker می‌تواند متفاوت باشد. برای callback از داخل مرورگر، `localhost` به دستگاه خود مرورگر اشاره دارد. تفاوت `localhost` و `127.0.0.1` و همچنین پورت‌ها در allowlist مهم است.

### آماده شدن برای درگاه واقعی

منطق سفارش را از اتصال درگاه جدا نگه دار: `request_payment`، `verify_payment`، `inquiry` و در صورت پشتیبانی `refund`. هنگام انتشار:

1. آداپتور IPGS را با آداپتور ارائه‌دهنده واقعی و آدرس‌ها، کلیدها و قرارداد پاسخ همان درگاه جایگزین کن.
2. واحد پول را صریح مشخص کن؛ تومان و ریال را بدون کنترل تبدیل نکن.
3. callback واقعی را ثبت کن و پاسخ را با داده‌های ذخیره‌شده سفارش تطبیق بده.
4. سفارش را اتمیک و تنها یک بار تحویل بده؛ برای تایم‌اوت از استعلام یا تأیید مجدد طبق قرارداد ارائه‌دهنده استفاده کن.
5. در تنظیمات محصول واقعی، انتخاب `provider=ipgs` را ممنوع کن. خود IPGS هم در `APP_ENV=production/prod/live` یا `MODE` غیر از `test` اجرا نمی‌شود.

**تغییر آدرس و کلید به‌تنهایی برای اتصال به هر درگاه واقعی کافی نیست.** این شبیه‌ساز گواهی سازگاری بانکی یا جایگزین sandbox رسمی ارائه‌دهنده نیست.

### تنظیمات و محدودیت‌ها

جدول تنظیمات، قرارداد وضعیت‌ها، خطاها و نکات ارتقا در [docs/API.md](docs/API.md) قرار دارند. کلیدها را در Git، کد فرانت‌اند یا لینک callback نگذار. ورود کلید در پنل IPGS صرفاً برای ابزار توسعه محلی است؛ پنل کلیدها را در حافظه صفحه نگه می‌دارد و از localStorage/cookie استفاده نمی‌کند.

این سرویس برای محیط توسعه مورد اعتماد ساخته شده است. پرداخت عمومی آن عمداً با یک دکمه قابل شبیه‌سازی است. برای انتشار عمومی، زیرساخت جداگانه، کنترل دسترسی، TLS و محدودسازی درخواست لازم خواهد بود. بازگشت وجه فقط کامل است؛ پرداخت جزئی، webhook، تسویه، اتصال بانکی و سازگاری مستقیم با API یک PSP پیاده‌سازی نشده‌اند.

## English

### What is IPGS?

IPGS simulates the **request → redirect → callback → server verification** payment flow on your own machine. Test your merchant integration, successful and failed payments, cancellation, expiration, temporary failures and refunds before connecting to a real payment provider.

Each provisioned merchant receives an independent merchant code and API key. Your application communicates with IPGS over HTTP; it shares no database or application models. Any backend language with HTTP/JSON support can integrate.

IPGS has its own API. It is **not a drop-in emulator of a specific Iranian PSP or payment aggregator**. Moving to a real gateway requires a provider adapter that implements that provider's contract.

### Features

- Independent merchants, random API keys stored as hashes, key rotation and merchant deactivation.
- Payment request, verify, inquiry, recent transactions and full refund APIs.
- Request idempotency, repeated verification (`101`), atomic payment transitions and concurrent request tests.
- Explicit integer amounts in `toman` or `rial`, without implicit conversion.
- Responsive Persian RTL checkout, bundled Vazirmatn font, expiration timer and developer workspace.
- Deterministic fault scenarios, including corrupt receipts and a refund that succeeds before timing out.
- Standalone SQLite storage, Python/Docker startup, automated tests and GitHub Actions.

### Quick start

Requires Python 3.11+. From the project directory:

```bash
git clone https://github.com/MrAmiram/iranian-payment-gateway-sandbox.git
cd iranian-payment-gateway-sandbox
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m ipgs.cli init
python -m uvicorn ipgs.main:app --host 127.0.0.1 --port 8200
```

`init` generates a private `.env` with independent random secrets. It refuses to overwrite an existing file. Existing installations should retain their credentials and use `.env.example` as a configuration reference. Placeholder keys in that example are intentionally rejected.

Open the [workspace](http://localhost:8200), [interactive API docs](http://localhost:8200/docs), [OpenAPI JSON](http://localhost:8200/openapi.json), or [health endpoint](http://localhost:8200/health).

In the workspace's merchant tab, enter `ADMIN_API_KEY` from `.env`, a merchant name, and one callback URL per line. Save the issued merchant ID and API key immediately: the plaintext key is shown only once. Use the credentials in the payment tab, generate a payment link, choose an outcome at checkout, then return to the original tab to verify or inquire.

The bootstrap merchant (`MERCHANT_ID` / `MERCHANT_API_KEY` in `.env`) also works. It is managed through configuration and is not included in the database merchant listing.

### Integrate a backend

#### Get your merchant code and API key

1. Start IPGS, open <http://localhost:8200> and select **«ساخت پذیرنده»** (Create merchant).
2. Copy `ADMIN_API_KEY` from the simulator's private `.env` into the admin-key field. This key manages IPGS; do not give it to the integrating merchant application.
3. Enter the project/shop name and its callback, e.g. `http://localhost:3000/callback`. Enter additional callbacks on separate lines.
4. Click **«ساخت پذیرنده و دریافت کلید»** (Create merchant and get key). IPGS automatically generates a dedicated `merchant_id` and `api_key`.
5. Save both immediately. **The plaintext API key is shown only once.** If lost, use the key-rotation API; the previous key will be revoked.
6. Click **«استفاده در تست پرداخت»** (Use in payment test) for a quick workspace test, or put the issued credentials in your application's backend configuration.

The API base URL is shared; the merchant ID and API key are generated per merchant. Suggested configuration in the **integrating application**:

```dotenv
IPGS_BASE_URL=http://localhost:8200
IPGS_MERCHANT_ID=your-issued-merchant-id
IPGS_API_KEY=your-issued-api-key
```

These variable names are suggestions that your backend adapter must read; they do not replace IPGS's own admin/bootstrap configuration. The runnable example in this repository instead reads `DEMO_MERCHANT_ID`, `DEMO_API_KEY` and optionally `DEMO_GATEWAY_URL`, as described below.

Send the merchant ID in the JSON `merchant_id` field and the issued API key in the `X-API-Key` header. Initiate payments at `IPGS_BASE_URL` + `/api/v1/payment/request`. Keep the merchant key out of frontend code and callback URLs.

#### Payment and verification flow

1. Store the merchant ID, API key and gateway base URL in backend configuration.
2. Call `POST /api/v1/payment/request` using the amount and order identity from your server.
3. Redirect the customer to the returned `payment_url`.
4. Match the callback `Authority` to a stored payment attempt.
5. Call `POST /api/v1/payment/verify` from your backend, using the **stored** amount and currency.
6. Validate the response and fulfill the order exactly once.

**A callback containing `Status=OK` is never payment proof.** Check `is_paid`, code `100/101`, amount, currency, merchant, order, authority, reference, `provider` and `mode`. Corruption scenarios intentionally return invalid receipt fields so you can test these checks.

See the [bilingual API reference](docs/API.md) for complete cURL examples, authentication, request fields, status codes and fault scenarios. cURL snippets target Bash; on Windows use Git Bash/WSL or the interactive `/docs` interface.

### Run the example merchant

[examples/merchant_app.py](examples/merchant_app.py) is a separate FastAPI backend with trusted server-side pricing, its own persistent order database, HTTP-only gateway calls, strict receipt matching and atomic fulfillment. Replaying a callback does not fulfill the order again.

Create a merchant allowing `http://localhost:3000/callback`. In a second terminal with the virtual environment activated:

```bash
export DEMO_MERCHANT_ID='your-issued-merchant-id'
export DEMO_API_KEY='your-issued-api-key'
python -m uvicorn examples.merchant_app:app --host 127.0.0.1 --port 3000
```

PowerShell:

```powershell
$env:DEMO_MERCHANT_ID = "your-issued-merchant-id"
$env:DEMO_API_KEY = "your-issued-api-key"
python -m uvicorn examples.merchant_app:app --host 127.0.0.1 --port 3000
```

Open <http://localhost:3000>. The sample stores orders in `data/demo-shop.db`, separately from IPGS's `data/ipgs.db`. It is an integration example; add customer authentication, inventory management and recovery jobs for a production shop.

### Docker

Generate or configure `.env` first, then:

```bash
docker compose up --build -d
docker compose logs -f ipgs
```

The published port is bound to `127.0.0.1:8200`. SQLite persists in the named `ipgs_data` volume. `docker compose down` preserves it; `down -v` deletes it. Secrets and local databases are excluded from the image.

`BASE_URL` must be reachable by the **customer's browser**. The internal server-to-server address may differ, e.g. `http://ipgs:8200` inside a Compose network. Browser redirects to `localhost` refer to the browser's machine. Callback origins and ports must match exactly, including the difference between `localhost` and `127.0.0.1`.

### Moving to a real provider

Keep provider operations behind an adapter: `request_payment`, `verify_payment`, `inquiry`, and `refund` where supported. Replace the IPGS adapter with the real provider's URLs, credentials, request schemas and response handling. Confirm its currency unit, register the real callback and retain server-side verification, stored order matching and exactly-once fulfillment.

**Changing only a URL and a key does not make arbitrary payment APIs compatible.** IPGS is not a bank certification or an official provider sandbox. Forbid selecting IPGS in the production application's configuration. IPGS itself rejects `APP_ENV=production/prod/live` and any `MODE` other than `test`.

### Boundaries

This is a trusted local development tool. Public checkout actions intentionally simulate a payment with a click. Do not expose a shared instance publicly without additional access controls, TLS and request limits. Browser credential entry is only a local developer convenience; real integrations must keep API keys in their backend. The workspace retains credentials only in page memory, without browser storage or cookies.

Only full refunds are supported. Partial refunds, bank processing, settlement, webhooks and specific PSP-compatible endpoints are not implemented. Configuration, state transitions, API errors and upgrade notes are documented in [docs/API.md](docs/API.md).

## Development / توسعه

```bash
python -m pip install -e ".[test]" ruff
python -m pytest -q
python -m ruff check ipgs tests examples
```

Optional real-browser check / بررسی اختیاری مرورگر:

```bash
python -m pip install -e ".[ui]"
python -m playwright install chromium
python tests/browser_smoke.py
```

The browser check uses installed Chrome when available, otherwise Playwright Chromium. It starts isolated servers on ports `18200` and `13000`, creates temporary databases, tests provisioning → checkout → verification → refund and the example merchant callback/replay, then shuts the servers down. It also checks desktop/mobile overflow and JavaScript errors and refreshes the screenshots. It never changes your `.env` or your transactions.

تست مرورگر با سرور و دیتابیس موقت اجرا می‌شود، کل جریان و callback تکراری فروشگاه نمونه را بررسی می‌کند و تصاویر مستندات را تازه می‌سازد. پورت‌های `18200` و `13000` باید آزاد باشند؛ فایل `.env` و داده‌های واقعی محیط توسعه تغییر نمی‌کنند.

### Layout / ساختار

```text
ipgs/
  config.py, db.py, models.py    Configuration and independent storage
  security.py, payments.py      Ownership, callback rules, state and scenarios
  schemas.py                    Validated request/response contracts
  routes/                       Gateway, checkout, merchants and scenario APIs
  templates/, static/           Escaped Persian RTL views and local assets
  cli.py                        Safe environment bootstrap
examples/merchant_app.py        Runnable HTTP-only merchant backend
tests/                         API, security, concurrency and optional browser checks
docs/API.md                    Bilingual API and configuration reference
```

### Contributing / مشارکت

Open an issue describing the behavior you want to test. For changes, include a small reproducible case and meaningful regression coverage; keep all payment outcomes explicitly simulated and preserve merchant isolation. Never attach `.env`, API keys, databases or real bank/card data to issues or pull requests.

برای مشارکت، رفتار مورد انتظار و نمونه قابل بازتولید را بنویس و تست مرتبط اضافه کن. شبیه‌سازی بودن سرویس و جداسازی پذیرنده‌ها باید حفظ شوند. کلید، دیتابیس و اطلاعات بانکی واقعی را در issue یا PR قرار نده.

### Third-party assets / منابع

Project code is available under the [MIT License](LICENSE). کد پروژه با مجوز MIT منتشر می‌شود.

The bundled [Vazirmatn](https://github.com/rastikerdar/vazirmatn) font is licensed under SIL Open Font License 1.1; see [Vazirmatn-LICENSE.txt](ipgs/static/Vazirmatn-LICENSE.txt). Framework references: [FastAPI security](https://fastapi.tiangolo.com/tutorial/security/first-steps/) and [SQLAlchemy updates](https://docs.sqlalchemy.org/en/20/tutorial/data_update.html).

فونت فارسی به‌صورت محلی ارائه می‌شود و مجوز آن همراه پروژه است. مرورگر برای پنل و صفحه پرداخت به CDN نیاز ندارد؛ رابط پیش‌فرض Swagger در `/docs` از منابع خارجی FastAPI استفاده می‌کند.
