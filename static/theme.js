// Light and dark theme. Loaded in <head>, before the page paints, to avoid a flash.
(() => {
  const KEY = "onetrainer-theme";
  const COLORS = { light: "#f6f6f9", dark: "#0f0f14" };
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let chosen = null; // Keeps the choice for this page if storage is blocked.

  function saved() {
    try {
      const value = localStorage.getItem(KEY);
      return value === "light" || value === "dark" ? value : chosen;
    } catch {
      return chosen;
    }
  }

  function apply(theme) {
    root.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", COLORS[theme]);
    const label = `Switch to ${theme === "dark" ? "light" : "dark"} theme`;
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      button.setAttribute("aria-label", label);
      button.title = label;
    });
  }

  const preferred = () => saved() || (system.matches ? "dark" : "light");

  apply(preferred());
  document.addEventListener("DOMContentLoaded", () => apply(preferred()));
  document.addEventListener("click", (event) => {
    if (!event.target.closest("[data-theme-toggle]")) return;
    chosen = root.dataset.theme === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(KEY, chosen);
    } catch {}
    apply(chosen);
  });
  system.addEventListener?.("change", () => apply(preferred()));
  window.addEventListener("storage", (event) => {
    if (event.key === KEY) apply(preferred());
  });
  // A page restored by the Back button may predate a theme change.
  window.addEventListener("pageshow", () => apply(preferred()));
})();
