(function () {
  const form = document.getElementById("goal-form");
  const submitBtn = document.getElementById("submit-btn");
  const btnLabel = submitBtn.querySelector(".btn-label");
  const errorEl = document.getElementById("error");
  const resultsEl = document.getElementById("results");
  const successBadge = document.getElementById("success-badge");
  const resultsJson = document.getElementById("results-json");
  const planMessage = document.getElementById("plan-message");
  const planStore = document.getElementById("plan-store");
  const planTotals = document.getElementById("plan-totals");
  const planTable = document.getElementById("plan-table");
  const planTableBody = document.getElementById("plan-table-body");
  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hide(el) {
    el.classList.add("hidden");
    el.classList.remove("is-visible");
  }

  function show(el, withEntrance) {
    el.classList.remove("hidden");
    if (withEntrance && !prefersReducedMotion) {
      void el.offsetWidth;
      el.classList.add("is-visible");
    }
  }

  function setLoading(loading) {
    submitBtn.disabled = loading;
    form.classList.toggle("is-dimmed", loading);

    let spinner = submitBtn.querySelector(".btn-spinner");
    if (loading) {
      submitBtn.classList.add("is-loading");
      if (!spinner) {
        spinner = document.createElement("span");
        spinner.className = "btn-spinner";
        spinner.setAttribute("aria-hidden", "true");
        submitBtn.insertBefore(spinner, btnLabel);
      }
      btnLabel.textContent = "Building plan…";
    } else {
      submitBtn.classList.remove("is-loading");
      if (spinner) {
        spinner.remove();
      }
      btnLabel.textContent = "Build my plan";
    }
  }

  function formatMoney(value) {
    return "$" + Number(value).toFixed(2);
  }

  function normalizeZip(zip) {
    return String(zip).trim().replace(/\s+/g, "");
  }

  function normalizeExclusions(text) {
    if (!text || !String(text).trim()) {
      return "";
    }
    return String(text)
      .split(/[,;]+/)
      .map(function (s) {
        return s.trim().toLowerCase();
      })
      .filter(Boolean)
      .join(", ");
  }

  function renderPlan(data) {
    planMessage.textContent = data.message || "";
    planMessage.classList.toggle("warn", !data.feasible);

    const loc = data.location;
    if (loc && loc.name) {
      planStore.textContent = "Store: " + loc.name + " (" + loc.city + ", " + loc.state + ")";
    } else {
      planStore.textContent = "";
    }

    const totals = data.totals || {};
    planTotals.innerHTML =
      '<div class="totals-card"><span class="label">Cost</span><span class="value">' +
      formatMoney(totals.cost_usd || 0) +
      '</span></div>' +
      '<div class="totals-card"><span class="label">Calories</span><span class="value">' +
      (totals.calories || 0) +
      '</span></div>' +
      '<div class="totals-card"><span class="label">Protein</span><span class="value">' +
      (totals.protein_g || 0) +
      " g</span></div>";

    planTableBody.innerHTML = "";
    const items = data.items || [];
    if (data.feasible && items.length) {
      items.forEach(function (row, index) {
        const tr = document.createElement("tr");
        if (!prefersReducedMotion) {
          tr.style.animationDelay = Math.min(index * 35, 400) + "ms";
        }
        tr.innerHTML =
          "<td>" +
          escapeHtml(row.name) +
          "</td>" +
          "<td>" +
          row.grams +
          "</td>" +
          "<td>" +
          formatMoney(row.cost_usd) +
          "</td>" +
          "<td>" +
          row.calories +
          "</td>" +
          "<td>" +
          row.protein_g +
          "</td>";
        planTableBody.appendChild(tr);
      });
      show(planTable, false);
    } else {
      hide(planTable);
    }

    if (data.min_budget_message) {
      planMessage.textContent =
        (planMessage.textContent ? planMessage.textContent + " " : "") + data.min_budget_message;
    }

    resultsJson.textContent = JSON.stringify(data, null, 2);

    if (data.feasible) {
      show(successBadge, true);
    } else {
      hide(successBadge);
    }
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function showError(message) {
    errorEl.textContent = message;
    show(errorEl, true);
    form.classList.remove("is-dimmed", "is-staged");
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    hide(errorEl);
    hide(resultsEl);
    hide(successBadge);
    form.classList.remove("is-staged");

    // Doherty: feedback within ~400ms — immediate loading state
    setLoading(true);

    const payload = {
      calories: Number(document.getElementById("calories").value),
      protein_g: Number(document.getElementById("protein_g").value),
      budget_usd: Number(document.getElementById("budget_usd").value),
      zip_code: normalizeZip(document.getElementById("zip_code").value),
      exclusions: normalizeExclusions(document.getElementById("exclusions").value),
    };

    try {
      const response = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      setLoading(false);

      if (!response.ok) {
        showError(data.error || "Request failed.");
        return;
      }

      renderPlan(data);
      show(resultsEl, true);
      form.classList.add("is-staged");
      resultsEl.scrollIntoView({ behavior: prefersReducedMotion ? "auto" : "smooth", block: "nearest" });
    } catch (err) {
      setLoading(false);
      showError("Could not reach the server. Is Flask running?");
    }
  });
})();