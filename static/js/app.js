(function () {
  const TAB_KEY = "budgetplate-active-tab";
  const PRESETS = {
    woman: { calories: 14000, protein_g: 420 },
    man: { calories: 16800, protein_g: 490 },
    athlete: { calories: 21000, protein_g: 700 },
  };
  const showDebugJson = new URLSearchParams(window.location.search).has("debug");

  const form = document.getElementById("goal-form");
  const leftRail = document.querySelector(".left-rail");
  const submitBtn = document.getElementById("submit-btn");
  const mobileSubmitBtn = document.getElementById("mobile-submit-btn");
  const mobileCtaBar = document.getElementById("mobile-cta-bar");
  const btnLabel = submitBtn.querySelector(".btn-label");
  const mobileBtnLabel = mobileSubmitBtn.querySelector(".btn-label");
  const errorEl = document.getElementById("error");
  const planPlaceholder = document.getElementById("plan-placeholder");
  const planSkeleton = document.getElementById("plan-skeleton");
  const placeholderText = document.getElementById("plan-placeholder-text");
  const defaultPlaceholderCopy =
    "Configure goals and staples, then build to see your grocery list here.";
  const resultsEl = document.getElementById("results");
  const topbarContext = document.getElementById("topbar-context");
  const guideDialog = document.getElementById("guide-dialog");
  const toastRegion = document.getElementById("toast-region");
  const rawJsonBlock = document.getElementById("raw-json-block");
  const tabButtons = document.querySelectorAll(".tabs__tab");
  const navPlanner = document.getElementById("nav-planner");
  const navSaved = document.getElementById("nav-saved");
  const navGuideOpen = document.getElementById("nav-guide-open");
  const successBadge = document.getElementById("success-badge");
  const resultsJson = document.getElementById("results-json");
  const planMessage = document.getElementById("plan-message");
  const planStore = document.getElementById("plan-store");
  const planTotals = document.getElementById("plan-totals");
  const planTable = document.getElementById("plan-table");
  const planTableBody = document.getElementById("plan-table-body");
  const foodAllowlistEl = document.getElementById("food-allowlist");
  const foodAllowlistSearch = document.getElementById("food-allowlist-search");
  const foodAllowlistEmpty = document.getElementById("food-allowlist-empty");
  const foodsSelectedCountEl = document.getElementById("foods-selected-count");
  const foodsProgressFill = document.getElementById("foods-progress-fill");
  const foodsSelectAllBtn = document.getElementById("foods-select-all");
  const foodsClearAllBtn = document.getElementById("foods-clear-all");

  const STAPLE_CATEGORY_LABEL = {
    beverage: "Beverages",
    dairy: "Dairy",
    fat: "Fats & nuts",
    fruit: "Fruit",
    grain: "Grains",
    legume: "Legumes",
    pantry: "Pantry",
    protein: "Protein",
    vegetable: "Vegetables",
    other: "Other",
  };

  const STAPLE_CATEGORY_ACCENT = {
    beverage: "#0ea5e9",
    dairy: "#3b82f6",
    fat: "#d97706",
    fruit: "#ec4899",
    grain: "#eab308",
    legume: "#84cc16",
    pantry: "#78716c",
    protein: "#ef4444",
    vegetable: "#22c55e",
    other: "#64748b",
  };
  const savePlanBar = document.getElementById("save-plan-bar");
  const savePlanNameInput = document.getElementById("save-plan-name");
  const savePlanBtn = document.getElementById("save-plan-btn");
  const savePlanFeedback = document.getElementById("save-plan-feedback");
  const savedPlansList = document.getElementById("saved-plans-list");
  const savedPlansStatus = document.getElementById("saved-plans-status");
  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let lastPlanPayload = null;
  let lastPlanResponse = null;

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

  function showToast(message, isError) {
    if (!message || !toastRegion) {
      return;
    }
    const toast = document.createElement("div");
    toast.className = "toast" + (isError ? " is-error" : "");
    toast.textContent = message;
    toastRegion.appendChild(toast);
    window.setTimeout(function () {
      toast.remove();
    }, 3200);
  }

  function setTopbarContext(text) {
    if (topbarContext) {
      topbarContext.textContent = text || "";
    }
  }

  function showPlaceholder(idle) {
    hide(resultsEl);
    hide(successBadge);
    hide(planSkeleton);
    if (idle) {
      show(planPlaceholder, false);
      planPlaceholder.classList.remove("is-loading");
      if (placeholderText) {
        placeholderText.textContent = defaultPlaceholderCopy;
      }
    } else {
      hide(planPlaceholder);
      show(planSkeleton, false);
    }
  }

  function setSubmitButtonsLoading(loading) {
    [submitBtn, mobileSubmitBtn].forEach(function (btn) {
      btn.disabled = loading;
    });
    form.classList.toggle("is-dimmed", loading);

    function syncButton(btn, labelEl) {
      let spinner = btn.querySelector(".btn-spinner");
      if (loading) {
        btn.classList.add("is-loading");
        if (!spinner) {
          spinner = document.createElement("span");
          spinner.className = "btn-spinner";
          spinner.setAttribute("aria-hidden", "true");
          btn.insertBefore(spinner, labelEl);
        }
        labelEl.textContent = "Building…";
      } else {
        btn.classList.remove("is-loading");
        if (spinner) {
          spinner.remove();
        }
        labelEl.textContent = "Build plan";
      }
    }

    syncButton(submitBtn, btnLabel);
    syncButton(mobileSubmitBtn, mobileBtnLabel);
  }

  function setLoading(loading) {
    setSubmitButtonsLoading(loading);
    if (loading) {
      showPlaceholder(false);
    }
  }

  function activatePlannerTab(tabName) {
    const panels = {
      goals: document.getElementById("tab-panel-goals"),
      staples: document.getElementById("tab-panel-staples"),
      diet: document.getElementById("tab-panel-diet"),
    };
    const names = Object.keys(panels);

    leftRail.classList.remove("is-saved-view");
    document.getElementById("tab-panel-saved").hidden = true;
    if (mobileCtaBar) {
      mobileCtaBar.classList.add("is-visible");
    }

    navPlanner.classList.add("is-active");
    navSaved.classList.remove("is-active");
    navGuideOpen.classList.remove("is-active");

    tabButtons.forEach(function (btn) {
      const isActive = btn.getAttribute("data-tab") === tabName;
      btn.classList.toggle("is-active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
      btn.tabIndex = isActive ? 0 : -1;
    });

    names.forEach(function (name) {
      const panel = panels[name];
      if (!panel) {
        return;
      }
      const active = name === tabName;
      panel.classList.toggle("is-active", active);
      panel.hidden = !active;
    });

    try {
      sessionStorage.setItem(TAB_KEY, tabName);
    } catch (e) {
      /* ignore */
    }
  }

  function activateSavedView() {
    leftRail.classList.add("is-saved-view");
    document.getElementById("tab-panel-saved").hidden = false;
    if (mobileCtaBar) {
      mobileCtaBar.classList.remove("is-visible");
    }

    navPlanner.classList.remove("is-active");
    navSaved.classList.add("is-active");
    navGuideOpen.classList.remove("is-active");
  }

  function initTabs() {
    tabButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activatePlannerTab(btn.getAttribute("data-tab") || "goals");
      });
    });

    navPlanner.addEventListener("click", function () {
      let restored = "goals";
      try {
        restored = sessionStorage.getItem(TAB_KEY) || "goals";
      } catch (e) {
        /* ignore */
      }
      activatePlannerTab(restored);
    });

    navSaved.addEventListener("click", function () {
      activateSavedView();
    });

    let initial = "goals";
    try {
      initial = sessionStorage.getItem(TAB_KEY) || "goals";
    } catch (e) {
      /* ignore */
    }
    activatePlannerTab(initial);
  }

  function openGuideDialog() {
    if (guideDialog && guideDialog.showModal) {
      guideDialog.showModal();
    }
  }

  function initGuide() {
    navGuideOpen.addEventListener("click", openGuideDialog);

    document.querySelectorAll("[data-open-guide]").forEach(function (btn) {
      btn.addEventListener("click", openGuideDialog);
    });

    const guideClose = document.getElementById("guide-dialog-close");
    if (guideClose) {
      guideClose.addEventListener("click", function () {
        guideDialog.close();
      });
    }

    if (guideDialog) {
      guideDialog.addEventListener("click", function (event) {
        const rect = guideDialog.getBoundingClientRect();
        const inDialog =
          event.clientX >= rect.left &&
          event.clientX <= rect.right &&
          event.clientY >= rect.top &&
          event.clientY <= rect.bottom;
        if (!inDialog) {
          guideDialog.close();
        }
      });
    }
  }

  function initPresets() {
    document.querySelectorAll(".preset-chip[data-preset]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const key = btn.getAttribute("data-preset");
        const preset = PRESETS[key];
        if (!preset) {
          return;
        }
        document.getElementById("calories").value = preset.calories;
        document.getElementById("protein_g").value = preset.protein_g;
        showToast("Preset applied");
      });
    });
  }

  function initMobileCta() {
    mobileSubmitBtn.addEventListener("click", function () {
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit(submitBtn);
      } else {
        submitBtn.click();
      }
    });
    if (mobileCtaBar) {
      mobileCtaBar.classList.add("is-visible");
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

  function kpiCardHtml(label, displayValue, subText, pct, stateClass) {
    const width = Math.max(0, Math.min(100, pct));
    return (
      '<article class="kpi-card' +
      (stateClass ? " " + stateClass : "") +
      '"><span class="kpi-card__label">' +
      escapeHtml(label) +
      '</span><span class="kpi-card__value">' +
      escapeHtml(displayValue) +
      '</span><span class="kpi-card__sub">' +
      escapeHtml(subText) +
      '</span><div class="kpi-card__bar" aria-hidden="true"><div class="kpi-card__bar-fill" style="width:' +
      width +
      '%"></div></div></article>'
    );
  }

  function renderPlan(data) {
    planMessage.textContent = data.message || "";
    planMessage.classList.toggle("warn", !data.feasible);

    const loc = data.location;
    if (loc && loc.name) {
      planStore.textContent = loc.name + " · " + loc.city + ", " + loc.state;
    } else {
      planStore.textContent = "";
    }

    const totals = data.totals || {};
    const goalCal = Number(document.getElementById("calories").value) || 0;
    const goalProtein = Number(document.getElementById("protein_g").value) || 0;
    const goalBudget = Number(document.getElementById("budget_usd").value) || 0;
    const zip = normalizeZip(document.getElementById("zip_code").value);

    const cost = Number(totals.cost_usd || 0);
    const cal = Number(totals.calories || 0);
    const protein = Number(totals.protein_g || 0);

    const budgetPct = goalBudget > 0 ? (cost / goalBudget) * 100 : 0;
    const calPct = goalCal > 0 ? (cal / goalCal) * 100 : 0;
    const proteinPct = goalProtein > 0 ? (protein / goalProtein) * 100 : 0;

    const budgetState =
      budgetPct <= 100 ? "is-good" : budgetPct <= 110 ? "is-over" : "is-over";
    const calState = calPct >= 95 && calPct <= 105 ? "is-good" : calPct > 105 ? "is-over" : "";
    const proteinState =
      proteinPct >= 95 && proteinPct <= 110 ? "is-good" : proteinPct < 95 ? "" : "is-over";

    planTotals.innerHTML =
      kpiCardHtml(
        "Weekly cost",
        formatMoney(cost),
        "of " + formatMoney(goalBudget) + " budget",
        budgetPct,
        budgetState
      ) +
      kpiCardHtml(
        "Calories",
        String(Math.round(cal)),
        "goal " + Math.round(goalCal),
        calPct,
        calState
      ) +
      kpiCardHtml(
        "Protein",
        Math.round(protein) + " g",
        "goal " + Math.round(goalProtein) + " g",
        proteinPct,
        proteinState
      );

    setTopbarContext(formatMoney(cost) + " · ZIP " + zip);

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
          '<td class="num">' +
          row.grams +
          '</td><td class="num">' +
          formatMoney(row.cost_usd) +
          '</td><td class="num">' +
          row.calories +
          '</td><td class="num">' +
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
      show(savePlanBar, false);
      savePlanFeedback.textContent = "";
      savePlanFeedback.classList.remove("is-error");
      window.setTimeout(function () {
        showToast("Plan ready");
      }, 120);
      if (!savePlanNameInput.value.trim()) {
        const cost = (data.totals || {}).cost_usd;
        if (cost != null) {
          savePlanNameInput.placeholder = "e.g. Week at " + formatMoney(cost);
        }
      }
    } else {
      hide(successBadge);
      hide(savePlanBar);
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
    form.classList.remove("is-dimmed");
    showPlaceholder(true);
  }

  function foodCheckboxId(name) {
    return (
      "food-" +
      String(name)
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
    );
  }

  function formatStapleCategory(category) {
    const key = String(category || "other").toLowerCase();
    if (STAPLE_CATEGORY_LABEL[key]) {
      return STAPLE_CATEGORY_LABEL[key];
    }
    return key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, " ");
  }

  function categoryAccent(category) {
    const key = String(category || "other").toLowerCase();
    return STAPLE_CATEGORY_ACCENT[key] || STAPLE_CATEGORY_ACCENT.other;
  }

  function syncStapleRowState(row) {
    if (!row) {
      return;
    }
    const input = row.querySelector(".staple-row__input");
    if (!input) {
      return;
    }
    const on = input.checked;
    row.classList.toggle("is-on", on);
    row.setAttribute("aria-checked", on ? "true" : "false");
  }

  function syncAllStapleRowStates() {
    foodAllowlistEl.querySelectorAll(".staple-row").forEach(syncStapleRowState);
  }

  function onStapleRowChange(event) {
    syncStapleRowState(event.currentTarget.closest(".staple-row"));
    updateFoodSelectedCount();
  }

  function updateGroupMeta(group) {
    const meta = group.querySelector(".staple-category__count");
    if (!meta) {
      return;
    }
    const visibleRows = group.querySelectorAll(".staple-row:not(.is-hidden)");
    let selectedVisible = 0;
    visibleRows.forEach(function (row) {
      const box = row.querySelector('input[type="checkbox"][data-food-name]');
      if (box && box.checked) {
        selectedVisible += 1;
      }
    });
    if (!visibleRows.length) {
      meta.textContent = "";
      return;
    }
    meta.textContent = selectedVisible + " of " + visibleRows.length;
    group.classList.toggle("staple-category--partial", selectedVisible > 0 && selectedVisible < visibleRows.length);
    group.classList.toggle("staple-category--all", selectedVisible === visibleRows.length);
    group.classList.toggle("staple-category--none", selectedVisible === 0);
  }

  function updateFoodSelectedCount() {
    const boxes = foodAllowlistEl.querySelectorAll('input[type="checkbox"][data-food-name]');
    let selected = 0;
    boxes.forEach(function (box) {
      if (box.checked) {
        selected += 1;
      }
    });
    const total = boxes.length;
    const pct = total > 0 ? Math.round((selected / total) * 100) : 0;

    if (foodsSelectedCountEl) {
      foodsSelectedCountEl.textContent =
        selected === 0
          ? "No staples selected"
          : selected + " of " + total + " staples selected";
      foodsSelectedCountEl.classList.toggle("is-warning", selected === 0);
    }
    if (foodsProgressFill) {
      foodsProgressFill.style.width = pct + "%";
      foodsProgressFill.classList.toggle("is-warning", selected === 0);
    }

    foodAllowlistEl.querySelectorAll(".staple-category").forEach(updateGroupMeta);
  }

  function setCategoryChecks(categoryEl, checked) {
    categoryEl.querySelectorAll(".staple-row:not(.is-hidden)").forEach(function (row) {
      const box = row.querySelector('input[type="checkbox"][data-food-name]');
      if (box) {
        box.checked = checked;
      }
      syncStapleRowState(row);
    });
    updateFoodSelectedCount();
  }

  function applyFoodAllowlistFilter() {
    const query = (foodAllowlistSearch.value || "").trim().toLowerCase();
    let visibleRows = 0;

    foodAllowlistEl.querySelectorAll(".staple-row").forEach(function (row) {
      const name = (row.getAttribute("data-food-name") || "").toLowerCase();
      const categoryEl = row.closest(".staple-category");
      const category = categoryEl
        ? (categoryEl.getAttribute("data-category") || "").toLowerCase()
        : "";
      const haystack = name + " " + category + " " + formatStapleCategory(category).toLowerCase();
      const match = !query || haystack.indexOf(query) !== -1;
      row.classList.toggle("is-hidden", !match);
      if (match) {
        visibleRows += 1;
      }
    });

    foodAllowlistEl.querySelectorAll(".staple-category").forEach(function (group) {
      const anyVisible = group.querySelector(".staple-row:not(.is-hidden)");
      group.classList.toggle("is-hidden", !anyVisible);
      if (query && anyVisible) {
        group.open = true;
      }
      updateGroupMeta(group);
    });

    foodAllowlistEmpty.classList.toggle("hidden", visibleRows > 0 || !query);
    updateFoodSelectedCount();
  }

  function getSelectedAllowedFoods() {
    const names = [];
    foodAllowlistEl.querySelectorAll('input[type="checkbox"][data-food-name]').forEach(function (box) {
      if (box.checked) {
        names.push(box.getAttribute("data-food-name"));
      }
    });
    return names;
  }

  function setAllFoodChecks(checked) {
    foodAllowlistEl.querySelectorAll(".staple-row:not(.is-hidden)").forEach(function (row) {
      const box = row.querySelector('input[type="checkbox"][data-food-name]');
      if (box) {
        box.checked = checked;
      }
      syncStapleRowState(row);
    });
    updateFoodSelectedCount();
  }

  function setAllowlistControlsEnabled(enabled) {
    foodAllowlistSearch.disabled = !enabled;
    foodsSelectAllBtn.disabled = !enabled;
    foodsClearAllBtn.disabled = !enabled;
  }

  function buildFoodAllowlist(staples) {
    const byCategory = {};
    staples.forEach(function (item) {
      const cat = item.category || "Other";
      if (!byCategory[cat]) {
        byCategory[cat] = [];
      }
      byCategory[cat].push(item);
    });

    const categories = Object.keys(byCategory).sort(function (a, b) {
      return a.localeCompare(b);
    });

    foodAllowlistEl.innerHTML = "";
    foodAllowlistEl.setAttribute("aria-busy", "false");

    categories.forEach(function (category) {
      const group = document.createElement("details");
      group.className = "staple-category";
      group.setAttribute("data-category", category);
      group.open = false;

      const summary = document.createElement("summary");
      summary.className = "staple-category__summary";

      const summaryMain = document.createElement("div");
      summaryMain.className = "staple-category__summary-main";

      const dot = document.createElement("span");
      dot.className = "staple-category__dot";
      dot.style.backgroundColor = categoryAccent(category);
      dot.setAttribute("aria-hidden", "true");

      const title = document.createElement("span");
      title.className = "staple-category__title";
      title.textContent = formatStapleCategory(category);

      const meta = document.createElement("span");
      meta.className = "staple-category__count";

      summaryMain.appendChild(dot);
      summaryMain.appendChild(title);
      summaryMain.appendChild(meta);

      const catActions = document.createElement("div");
      catActions.className = "staple-category__quick";
      catActions.setAttribute("role", "group");
      catActions.setAttribute("aria-label", "Category selection");

      const allBtn = document.createElement("button");
      allBtn.type = "button";
      allBtn.className = "staple-category__quick-btn";
      allBtn.textContent = "All";
      allBtn.addEventListener("click", function (event) {
        event.preventDefault();
        event.stopPropagation();
        setCategoryChecks(group, true);
      });

      const noneBtn = document.createElement("button");
      noneBtn.type = "button";
      noneBtn.className = "staple-category__quick-btn";
      noneBtn.textContent = "None";
      noneBtn.addEventListener("click", function (event) {
        event.preventDefault();
        event.stopPropagation();
        setCategoryChecks(group, false);
      });

      catActions.appendChild(allBtn);
      catActions.appendChild(noneBtn);

      summary.appendChild(summaryMain);
      summary.appendChild(catActions);
      group.appendChild(summary);

      const list = document.createElement("div");
      list.className = "staple-category__list";

      byCategory[category]
        .sort(function (a, b) {
          return a.name.localeCompare(b.name);
        })
        .forEach(function (item) {
          const label = document.createElement("label");
          label.className = "staple-row is-on";
          label.setAttribute("data-food-name", item.name);
          label.setAttribute("role", "checkbox");
          label.setAttribute("aria-checked", "true");

          const text = document.createElement("span");
          text.className = "staple-row__name";
          text.textContent = item.name;

          const input = document.createElement("input");
          input.type = "checkbox";
          input.className = "staple-row__input";
          input.checked = true;
          input.setAttribute("data-food-name", item.name);
          input.id = foodCheckboxId(item.name);
          input.tabIndex = -1;
          input.addEventListener("change", onStapleRowChange);

          const check = document.createElement("span");
          check.className = "staple-check";
          check.setAttribute("aria-hidden", "true");

          label.appendChild(text);
          label.appendChild(input);
          label.appendChild(check);
          list.appendChild(label);
        });

      group.appendChild(list);
      foodAllowlistEl.appendChild(group);
    });

    setAllowlistControlsEnabled(true);
    foodAllowlistSearch.value = "";
    foodAllowlistEmpty.classList.add("hidden");
    updateFoodSelectedCount();
  }

  async function loadStaples() {
    try {
      const response = await fetch("/api/staples");
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Failed to load staples.");
      }
      buildFoodAllowlist(data.staples || []);
    } catch (err) {
      foodAllowlistEl.innerHTML =
        '<p class="staples-picker__loading">Could not load food list. Refresh the page or check that Flask is running.</p>';
      foodAllowlistEl.setAttribute("aria-busy", "false");
      setAllowlistControlsEnabled(false);
    }
  }

  foodsSelectAllBtn.addEventListener("click", function () {
    setAllFoodChecks(true);
  });

  foodsClearAllBtn.addEventListener("click", function () {
    setAllFoodChecks(false);
  });

  foodAllowlistSearch.addEventListener("input", applyFoodAllowlistFilter);

  function clearSavedPlansStatus() {
    savedPlansStatus.textContent = "";
    savedPlansStatus.classList.remove("is-error");
  }

  function setSavedPlansStatus(message, isError) {
    savedPlansStatus.textContent = message;
    savedPlansStatus.classList.toggle("is-error", !!isError);
  }

  function formatSavedPlanDate(iso) {
    if (!iso) {
      return "";
    }
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    } catch (e) {
      return iso;
    }
  }

  function applyConstraintsToForm(constraints) {
    if (!constraints) {
      return;
    }
    document.getElementById("calories").value = constraints.calories;
    document.getElementById("protein_g").value = constraints.protein_g;
    document.getElementById("budget_usd").value = constraints.budget_usd;
    document.getElementById("zip_code").value = constraints.zip_code || "";

    const ex = constraints.exclusions;
    if (Array.isArray(ex)) {
      document.getElementById("exclusions").value = ex.join(", ");
    } else {
      document.getElementById("exclusions").value = ex || "";
    }

    const allowedSet = {};
    (constraints.allowed_foods || []).forEach(function (name) {
      allowedSet[String(name).toLowerCase()] = true;
    });
    foodAllowlistEl.querySelectorAll('input[type="checkbox"][data-food-name]').forEach(function (box) {
      const name = box.getAttribute("data-food-name") || "";
      box.checked = !!allowedSet[name.toLowerCase()];
    });
    syncAllStapleRowStates();
    updateFoodSelectedCount();
    applyFoodAllowlistFilter();
  }

  function renderSavedPlansList(plans) {
    savedPlansList.setAttribute("aria-busy", "false");
    savedPlansList.innerHTML = "";

    if (!plans.length) {
      const empty = document.createElement("li");
      empty.className = "saved-plans-empty";
      empty.textContent = "No saved plans yet. Build a feasible plan, then save it.";
      savedPlansList.appendChild(empty);
      return;
    }

    plans.forEach(function (summary) {
      const li = document.createElement("li");
      li.className = "saved-plan-item";
      li.setAttribute("data-plan-id", String(summary.id));

      const main = document.createElement("div");
      main.className = "saved-plan-item-main";

      const title = document.createElement("p");
      title.className = "saved-plan-item-name";
      title.textContent = summary.name || "Weekly plan";

      const meta = document.createElement("p");
      meta.className = "saved-plan-item-meta";
      const totals = summary.totals || {};
      meta.textContent =
        formatSavedPlanDate(summary.created_at) +
        " · " +
        formatMoney(totals.cost_usd || 0) +
        " · " +
        (totals.calories || 0) +
        " cal · " +
        (totals.protein_g || 0) +
        " g protein";

      main.appendChild(title);
      main.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "saved-plan-item-actions";

      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "btn btn-primary saved-plan-btn";
      loadBtn.textContent = "Load";
      loadBtn.addEventListener("click", function () {
        loadSavedPlan(summary.id);
      });

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "btn btn-danger saved-plan-btn";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", function () {
        deleteSavedPlan(summary.id, summary.name);
      });

      actions.appendChild(loadBtn);
      actions.appendChild(deleteBtn);

      li.appendChild(main);
      li.appendChild(actions);
      savedPlansList.appendChild(li);
    });
  }

  async function refreshSavedPlansList() {
    try {
      const response = await fetch("/api/saved-plans");
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Could not load saved plans.");
      }
      renderSavedPlansList(data.plans || []);
    } catch (err) {
      savedPlansList.setAttribute("aria-busy", "false");
      savedPlansList.innerHTML = "";
      const empty = document.createElement("li");
      empty.className = "saved-plans-empty";
      empty.textContent = "Could not load saved plans.";
      savedPlansList.appendChild(empty);
    }
  }

  async function loadSavedPlan(planId) {
    clearSavedPlansStatus();
    hide(errorEl);
    try {
      const response = await fetch("/api/saved-plans/" + planId);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Load failed.");
      }

      lastPlanPayload = data.constraints;
      lastPlanResponse = data.plan;
      applyConstraintsToForm(data.constraints);
      savePlanNameInput.value = data.name || "";
      activatePlannerTab("goals");
      renderPlan(data.plan);
      hide(planPlaceholder);
      hide(planSkeleton);
      show(resultsEl, true);
      setSavedPlansStatus('Loaded "' + (data.name || "plan") + '".');
      showToast('Loaded "' + (data.name || "plan") + '"');

      if (window.matchMedia("(max-width: 820px)").matches) {
        resultsEl.scrollIntoView({
          behavior: prefersReducedMotion ? "auto" : "smooth",
          block: "start",
        });
      }
    } catch (err) {
      setSavedPlansStatus(err.message || "Could not load plan.", true);
    }
  }

  async function deleteSavedPlan(planId, planName) {
    const label = planName || "this plan";
    if (!window.confirm('Delete saved plan "' + label + '"?')) {
      return;
    }
    clearSavedPlansStatus();
    try {
      const response = await fetch("/api/saved-plans/" + planId, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Delete failed.");
      }
      await refreshSavedPlansList();
      setSavedPlansStatus("Plan deleted.");
    } catch (err) {
      setSavedPlansStatus(err.message || "Could not delete plan.", true);
    }
  }

  async function saveCurrentPlan() {
    savePlanFeedback.textContent = "";
    savePlanFeedback.classList.remove("is-error");
    if (!lastPlanPayload || !lastPlanResponse || !lastPlanResponse.feasible) {
      showToast("Build a feasible plan before saving.", true);
      return;
    }

    savePlanBtn.disabled = true;
    try {
      const response = await fetch("/api/saved-plans", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: savePlanNameInput.value.trim(),
          constraints: lastPlanPayload,
          plan: lastPlanResponse,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Save failed.");
      }
      savePlanNameInput.value = data.name || "";
      showToast("Plan saved");
      clearSavedPlansStatus();
      await refreshSavedPlansList();
    } catch (err) {
      showToast(err.message || "Could not save plan.", true);
    } finally {
      savePlanBtn.disabled = false;
    }
  }

  savePlanBtn.addEventListener("click", saveCurrentPlan);

  if (showDebugJson && rawJsonBlock) {
    rawJsonBlock.classList.remove("hidden");
  }

  initTabs();
  initGuide();
  initPresets();
  initMobileCta();
  loadStaples();
  refreshSavedPlansList();

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    hide(errorEl);

    setLoading(true);

    const allowed_foods = getSelectedAllowedFoods();
    if (!allowed_foods.length) {
      setLoading(false);
      activatePlannerTab("staples");
      showError("Select at least one staple to include in your plan.");
      return;
    }

    const payload = {
      calories: Number(document.getElementById("calories").value),
      protein_g: Number(document.getElementById("protein_g").value),
      budget_usd: Number(document.getElementById("budget_usd").value),
      zip_code: normalizeZip(document.getElementById("zip_code").value),
      exclusions: normalizeExclusions(document.getElementById("exclusions").value),
      allowed_foods: allowed_foods,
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

      lastPlanPayload = payload;
      lastPlanResponse = data;
      renderPlan(data);
      hide(planPlaceholder);
      hide(planSkeleton);
      show(resultsEl, true);

      if (window.matchMedia("(max-width: 820px)").matches) {
        resultsEl.scrollIntoView({
          behavior: prefersReducedMotion ? "auto" : "smooth",
          block: "start",
        });
      }
    } catch (err) {
      setLoading(false);
      showError("Could not reach the server. Is Flask running?");
    }
  });
})();