"use strict";
const timer = document.getElementById("countdown");
function tick() {
  if (timer.dataset.active !== "true") {
    timer.textContent = "پایان یافته";
    return;
  }
  const seconds = Math.max(
    0,
    Math.ceil((Date.parse(timer.dataset.expires) - Date.now()) / 1000),
  );
  timer.textContent = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  if (!seconds) {
    document
      .querySelectorAll("#checkout-actions button")
      .forEach((button) => (button.disabled = true));
    document.getElementById("expired-message").hidden = false;
  }
}
tick();
if (timer.dataset.active === "true") setInterval(tick, 1000);
