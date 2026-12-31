/** The choice is saved here, and public/theme.js applies it before the next page is drawn. */

export type Theme = "system" | "light" | "dark";

const systemIsDark = () => matchMedia("(prefers-color-scheme: dark)");

export function readTheme(): Theme {
  try {
    const saved = localStorage.getItem("theme");
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(theme: Theme): void {
  const dark = theme === "dark" || (theme === "system" && systemIsDark().matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#08080c" : "#eceef3");
}

export function saveTheme(theme: Theme): void {
  try {
    if (theme === "system") localStorage.removeItem("theme");
    else localStorage.setItem("theme", theme);
  } catch {
    // Storage can be blocked. The choice then lasts until the page closes.
  }
  applyTheme(theme);
}

export function followSystemTheme(): void {
  applyTheme(readTheme());
  systemIsDark().addEventListener("change", () => applyTheme(readTheme()));
}
