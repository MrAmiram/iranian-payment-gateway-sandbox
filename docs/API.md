# IPGS API · مرجع اتصال

[README فارسی / English](../README.md)

Base URL: `http://localhost:8200` · JSON · API version: `v1` · Service version: `2.0`

## Authentication / احراز هویت

Merchant APIs require `X-API-Key: <merchant-api-key>` **or** `Authorization: Bearer <merchant-api-key>`, plus the matching `merchant_id` in JSON. Admin APIs require `X-Admin-Key: <admin-key>` **or** an admin Bearer token. If both Bearer and a key header are provided, Bearer takes precedence. Keys are not accepted in URLs or JSON bodies.

APIهای پرداخت به کلید پذیرنده در هدر و مرچنت‌کد متناظر در بدنه نیاز دارند. APIهای مدیریت فقط کلید مدیر را می‌پذیرند. کلید مدیر برای پرداخت قابل استفاده نیست. در `/docs` کلید را در Authorize وارد کن.

| Scope / دسترسی | Endpoint | Purpose / کاربرد |
| --- | --- | --- |
| Public / عمومی | `GET /` | Local developer workspace / پنل محلی |
| Public / عمومی | `GET /health` | Database connectivity / سلامت اتصال دیتابیس |
| Public / عمومی | `GET /checkout/{authority}` | Checkout / صفحه درگاه |
| Public / عمومی | `POST /checkout/{authority}/pay` | Simulate success / موفقیت |
| Public / عمومی | `POST /checkout/{authority}/reject` | Simulate bank decline / رد بانک |
| Public / عمومی | `POST /checkout/{authority}/cancel` | Simulate cancellation / انصراف |
| Merchant / پذیرنده | `POST /api/v1/payment/request` | Create a payment / درخواست |
| Merchant / پذیرنده | `POST /api/v1/payment/verify` | Verify payment / تأیید |
| Merchant / پذیرنده | `POST /api/v1/payment/inquiry` | Recover current state / استعلام |
| Merchant / پذیرنده | `POST /api/v1/payment/refund` | Full simulated refund / بازگشت کامل |
| Merchant / پذیرنده | `GET /api/v1/payment/transactions` | Recent own transactions / تراکنش‌های خود پذیرنده |
| Admin / مدیر | `POST, GET /api/v1/merchants` | Create/list merchants / ساخت و فهرست پذیرنده |
| Admin / مدیر | `PATCH /api/v1/merchants/{merchant_id}` | Enable/disable / فعال یا غیرفعال |
| Admin / مدیر | `POST /api/v1/merchants/{merchant_id}/rotate-key` | Revoke old key / تعویض کلید |
| Admin / مدیر | `POST, GET, DELETE /api/v1/scenarios` | Global/targeted fault controls / سناریوهای خطا |
| Admin / مدیر | `POST /api/v1/scenarios/reset` | Delete transactions, request keys and scenarios / پاک‌سازی آزمایش‌ها |

Checkout authority is a public, unguessable capability for a **simulated** payment. Anyone with that link can choose its outcome. Do not use IPGS as a real-money or public shared gateway.

لینک درگاه به‌تنهایی اجازه شبیه‌سازی نتیجه را می‌دهد؛ این رفتار برای تست عمدی است. هیچ پولی جابه‌جا نمی‌شود.

## 1. Provision a merchant / ساخت پذیرنده

These examples use Bash and cURL. Set secrets from your private configuration, never commit them.

```bash
export IPGS_URL='http://localhost:8200'
export IPGS_ADMIN_KEY='your-private-admin-key'

curl --fail-with-body "$IPGS_URL/api/v1/merchants" \
  -H "X-Admin-Key: $IPGS_ADMIN_KEY" -H 'Content-Type: application/json' \
  -d '{"name":"Demo shop","callback_urls":["http://localhost:3000/callback"]}'
```

HTTP `201`:

```json
{
  "merchant_id": "b61c11ef-ff92-4bc3-b61a-fbb209ac9930",
  "name": "Demo shop",
  "callback_urls": ["http://localhost:3000/callback"],
  "is_active": true,
  "api_key": "ipgs_sk_RANDOM_SECRET_SHOWN_ONCE",
  "message": "Save this key now. It will not be shown again."
}
```

The API key is returned once; only its SHA-256 hash is stored. Listing merchants never returns keys or hashes. Rotation immediately invalidates the previous key. Deactivation blocks new API calls and checkout actions; records remain for reactivation and testing. To change a registered callback set, create a new merchant; callback editing is not implemented.

کلید فقط یک بار نمایش داده می‌شود. برای تعویض، endpoint چرخش کلید را فراخوانی کن. غیرفعال‌سازی، دسترسی API و پرداخت‌های آن پذیرنده را می‌بندد. برای مجموعه callback جدید، پذیرنده تازه بساز. پذیرنده اولیه `.env` از طریق این APIها مدیریت نمی‌شود.

```bash
curl --fail-with-body -X PATCH "$IPGS_URL/api/v1/merchants/$IPGS_MERCHANT_ID" \
  -H "X-Admin-Key: $IPGS_ADMIN_KEY" -H 'Content-Type: application/json' \
  -d '{"is_active":false}'

curl --fail-with-body -X POST "$IPGS_URL/api/v1/merchants/$IPGS_MERCHANT_ID/rotate-key" \
  -H "X-Admin-Key: $IPGS_ADMIN_KEY"
```

## 2. Request / درخواست پرداخت

```bash
export IPGS_MERCHANT_ID='your-issued-merchant-id'
export IPGS_API_KEY='your-issued-api-key'

curl --fail-with-body "$IPGS_URL/api/v1/payment/request" \
  -H "X-API-Key: $IPGS_API_KEY" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: order-1001-attempt-1' \
  -d "{\"merchant_id\":\"$IPGS_MERCHANT_ID\",\"order_id\":\"order-1001\",\"order_code\":\"ORDER-1001\",\"amount\":250000,\"currency\":\"toman\",\"callback_url\":\"http://localhost:3000/callback\",\"description\":\"Demo order\"}"
```

| Field / فیلد | Rule / قاعده |
| --- | --- |
| `merchant_id` | Required; must belong to the authenticated key / متناظر با کلید |
| `order_id`, `order_code` | Required nonempty identifiers, ≤128 characters / شناسه داخلی و نمایشی سفارش |
| `amount` | Integer JSON number, `1..1,000,000,000,000`; strings, booleans and fractions rejected / عدد صحیح |
| `currency` | Exactly `toman` or `rial`, case-sensitive / صریح و بدون تبدیل |
| `callback_url` | Absolute HTTP(S), ≤512 characters, exact registered origin + path / آدرس ثبت‌شده |
| `description` | Optional, ≤255 characters / اختیاری |
| `scenario_override` | Optional supported scenario name / سناریوی اختیاری |

```json
{
  "code": 100,
  "authority": "IPGS-AUTH-EXAMPLE",
  "payment_url": "http://localhost:8200/checkout/IPGS-AUTH-EXAMPLE",
  "fee": 0,
  "message": "Operation was successful.",
  "expires_at": "2026-12-07T12:15:00+00:00"
}
```

Redirect the customer to `payment_url`. No card data is required or accepted by the API.

`Idempotency-Key` is optional, 1–128 characters and scoped to the merchant. Repeating the same key with the same payload returns the original authority, even after payment/expiration. Reusing it with different input returns HTTP `409`. Omit it or use a new key for a genuinely new attempt. An order ID alone is not an idempotency key. Keep the same key when retrying a request whose response was lost.

برای retry همان تلاش، کلید یکسان بفرست. تغییر مبلغ یا مشخصات با همان کلید خطای `409` می‌دهد. پرداخت تازه پس از انقضا یا انصراف، به کلید تازه نیاز دارد. کلیدهای درخواست تا زمان reset نگه داشته می‌شوند.

## 3. Callback / بازگشت

IPGS sends a browser redirect (HTTP `303`) to the registered callback:

```text
http://localhost:3000/callback?Authority=IPGS-AUTH-EXAMPLE&Status=OK
```

`Status` is `OK` only for the final `paid` state, otherwise `NOK`. Existing query parameters, including repeated values and blank values, are preserved; existing `Authority` and `Status` values are replaced. Callback query strings may contain merchant state but **must never contain secrets**.

The callback origin (scheme, hostname, effective port) and path must match exactly. Extra query parameters are allowed. URL credentials, fragments, whitespace, encoded/relative path segments and lookalike prefix paths are rejected. This is redirect-target validation; IPGS does not fetch the callback server.

تطبیق callback بر اساس origin و مسیر کامل است، نه `startswith`. مسیر `/callback-evil` یا دامنه مشابه مجاز نیست. `localhost` با `127.0.0.1` متفاوت است. IPGS درخواست HTTP به callback نمی‌فرستد؛ مرورگر به آن هدایت می‌شود.

`/demo/callback` on `BASE_URL` is a built-in return page allowed for all sandbox merchants. It displays no payment proof or private transaction data. The workspace uses it for manual testing.

## 4. Verify / تأیید سمت سرور

```bash
export IPGS_AUTHORITY='the-authority-from-your-stored-attempt'
curl --fail-with-body "$IPGS_URL/api/v1/payment/verify" \
  -H "X-API-Key: $IPGS_API_KEY" -H 'Content-Type: application/json' \
  -d "{\"merchant_id\":\"$IPGS_MERCHANT_ID\",\"authority\":\"$IPGS_AUTHORITY\",\"amount\":250000,\"currency\":\"toman\"}"
```

Successful receipt (additional nullable refund fields are omitted here):

```json
{
  "code": 100,
  "is_paid": true,
  "ref_id": "IPGS-REF-EXAMPLE",
  "amount": 250000,
  "currency": "toman",
  "provider": "ipgs",
  "merchant_id": "your-issued-merchant-id",
  "mode": "test",
  "provider_authority": "IPGS-AUTH-EXAMPLE",
  "order_id": "order-1001",
  "order_code": "ORDER-1001",
  "card_pan_masked": "502229******1234",
  "card_hash": "ipgs_hash_fictional",
  "rrn": "IPGS-RRN-EXAMPLE",
  "is_refunded": false,
  "verified_at": "2026-12-07T12:01:00"
}
```

First verification returns `100`; later successful verifications return `101` with the same reference and initial verification time. The amount and currency must match the stored transaction; a mismatch returns `-13` and does not consume the first verification. Another merchant's authority is treated as not found. Refunded payments return `is_paid=false`, code `-21`.

اطلاعات کارت، hash، RRN و مرجع همگی ساختگی‌اند. پاسخ موفق را با داده‌های سرور فروشگاه تطبیق بده و تحویل را اتمیک و فقط یک بار انجام بده. کد `101` به معنی «قبلاً تأیید شده» است، نه یک پرداخت تازه.

## 5. Inquiry / استعلام

```bash
curl --fail-with-body "$IPGS_URL/api/v1/payment/inquiry" \
  -H "X-API-Key: $IPGS_API_KEY" -H 'Content-Type: application/json' \
  -d "{\"merchant_id\":\"$IPGS_MERCHANT_ID\",\"authority\":\"$IPGS_AUTHORITY\"}"
```

Inquiry returns receipt fields plus `status`: `pending`, `verified_paid`, `declined`, `cancelled`, `expired`, `refunded`, or `failed` for an unknown authority. For backward compatibility, **`verified_paid` means the gateway's paid state, even before the verify endpoint has been called**. Inquiry does not increment verification counters. Prefer verify for the normal fulfillment path.

برای بازیابی وضعیت مبهم از استعلام استفاده کن؛ پاسخ را با مشخصات ذخیره‌شده سفارش تطبیق بده. نام تاریخی `verified_paid` به معنی انجام‌شدن شبیه‌سازی پرداخت است و لزوماً نشان نمی‌دهد قبلاً verify صدا زده شده است.

## 6. Refund / بازگشت کامل وجه

```bash
curl --fail-with-body "$IPGS_URL/api/v1/payment/refund" \
  -H "X-API-Key: $IPGS_API_KEY" -H 'Content-Type: application/json' \
  -d "{\"merchant_id\":\"$IPGS_MERCHANT_ID\",\"authority\":\"$IPGS_AUTHORITY\",\"amount\":250000,\"reason\":\"Test refund\",\"idempotency_key\":\"refund-order-1001\"}"
```

Provide `authority` or `ref_id`; if both are sent, both must identify the same owned transaction. Only the full original amount can be refunded, only from `paid`. `reason` is required (≤255 characters); `idempotency_key` is optional (≤128 characters), scoped to this payment. A completed refund replay with the same key, amount and reason returns `101` and the same `refund_reference`; a different key or reason returns HTTP `409`. If the key is omitted on both calls, replay with the same data is also accepted.

سناریوی `timeout_refund_success` ابتدا بازگشت را ثبت می‌کند و سپس `504` می‌دهد. پس از تایم‌اوت، استعلام بگیر یا با همان کلید تکرار کن؛ شناسه بازگشت جدید ساخته نمی‌شود. این سناریو برای تست «عملیات انجام شد ولی پاسخ نرسید» است.

```json
{"code":100,"is_refunded":true,"refund_reference":"IPGS-REFUND-EXAMPLE","failure_reason":null}
```

## 7. Recent transactions / تراکنش‌های اخیر

`GET /api/v1/payment/transactions?limit=25&offset=0` returns only the authenticated merchant's transactions, newest first. `limit` is `1..100`; `offset` is nonnegative. Response: `{"items":[...],"limit":25,"offset":0}`. Each item includes the stored receipt, raw `status`, creation time and expiration time. Fault scenarios do not corrupt this diagnostic listing.

فهرست فقط متعلق به همان کلید پذیرنده است و برای پنل توسعه استفاده می‌شود. نتیجه خام ذخیره‌شده را نشان می‌دهد؛ برای تأیید پرداخت از endpoint تأیید استفاده کن.

## 8. States and errors / وضعیت‌ها و خطاها

```text
initiated ── pay ────> paid ── full refund ──> refunded
          ├─ reject ─> declined
          ├─ cancel ─> cancelled
          └─ TTL ────> expired
```

Terminal checkout states cannot be changed by replayed or competing actions. A paid transaction can only move to refunded through the authenticated refund API. The default session lifetime is 900 seconds; expiration is applied lazily when a transaction is accessed. The server enforces expiration independently of the visible countdown. Lifetime is calculated from `created_at` and the current configured TTL, so changing TTL also affects existing pending payments.

حالت نهایی با درخواست تکراری تغییر نمی‌کند. انقضا در سمت سرور کنترل می‌شود؛ تغییر ساعت مرورگر روی نتیجه اثر ندارد. تغییر تنظیم TTL روی پرداخت‌های در انتظار موجود نیز اثر دارد.

| Code | Meaning / معنی |
| --- | --- |
| `100` | Successful operation / موفق |
| `101` | Already verified or refund replay / تکرار تأیید یا بازگشت |
| `-1` | Bank decline / رد بانک |
| `-2` | Customer cancellation / انصراف |
| `-3` | Not paid / هنوز پرداخت نشده |
| `-4` | Expired / منقضی |
| `-11` | Authority/reference not found for this merchant / یافت نشد |
| `-13` | Amount/currency mismatch or non-full refund / مغایرت مبلغ یا واحد |
| `-20` | Refund requires a paid transaction / وضعیت نامعتبر برای بازگشت |
| `-21` | Payment already refunded / پرداخت بازگشت داده شده |
| `-50` | Simulated refund refusal / رد بازگشت وجه |

Business outcomes generally use HTTP `200` with `code` and result fields. HTTP `200` alone does not mean paid. Transport/validation errors use standard FastAPI `{"detail":...}` responses:

| HTTP | Meaning / معنی |
| --- | --- |
| `400` | Disallowed callback, invalid scenario header, missing refund identifier / درخواست نامعتبر |
| `401` | Missing/invalid merchant credentials or missing admin credentials / احراز هویت نامعتبر |
| `403` | Merchant code/key mismatch, invalid admin key, disabled checkout / دسترسی غیرمجاز |
| `404` | Checkout or merchant not found / یافت نشد |
| `409` | Conflicting idempotency or concurrent state / تعارض |
| `422` | Schema validation, unsupported currency/scenario, invalid amount / ورودی نامعتبر |
| `503` | Simulated service failure or unhealthy database / اختلال |
| `504` | Simulated timeout / تایم‌اوت |

Timestamps are UTC. SQLite-backed receipt/creation timestamps may omit an explicit timezone offset; interpret those values as UTC.

## 9. Fault injection / سناریوهای خطا

Use request body `scenario_override` to attach a scenario to an attempt. Use `X-IPGS-Scenario` on merchant API calls for a per-call override (on request it is persisted). Unknown names are rejected. An override does not suppress active admin scenarios; both apply. The header takes precedence over the persisted per-payment override. Admin scenarios are intended for a trusted local test suite, and may affect multiple merchants.

سناریوی بدنه به تراکنش متصل می‌شود. هدر می‌تواند سناریوی همان فراخوانی را عوض کند. سناریوهای فعال مدیر همچنان اعمال می‌شوند؛ دسترسی عمومی درگاه نمی‌تواند آن‌ها را تغییر بدهد.

| Scenario | Effect / اثر |
| --- | --- |
| `timeout_request` | `504` before initiation / پیش از ثبت درخواست |
| `timeout_verify` | `504` on verify / تأیید |
| `timeout_inquiry` | `504` on inquiry / استعلام |
| `timeout_refund` | `504` before refund / قبل از بازگشت |
| `timeout_refund_success` | Persist refund then `504` / ثبت بازگشت و سپس تایم‌اوت |
| `server_error` | `503` on merchant operations / خطای موقت |
| `corrupt_amount` | Receipt amount +100,000 / مغایرت مبلغ |
| `corrupt_currency` | Flip `toman` ↔ `rial` / مغایرت واحد |
| `corrupt_merchant` | Wrong merchant ID / پذیرنده نادرست |
| `corrupt_mode` | Report `live` instead of `test` / حالت نادرست |
| `corrupt_authority` | Forged authority / شناسه جعلی |
| `corrupt_order` | Forged order ID and code / سفارش جعلی |
| `refund_rejected` | Refund refusal, code `-50` / رد بازگشت |

Corruption affects verify and inquiry receipts only, without changing stored payment data. Timeout scenarios return a deterministic HTTP timeout response; they do not sleep or emulate a disconnected socket.

```bash
curl --fail-with-body "$IPGS_URL/api/v1/scenarios" \
  -H "X-Admin-Key: $IPGS_ADMIN_KEY" -H 'Content-Type: application/json' \
  -d '{"scenario_name":"timeout_verify","is_active":true,"target_authority":null}'

curl --fail-with-body -X DELETE "$IPGS_URL/api/v1/scenarios" -H "X-Admin-Key: $IPGS_ADMIN_KEY"
```

Set `target_authority` to affect just one payment. Each scenario name has one global/targeted setting at a time. Set `is_active:false` to disable it. `params` is reserved metadata and currently does not change behavior. `GET` lists active names; `DELETE` clears scenarios. **`POST /api/v1/scenarios/reset` deletes all transactions, request-idempotency keys and scenarios**, while retaining merchants. Use only in an isolated test environment; it is not a dashboard action.

عملیات reset داده‌های پرداخت را پاک می‌کند و برگشت‌پذیر نیست؛ فقط برای teardown تست استفاده کن. پذیرنده‌ها باقی می‌مانند.

## 10. Configuration / تنظیمات

| Variable | Default / پیش‌فرض | Meaning / کاربرد |
| --- | --- | --- |
| `APP_ENV` | `test` | `production`, `prod`, `live` are rejected / فقط توسعه |
| `MODE` | `test` | Any other mode rejected / فقط تست |
| `BASE_URL` | `http://localhost:8200` | Public browser origin, no path/query / آدرس مرورگر |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/ipgs.db` | SQLite store / دیتابیس مستقل |
| `MERCHANT_ID` | `ipgs_merchant_test_01` | Bootstrap merchant code / پذیرنده اولیه |
| `MERCHANT_NAME` | `فروشگاه آزمایشی IPGS` | Bootstrap display name / نام نمایشی |
| `MERCHANT_API_KEY` | Required / الزامی | Bootstrap merchant secret / کلید پذیرنده |
| `ADMIN_API_KEY` | Required / الزامی | Admin secret, independent from merchant / کلید مدیر |
| `ALLOWED_CALLBACK_PREFIXES` | Legacy local callbacks; see `.env.example` | JSON list; **exact** origin+path despite legacy name / آدرس‌های دقیق |
| `PAYMENT_TTL_SECONDS` | `900` | `30..86400`; lifetime from creation / عمر پرداخت |
| `CORS_ORIGINS` | `[]` | Explicit browser API origins; backend HTTP needs no CORS / مبداهای صریح |
| `CURRENCY_UNIT` | `toman` | Validated legacy setting; each request must still send `currency` / فیلد درخواست مرجع است |
| `APP_NAME` | `IPGS - Iranian Payment Gateway Sandbox` | OpenAPI title / عنوان مستندات |
| `HOST`, `PORT` | `0.0.0.0`, `8200` | Metadata/logging only; pass Uvicorn flags explicitly / آدرس اجرا را با آرگومان مشخص کن |

Secrets must be distinct, non-placeholder values of at least 16 characters without surrounding whitespace. `ipgs init` generates stronger random keys. Environment variables override `.env`. Read `.env` from the working directory. Generated merchant secrets live only as hashes in SQLite; bootstrap/admin secrets remain in private configuration.

برای تغییر port حتماً هم آرگومان Uvicorn و هم `BASE_URL` را به‌روز کن. CORS به‌صورت پیش‌فرض بسته است؛ فراخوانی بک‌اند به بک‌اند به تنظیم CORS نیاز ندارد.

## Upgrade from v1 / ارتقا از نسخه قبلی

The existing transaction and scenario tables are preserved. Startup creates only the new merchant and request-idempotency tables; no existing records are deleted or old columns rewritten. Back up your SQLite database before upgrading, and avoid running v1 and v2 against the same database simultaneously.

- Existing configured merchant credentials and endpoint paths are retained.
- Merchant IDs must now match their key. Cross-merchant reads/refunds are rejected.
- Callback matching is exact, not a raw string prefix.
- Verify now requires the original amount/currency. Unsupported currencies and malformed types are rejected.
- Checkout outcomes are final; paid/refunded payments cannot be overwritten by public actions.
- Paid transactions can only be fully refunded; repeat responses use `101`.
- Unknown scenario names are rejected; scenario management remains admin-only.
- Old pending records are subject to the configured TTL.

در ارتقا، جدول‌های موجود حفظ می‌شوند و جدول‌های جدید اضافه می‌شوند. از دیتابیس پشتیبان بگیر. رفتارهای ناامن قبلی مثل تأیید با مبلغ غلط، callback مبتنی بر پیشوند و تغییر نتیجه پرداخت عمداً دیگر پذیرفته نمی‌شوند. رکوردهای قدیمیِ در انتظار مشمول TTL هستند.

## Troubleshooting / رفع اشکال

| Symptom / مشکل | Action / راهکار |
| --- | --- |
| Startup key validation error | Run `ipgs init` in a fresh directory or replace placeholder keys manually / کلید مستقل معتبر تنظیم کن |
| `401` / `403` | Check header type, merchant ID, rotated/disabled key and admin/merchant roles / نقش و کلید را کنترل کن |
| Callback `400` | Register exact scheme, host, port and path; no fragments / آدرس دقیق را ثبت کن |
| Verify `-13` | Use the original server-side integer amount and currency / مبلغ و واحد سفارش ذخیره‌شده |
| Verify `-4` | Start a new payment attempt with a new idempotency key / پرداخت جدید بساز |
| Idempotency `409` | Same key has different input; preserve input for retry or use a new attempt key / تلاش و retry را تفکیک کن |
| Persistent `503/504` | Check per-payment and admin scenarios; reset scenarios with admin DELETE / سناریوهای فعال را بررسی کن |
| Checkout opens wrong address | Correct `BASE_URL`; distinguish browser URL from Docker service URL / آدرس مرورگر را اصلاح کن |
| Docker unavailable | Start Docker Desktop/daemon, or use local Python / سرویس Docker را روشن کن |
| Workspace empty after reload | Re-enter credentials; they are not persisted in browser storage / کلید را دوباره وارد کن |

SQLite is the supported and tested storage backend. A database URL accepting another SQLAlchemy driver does not imply tested support for that engine. This local simulator does not implement production rate limiting, multi-admin accounts or bank reconciliation.
