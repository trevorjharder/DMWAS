(() => {
  "use strict";

  const dialog = document.querySelector("#ascent-dialog");
  if (!dialog?.showModal) {
    return;
  }
  const content = dialog.querySelector("[data-ascent-content]");
  const message = dialog.querySelector("[data-ascent-message]");
  const close = dialog.querySelector("[data-ascent-close]");
  const feedback = document.querySelector("#ascent-feedback");
  const reportPrompt = document.querySelector("#trip-report-prompt");
  let opening;
  let opener;

  async function showForm(response) {
    if (!response.ok && response.status !== 400) {
      throw new Error("Ascent form unavailable");
    }
    const markup = document.createElement("template");
    markup.innerHTML = await response.text();
    const fragment = markup.content.querySelector("[data-ascent-form-content]");
    if (!fragment) {
      throw new Error("Ascent form missing");
    }
    if (dialog.open) {
      message.textContent = "";
      content.replaceChildren(fragment);
      content.querySelector('[role="alert"], input[name="ascent_date"]')?.focus();
    }
  }

  document.addEventListener("click", async (event) => {
    const link = event.target.closest?.("a[data-bag-ascent]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    event.preventDefault();
    opening?.abort();
    const pending = new AbortController();
    opening = pending;
    opener = link;
    const url = new URL(link.href);
    url.searchParams.set("dialog", "1");
    feedback.textContent = "";
    content.replaceChildren();
    message.textContent = "Loading ascent form…";
    link.focus({ preventScroll: true });
    dialog.showModal();
    try {
      await showForm(await fetch(url, { redirect: "error", signal: pending.signal }));
    } catch {
      if (!pending.signal.aborted && dialog.open) {
        message.textContent = "Could not load the ascent form. Close it and try again.";
      }
    }
  });

  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", (event) => {
    if (close.disabled) {
      event.preventDefault();
    }
  });
  dialog.addEventListener("close", () => {
    if (!dialog.open) {
      opening?.abort();
      if (opener) {
        const target = opener.isConnected ? opener : document.querySelector("#mountain-map");
        target?.focus({ preventScroll: true });
        opener = null;
      }
    }
  });

  content.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (close.disabled) {
      return;
    }
    const form = event.target;
    const submit = form.querySelector('button[type="submit"]');
    close.disabled = submit.disabled = true;
    message.textContent = "Saving ascent…";
    try {
      const response = await fetch(form.action, { method: "POST", body: new FormData(form), redirect: "error" });
      if (response.status === 201) {
        const activity = document.querySelector("#mountain-activity");
        const updatedActivity = activity ? await response.text() : null;
        opener = null;
        dialog.close();
        if (activity) {
          activity.outerHTML = updatedActivity;
          document.querySelector("#mountain-activity [data-bag-ascent]")?.focus({ preventScroll: true });
        }
        feedback.textContent = "Ascent saved.";
        document.dispatchEvent(new Event("backcountry:ascent-saved"));
        const reportUrl = response.headers.get("X-Trip-Report-URL");
        if (reportPrompt && reportUrl) {
          reportPrompt.querySelector("[data-write-report]").href = reportUrl;
          reportPrompt.showModal();
        }
      } else {
        await showForm(response);
      }
    } catch {
      message.textContent = "Could not confirm the ascent was saved. Try saving again.";
    } finally {
      close.disabled = submit.disabled = false;
    }
  });
})();
