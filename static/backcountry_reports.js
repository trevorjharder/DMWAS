(() => {
  const form = document.getElementById("trip-editor");
  const status = document.getElementById("save-status");
  const endpoint = form.getAttribute("action");
  const peaks = document.getElementById("trip-peaks");
  const add = document.getElementById("add-peak");
  let timer, saving, dirty = false, leaving = false;

  function changed() {
    dirty = true;
    status.textContent = "Unsaved changes";
    clearTimeout(timer);
    timer = setTimeout(save, 1000);
  }

  async function save() {
    if (saving || !dirty || leaving) return;
    dirty = false;
    const payload = new FormData(form);
    payload.set("action", "autosave");
    status.textContent = "Saving…";
    try {
      saving = fetch(endpoint, {method: "POST", body: payload, redirect: "error"});
      const response = await saving;
      if (response.status === 409) throw new Error("This draft changed elsewhere. Reload before editing.");
      if (!response.headers.get("content-type")?.includes("application/json")) throw new Error("Save failed. Check your sign-in.");
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Check your entries.");
      form.elements.version.value = result.version;
      history.replaceState(null, "", endpoint);
      status.textContent = dirty ? "Unsaved changes" : "Draft saved";
    } catch (error) {
      status.textContent = "Not saved. " + error.message;
      dirty = true;
      clearTimeout(timer);
      return;
    } finally {
      saving = null;
    }
    if (dirty) changed();
  }

  form.addEventListener("input", changed);
  form.addEventListener("submit", async event => {
    if (leaving) return;
    clearTimeout(timer);
    if (saving) {
      event.preventDefault();
      const button = event.submitter;
      while (saving) await new Promise(resolve => setTimeout(resolve, 50));
      form.requestSubmit(button);
      return;
    }
    leaving = true;
  });
  window.addEventListener("beforeunload", event => {
    if (!leaving && (dirty || saving)) {
      event.preventDefault();
      event.returnValue = true;
    }
  });
  function refresh() {
    add.disabled = peaks.children.length >= 30;
    peaks.querySelectorAll("[data-remove-peak]").forEach(button => {
      button.hidden = peaks.children.length < 2;
    });
  }
  add.addEventListener("click", () => {
    peaks.append(document.getElementById("peak-row").content.cloneNode(true));
    refresh();
    peaks.lastElementChild.querySelector("select").focus();
  });
  peaks.addEventListener("click", event => {
    if (!event.target.matches("[data-remove-peak]")) return;
    event.target.closest(".trip-peak").remove();
    refresh();
    changed();
  });
  refresh();
})();
