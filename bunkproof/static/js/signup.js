/* Account creation page. One account is created per device; there is no login page. */
(function () {
  "use strict";
  const cfg = window.BUNKPROOF || {};
  const form = document.getElementById("signup-form");
  if (!form) return;
  const errorBox = document.getElementById("signup-error");
  const submit = document.getElementById("signup-submit");

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = !message;
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    showError("");
    const name = document.getElementById("signup-name").value.trim();
    const email = document.getElementById("signup-email").value.trim();
    const password = document.getElementById("signup-password").value;
    if (name.length < 2) return showError("Please enter your name (2 to 60 characters).");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return showError("Please enter a valid email address.");
    if (password.length < 8) return showError("Password must be at least 8 characters.");

    submit.disabled = true;
    const oldText = submit.textContent;
    submit.innerHTML = '<span class="spinner"></span> Creating your account…';
    try {
      const response = await fetch("/api/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": cfg.csrf_token || "" },
        body: JSON.stringify({ name: name, email: email, password: password }),
      });
      let data = {};
      try { data = await response.json(); } catch (_) { /* ignore */ }
      if (!response.ok) {
        throw new Error(data.error || (response.status === 503
          ? "BunkProof is not connected to its database yet. Please try again later."
          : "Could not create your account. Please try again."));
      }
      // Only allow same-site paths as the next page.
      let next = cfg.next_url || "/";
      if (typeof next !== "string" || next.charAt(0) !== "/" || next.charAt(1) === "/" || next.indexOf("\\") !== -1) next = "/";
      window.location.replace(next);
    } catch (error) {
      showError(error && error.message ? error.message : "Could not create your account. Please try again.");
      submit.disabled = false;
      submit.textContent = oldText;
    }
  });
})();
