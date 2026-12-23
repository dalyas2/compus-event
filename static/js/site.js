(function () {
  "use strict";

  const root = document.documentElement;

  /* Light and dark theme */
  const themeButton = document.querySelector("[data-theme-toggle]");
  function showThemeIcon() {
    const isDark = root.dataset.bsTheme === "dark";
    themeButton.querySelector("i").className = isDark ? "bi bi-sun" : "bi bi-moon-stars";
  }
  if (themeButton) {
    showThemeIcon();
    themeButton.addEventListener("click", function () {
      const theme = root.dataset.bsTheme === "dark" ? "light" : "dark";
      root.dataset.bsTheme = theme;
      try {
        localStorage.setItem("theme", theme);
      } catch (error) {
        /* The choice still applies to this page. */
      }
      showThemeIcon();
    });
  }

  /* Ask before actions that cannot be undone */
  const dialog = document.getElementById("confirm-dialog");
  if (dialog && typeof dialog.showModal === "function") {
    let pendingForm = null;
    document.addEventListener("submit", function (event) {
      const form = event.target;
      if (!form.dataset.confirm || form.dataset.confirmed) return;
      event.preventDefault();
      pendingForm = form;
      dialog.querySelector("#confirm-text").textContent = form.dataset.confirm;
      dialog.showModal();
    });
    dialog.querySelector("[data-confirm-yes]").addEventListener("click", function () {
      dialog.close();
      if (!pendingForm) return;
      pendingForm.dataset.confirmed = "1";
      pendingForm.requestSubmit();
    });
    dialog.querySelector("[data-confirm-no]").addEventListener("click", function () {
      dialog.close();
    });
  }

  /* Printing and sharing */
  document.querySelectorAll("[data-print]").forEach(function (button) {
    button.addEventListener("click", function () {
      window.print();
    });
  });
  document.querySelectorAll("[data-share]").forEach(function (button) {
    button.addEventListener("click", async function () {
      const url = location.origin + location.pathname;
      const label = button.querySelector("span");
      try {
        if (navigator.share) {
          await navigator.share({ title: document.title, url: url });
        } else {
          await navigator.clipboard.writeText(url);
          label.textContent = "پیوند کپی شد";
          setTimeout(function () {
            label.textContent = "اشتراک‌گذاری";
          }, 2500);
        }
      } catch (error) {
        if (error.name !== "AbortError") window.prompt("پیوند رویداد:", url);
      }
    });
  });

  /*
   * Jalali date fields. The original Gregorian input stays in the form and is
   * what the server receives, so the form also works without JavaScript.
   */
  const MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
  ];
  const DAY = 86400000;
  const persian = new Intl.DateTimeFormat("en-u-ca-persian-nu-latn", {
    year: "numeric", month: "numeric", day: "numeric", timeZone: "UTC",
  });
  const pad = (number) => String(number).padStart(2, "0");
  const fa = (text) => String(text).replace(/\d/g, (digit) => "۰۱۲۳۴۵۶۷۸۹"[digit]);

  function toJalali(date) {
    const parts = {};
    persian.formatToParts(date).forEach(function (part) {
      parts[part.type] = parseInt(part.value, 10);
    });
    return [parts.year, parts.month, parts.day];
  }

  function toGregorian(year, month, day) {
    const dayOfYear = (month <= 6 ? (month - 1) * 31 : 186 + (month - 7) * 30) + day - 1;
    const estimate = Date.UTC(year + 621, 2, 21) + dayOfYear * DAY;
    for (const shift of [0, -1, 1, -2, 2]) {
      const date = new Date(estimate + shift * DAY);
      if (toJalali(date).join() === [year, month, day].join()) return date;
    }
    return null; // for example 30 Esfand outside a leap year
  }

  function makeSelect(label, options, required) {
    const select = document.createElement("select");
    select.className = "form-select";
    select.setAttribute("aria-label", label);
    select.required = required;
    select.append(new Option(label, ""));
    options.forEach(([value, text]) => select.append(new Option(text, value)));
    return select;
  }

  const range = (from, to, step) =>
    Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, index) => from + index * step);

  document.querySelectorAll('input[type="datetime-local"]').forEach(function (input) {
    const name = document.querySelector(`label[for="${input.id}"]`).textContent.trim();
    const required = input.required;
    const stored = input.value ? new Date(input.value.slice(0, 16) + "Z") : null;
    const thisYear = toJalali(new Date())[0];
    const storedYear = stored ? toJalali(stored)[0] : thisYear;
    const minutes = range(0, 55, 5);
    if (stored && !minutes.includes(stored.getUTCMinutes())) {
      minutes.push(stored.getUTCMinutes());
      minutes.sort((a, b) => a - b);
    }

    const day = makeSelect("روز", range(1, 31, 1).map((n) => [n, fa(n)]), required);
    const month = makeSelect("ماه", MONTHS.map((text, index) => [index + 1, text]), required);
    const year = makeSelect(
      "سال",
      range(Math.min(thisYear, storedYear), Math.max(thisYear, storedYear) + 3, 1).map((n) => [n, fa(n)]),
      required
    );
    const hour = makeSelect("ساعت", range(0, 23, 1).map((n) => [n, fa(pad(n))]), required);
    const minute = makeSelect("دقیقه", minutes.map((n) => [n, fa(pad(n))]), required);
    const selects = [day, month, year, hour, minute];
    if (stored) {
      const [y, m, d] = toJalali(stored);
      day.value = d;
      month.value = m;
      year.value = y;
      hour.value = stored.getUTCHours();
      minute.value = stored.getUTCMinutes();
    }

    function sync() {
      const filled = selects.filter((select) => select.value !== "").length;
      day.setCustomValidity("");
      if (filled === 0) {
        input.value = "";
        return;
      }
      if (filled < selects.length) {
        input.value = "";
        day.setCustomValidity("روز، ماه، سال، ساعت و دقیقه را کامل انتخاب کنید.");
        return;
      }
      const date = toGregorian(+year.value, +month.value, +day.value);
      if (!date) {
        input.value = "";
        day.setCustomValidity("این روز در ماه انتخاب‌شده وجود ندارد.");
        return;
      }
      input.value =
        `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}` +
        `T${pad(hour.value)}:${pad(minute.value)}`;
    }

    const group = document.createElement("div");
    group.className = "jalali-field";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", name);
    group.append(...selects);
    group.addEventListener("change", sync);
    input.required = false;
    input.hidden = true;
    input.after(group);
  });

  /* Filters apply as soon as they change; typing still needs the button or Enter */
  document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
    form.addEventListener("change", function (event) {
      if (event.target.type !== "search") form.requestSubmit();
    });
    // Empty values only make the address longer.
    form.addEventListener("formdata", function (event) {
      Array.from(event.formData.entries()).forEach(function ([key, value]) {
        if (value === "") event.formData.delete(key);
      });
    });
  });

  /* Success messages leave on their own; errors stay until closed */
  document.querySelectorAll('.site-alert[data-message-level="success"]').forEach(function (alert) {
    setTimeout(function () {
      bootstrap.Alert.getOrCreateInstance(alert).close();
    }, 6000);
  });

  /* Show or hide passwords */
  document.querySelectorAll('.auth-form input[type="password"]').forEach(function (input) {
    const wrap = document.createElement("div");
    wrap.className = "password-field";
    input.before(wrap);
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-label", "نمایش گذرواژه");
    button.innerHTML = '<i class="bi bi-eye" aria-hidden="true"></i>';
    wrap.append(input, button);
    button.addEventListener("click", function () {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-label", show ? "پنهان کردن گذرواژه" : "نمایش گذرواژه");
      button.firstChild.className = show ? "bi bi-eye-slash" : "bi bi-eye";
    });
  });

  /* Live card preview beside the event form */
  const preview = document.querySelector("[data-event-preview]");
  if (preview) {
    const form = document.querySelector("form.event-form");
    const card = preview.querySelector("[data-preview-card]");
    const show = (key, text) => {
      preview.querySelector(`[data-preview="${key}"]`).textContent = text;
    };
    const classes = {
      WORKSHOP: "category-workshop",
      SEMINAR: "category-seminar",
      COMPETITION: "category-competition",
      SCIENTIFIC_VISIT: "category-visit",
      OTHER: "category-other",
    };
    const weekday = new Intl.DateTimeFormat("fa-IR", { weekday: "long", timeZone: "UTC" });
    const update = function () {
      const fields = form.elements;
      const category = fields.category;
      const styleName = classes[category.value] || "category-other";
      card.className = "event-card " + styleName;
      const image = card.querySelector("[data-preview-image]");
      image.src = image.dataset.scenes + styleName.replace("category-", "") + "-1.svg";
      card.querySelector(".date-leaf").className = "date-leaf " + styleName;
      show("category", category.value ? category.selectedOptions[0].text : "دسته‌بندی");
      show("title", fields.title.value || "عنوان رویداد");
      show("location", fields.location.value || "مکان");
      show("capacity", fields.capacity.value ? fa(fields.capacity.value) + " جای خالی" : "ظرفیت");
      const start = fields.start_time.value ? new Date(fields.start_time.value + "Z") : null;
      const jalali = start ? toJalali(start) : null;
      show("weekday", start ? weekday.format(start) : "روز");
      show("day", jalali ? fa(jalali[2]) : "؟");
      show("month", jalali ? MONTHS[jalali[1] - 1] : "ماه");
      show("time", start ? fa(fields.start_time.value.slice(11, 16)) : "ساعت");
    };
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    update();
    preview.hidden = false;
  }

  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Countdown to the start; the server's plain text stays without JavaScript */
  document.querySelectorAll("[data-countdown]").forEach(function (element) {
    const start = new Date(element.dataset.countdown).getTime();
    const units = [["روز", 86400], ["ساعت", 3600], ["دقیقه", 60], ["ثانیه", 1]];
    const cells = units.map(function ([label]) {
      const cell = document.createElement("span");
      const number = document.createElement("b");
      cell.append(number, label);
      return [cell, number];
    });
    let timer = 0;
    function tick() {
      let left = Math.floor((start - Date.now()) / 1000);
      if (left <= 0) {
        clearInterval(timer);
        element.textContent = "آغاز شد";
        return;
      }
      units.forEach(function ([, size], index) {
        const value = fa(pad(Math.floor(left / size)));
        left %= size;
        if (cells[index][1].textContent !== value) cells[index][1].textContent = value;
      });
    }
    if (start <= Date.now()) return;
    element.replaceChildren(...cells.map(([cell]) => cell));
    element.classList.add("is-live");
    element.setAttribute("aria-hidden", "true");
    tick();
    timer = setInterval(tick, 1000);
  });

  /* Light follows the pointer across patterned surfaces */
  if (matchMedia("(hover: hover)").matches) {
    document.addEventListener("pointermove", function (event) {
      const surface = event.target.closest && event.target.closest("[data-spotlight], [data-light], .event-card");
      if (!surface) return;
      const target = surface.matches(".event-card") ? surface.querySelector("[data-light]") : surface;
      if (!target) return;
      const box = target.getBoundingClientRect();
      target.style.setProperty("--x", `${event.clientX - box.left}px`);
      target.style.setProperty("--y", `${event.clientY - box.top}px`);
    }, { passive: true });
  }

  /* Agenda: pointing at or focusing a row shows its event beside the list */
  document.querySelectorAll("[data-agenda]").forEach(function (agenda) {
    const rows = Array.from(agenda.querySelectorAll(".agenda__list a"));
    const panels = agenda.querySelectorAll(".agenda__panel");
    let current = 0;
    let timer = 0;
    function show(index) {
      current = index;
      rows.forEach((row, position) => row.classList.toggle("is-active", position === index));
      panels.forEach((panel, position) => panel.classList.toggle("is-active", position === index));
    }
    function stop() {
      clearInterval(timer);
    }
    rows.forEach(function (row, index) {
      row.addEventListener("pointerenter", () => show(index));
      row.addEventListener("focus", () => show(index));
    });
    agenda.addEventListener("pointerenter", stop);
    agenda.addEventListener("focusin", stop);
    if (!calm && rows.length > 1) {
      timer = setInterval(() => show((current + 1) % rows.length), 6000);
    }
  });

  /*
   * Live regions: links and GET forms inside [data-live] fetch the page and
   * replace only the named parts. Any failure falls back to normal navigation.
   */
  let request = null;
  async function loadLive(url, selectors, remember) {
    if (request) request.abort();
    request = new AbortController();
    const parts = selectors.split(",").map((selector) => document.querySelector(selector.trim()));
    parts.forEach((part) => part && part.setAttribute("aria-busy", "true"));
    try {
      const response = await fetch(url, { signal: request.signal });
      if (!response.ok) throw new Error(String(response.status));
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      selectors.split(",").forEach(function (selector) {
        document.querySelector(selector.trim()).replaceWith(page.querySelector(selector.trim()));
      });
      if (remember) history.replaceState(null, "", url);
      applyView();
    } catch (error) {
      if (error.name !== "AbortError") location.href = url;
    }
  }
  document.querySelectorAll("[data-live]").forEach(function (region) {
    const remember = region.dataset.live !== "#mini-month";
    document.addEventListener("click", function (event) {
      const link = event.target.closest(region.dataset.liveLinks);
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      const form = region.querySelector("form[data-autosubmit]");
      if (link.matches("[data-live-clear]") && form) {
        form.querySelector('[type="search"]').value = "";
        form.querySelector('[name="category"][value=""]').checked = true;
        form.querySelectorAll("select").forEach((select) => { select.selectedIndex = 0; });
        form.querySelector('[type="checkbox"]').checked = false;
      }
      loadLive(link.href, region.dataset.live, remember);
      if (link.closest(".event-pagination")) region.scrollIntoView({ behavior: calm ? "auto" : "smooth" });
    });
    region.addEventListener("submit", function (event) {
      if (!event.target.matches("form[data-autosubmit]")) return;
      event.preventDefault();
      const query = new URLSearchParams(new FormData(event.target)).toString();
      loadLive(location.pathname + (query ? "?" + query : ""), region.dataset.live, remember);
    });
    let typing = 0;
    region.addEventListener("input", function (event) {
      if (event.target.type !== "search") return;
      clearTimeout(typing);
      typing = setTimeout(() => event.target.form.requestSubmit(), 350);
    });
  });

  /* Cards or rows, remembered on this device */
  function applyView() {
    let view = "grid";
    try {
      view = localStorage.getItem("event-view") || "grid";
    } catch (error) {
      /* The default view still works. */
    }
    const results = document.getElementById("results");
    if (!results) return;
    results.classList.toggle("is-rows", view === "rows");
    results.querySelectorAll("[data-view]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    });
  }
  applyView();
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-view]");
    if (!button) return;
    try {
      localStorage.setItem("event-view", button.dataset.view);
    } catch (error) {
      return;
    }
    applyView();
  });

  /* Mini calendar: choosing a day filters the list beside it */
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-day], [data-day-reset]");
    if (!button) return;
    const month = button.closest("[data-month]");
    const chosen = button.getAttribute("aria-pressed") === "true" ? "" : button.dataset.day || "";
    month.querySelectorAll("[data-day]").forEach(function (day) {
      day.setAttribute("aria-pressed", String(day.dataset.day === chosen));
    });
    month.querySelectorAll("[data-day-event]").forEach(function (row) {
      row.hidden = Boolean(chosen) && row.dataset.dayEvent !== chosen;
    });
    month.querySelector("[data-day-reset]").hidden = !chosen;
  });
})();
