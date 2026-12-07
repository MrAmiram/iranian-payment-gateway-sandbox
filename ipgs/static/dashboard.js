"use strict";
const $ = (id) => document.getElementById(id);
let issued = null;
let pendingRequest = null;
const labels = {
  initiated: "در انتظار پرداخت",
  paid: "پرداخت شده",
  cancelled: "انصراف",
  declined: "رد شده",
  expired: "منقضی",
  refunded: "بازگشت وجه",
};
function showMessage(text, error = false) {
  $("message").textContent = text;
  $("message").className = `message${error ? " error" : ""}`;
  $("message").hidden = false;
}
function showResponse(data) {
  $("response").textContent = JSON.stringify(data, null, 2);
  $("response-details").hidden = false;
  $("response-details").open = true;
}
function merchantHeaders() {
  const key = $("api-key").value.trim();
  if (!key || !$("merchant-id").value.trim())
    throw new Error("ابتدا مرچنت‌کد و کلید API را وارد کن.");
  return { "X-API-Key": key };
}
async function api(path, method, data, headers) {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", ...headers },
    ...(data ? { body: JSON.stringify(data) } : {}),
  });
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error(`پاسخ نامعتبر سرویس (${response.status})`);
  }
  showResponse(result);
  if (!response.ok)
    throw new Error(
      `${response.status} · ${typeof result.detail === "string" ? result.detail : JSON.stringify(result.detail)}`,
    );
  return result;
}
async function run(button, work) {
  button.disabled = true;
  try {
    await work();
  } catch (error) {
    showMessage(error.message || "ارتباط با سرویس برقرار نشد.", true);
  } finally {
    button.disabled = false;
  }
}
function switchTab(name) {
  document.querySelectorAll("[data-tab]").forEach((tab) => {
    const selected = tab.dataset.tab === name;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    $(`${tab.dataset.tab}-pane`).hidden = !selected;
  });
}
document.querySelectorAll("[data-tab]").forEach((tab) => {
  tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  tab.addEventListener("keydown", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const name = tab.dataset.tab === "payment" ? "merchant" : "payment";
      switchTab(name);
      $(`tab-${name}`).focus();
    }
  });
});
switchTab("payment");
$("merchant-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    issued = await api(
      "/api/v1/merchants",
      "POST",
      {
        name: $("merchant-name").value.trim(),
        callback_urls: $("callbacks")
          .value.split(/\r?\n/)
          .map((x) => x.trim())
          .filter(Boolean),
      },
      { "X-Admin-Key": $("admin-key").value.trim() },
    );
    $("issued-id").textContent = issued.merchant_id;
    $("issued-key").textContent = issued.api_key;
    $("new-credentials").hidden = false;
    $("admin-key").value = "";
    showMessage("پذیرنده ساخته شد. کلید API را همین حالا ذخیره کن.");
  });
});
$("use-credentials").addEventListener("click", () => {
  if (!issued) return;
  $("merchant-id").value = issued.merchant_id;
  $("api-key").value = issued.api_key;
  switchTab("payment");
  $("amount").focus();
  run($("refresh"), refresh);
});
$("payment-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    const headers = merchantHeaders();
    const base = {
      merchant_id: $("merchant-id").value.trim(),
      order_code: $("order-code").value.trim(),
      amount: Number($("amount").value),
      currency: $("currency").value,
      callback_url: document.body.dataset.baseUrl + "/demo/callback",
      scenario_override: $("scenario").value || null,
    };
    const signature = JSON.stringify(base);
    if (!pendingRequest || pendingRequest.signature !== signature)
      pendingRequest = {
        signature,
        key: crypto.randomUUID(),
        order: crypto.randomUUID(),
      };
    const result = await api(
      "/api/v1/payment/request",
      "POST",
      { ...base, order_id: pendingRequest.order },
      { ...headers, "Idempotency-Key": pendingRequest.key },
    );
    pendingRequest = null;
    showMessage("لینک آماده است؛ «ورود به درگاه» را در کارت تراکنش بزن.");
    await refresh();
    showResponse(result);
  });
});
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
async function action(tx, operation, button) {
  await run(button, async () => {
    if (
      operation === "refund" &&
      !window.confirm("بازگشت کامل مبلغ این تراکنش آزمایشی انجام شود؟")
    )
      return;
    const body = {
      merchant_id: $("merchant-id").value.trim(),
      authority: tx.provider_authority,
    };
    if (operation !== "inquiry") {
      body.amount = tx.amount;
    }
    if (operation === "verify") body.currency = tx.currency;
    if (operation === "refund")
      Object.assign(body, {
        reason: "Playground test refund",
        idempotency_key: `refund-${tx.provider_authority}`,
      });
    const result = await api(
      `/api/v1/payment/${operation}`,
      "POST",
      body,
      merchantHeaders(),
    );
    showMessage(
      result.failure_reason ||
        (operation === "verify"
          ? result.code === 101
            ? "این پرداخت قبلاً تأیید شده است."
            : "پاسخ تأیید دریافت شد؛ جزئیات پاسخ را بررسی کن."
          : "نتیجه عملیات دریافت شد."),
      result.code < 0,
    );
    await refresh();
    showResponse(result);
  });
}
async function refresh() {
  const result = await api(
    "/api/v1/payment/transactions",
    "GET",
    null,
    merchantHeaders(),
  );
  const container = $("transactions");
  container.replaceChildren();
  if (!result.items.length) {
    const empty = element("div", "activity-empty");
    empty.append(
      element("h3", "", "هنوز تراکنشی ثبت نشده"),
      element("p", "", "از فرم تست پرداخت، اولین لینک را بساز."),
    );
    container.append(empty);
    return;
  }
  for (const tx of result.items) {
    const card = element("article", "receipt");
    const head = element("div", "receipt-head");
    head.append(
      element("strong", "", tx.order_code),
      element("span", `status ${tx.status}`, labels[tx.status] || tx.status),
    );
    card.append(
      head,
      element(
        "p",
        "",
        `${new Intl.NumberFormat("fa-IR").format(tx.amount)} ${tx.currency === "toman" ? "تومان" : "ریال"}`,
      ),
      element("div", "mono", tx.provider_authority),
    );
    const actions = element("div", "receipt-actions");
    if (tx.status === "initiated") {
      const link = element("a", "button", "ورود به درگاه ↗");
      link.href = `/checkout/${encodeURIComponent(tx.provider_authority)}`;
      link.target = "_blank";
      link.rel = "noopener";
      actions.append(link);
    }
    for (const [op, title] of [
      ["verify", "تأیید"],
      ["inquiry", "استعلام"],
      ...(tx.status === "paid" ? [["refund", "بازگشت وجه"]] : []),
    ]) {
      const button = element("button", "btn secondary", title);
      button.type = "button";
      button.addEventListener("click", () => action(tx, op, button));
      actions.append(button);
    }
    card.append(actions);
    container.append(card);
  }
}
$("refresh").addEventListener("click", () => run($("refresh"), refresh));
