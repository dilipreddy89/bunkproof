/* Auth page: create an account or sign in to an existing one. */
(function () {
  "use strict";
  const cfg = window.BUNKPROOF || {};
  const form = document.getElementById("signup-form");
  if (!form) return;
  const errorBox = document.getElementById("signup-error");
  const submit = document.getElementById("signup-submit");
  const nameField = document.getElementById("name-field");
  const nameInput = document.getElementById("signup-name");
  const passwordInput = document.getElementById("signup-password");
  const passwordHint = document.getElementById("password-hint");
  const heading = document.getElementById("auth-heading");
  const sub = document.getElementById("auth-sub");
  const switchFoot = document.getElementById("auth-switch");
  const tabs = Array.prototype.slice.call(document.querySelectorAll(".auth-tab"));

  let mode = cfg.auth_mode === "login" ? "login" : "signup";

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = !message;
  }

  function applyMode(nextMode, focus) {
    mode = nextMode === "login" ? "login" : "signup";
    const isLogin = mode === "login";
    tabs.forEach(function (tab) {
      const active = tab.getAttribute("data-auth-mode") === mode;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    nameField.hidden = isLogin;
    nameInput.required = !isLogin;
    nameInput.disabled = isLogin;
    passwordInput.autocomplete = isLogin ? "current-password" : "new-password";
    passwordInput.placeholder = isLogin ? "Your password" : "At least 8 characters";
    passwordInput.minLength = isLogin ? 1 : 8;
    passwordHint.hidden = isLogin;
    heading.textContent = isLogin ? "Welcome back" : "Create your account";
    sub.textContent = isLogin
      ? "Sign in to your account on any device."
      : "Create it once. BunkProof keeps you signed in on this device.";
    submit.textContent = isLogin ? "Sign in and continue" : "Create account and continue";
    switchFoot.innerHTML = isLogin
      ? 'New to BunkProof? <button type="button" class="auth-link" data-auth-mode="signup">Sign Up</button>'
      : 'Already have an account? <button type="button" class="auth-link" data-auth-mode="login">Sign In</button>';
    try { history.replaceState(null, "", isLogin ? "/login" : "/signup"); } catch (_) { /* ignore */ }
    showError("");
    if (focus) (isLogin ? document.getElementById("signup-email") : nameInput).focus();
  }

  document.addEventListener("click", function (event) {
    const trigger = event.target.closest ? event.target.closest("[data-auth-mode]") : null;
    if (!trigger) return;
    applyMode(trigger.getAttribute("data-auth-mode"), true);
  });

  applyMode(mode, false);

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    showError("");
    const isLogin = mode === "login";
    const name = nameInput.value.trim();
    const email = document.getElementById("signup-email").value.trim();
    const password = passwordInput.value;
    if (!isLogin && name.length < 2) return showError("Please enter your name (2 to 60 characters).");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return showError("Please enter a valid email address.");
    if (!isLogin && password.length < 8) return showError("Password must be at least 8 characters.");
    if (isLogin && !password) return showError("Please enter your password.");

    submit.disabled = true;
    const oldText = submit.textContent;
    submit.innerHTML = '<span class="spinner"></span> ' + (isLogin ? "Signing you in…" : "Creating your account…");
    try {
      const response = await fetch(isLogin ? "/api/auth/login" : "/api/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": cfg.csrf_token || "" },
        body: JSON.stringify(isLogin ? { email: email, password: password } : { name: name, email: email, password: password }),
      });
      let data = {};
      try { data = await response.json(); } catch (_) { /* ignore */ }
      if (!response.ok) {
        throw new Error(data.error || (response.status === 503
          ? "BunkProof is not connected to its database yet. Please try again later."
          : (isLogin ? "Could not sign you in. Please try again." : "Could not create your account. Please try again.")));
      }
      // Only allow same-site paths as the next page.
      let next = cfg.next_url || "/";
      if (typeof next !== "string" || next.charAt(0) !== "/" || next.charAt(1) === "/" || next.indexOf("\\") !== -1) next = "/";
      window.location.replace(next);
    } catch (error) {
      showError(error && error.message ? error.message : "Something went wrong. Please try again.");
      submit.disabled = false;
      submit.textContent = oldText;
    }
  });
})();
