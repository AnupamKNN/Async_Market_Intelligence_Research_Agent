export type ThemePreference = "light" | "dark" | "system";

export const THEME_STORAGE_KEY = "market-intelligence:theme";

export function applyThemePreference(
  preference: ThemePreference,
  persist = true,
): void {
  document.documentElement.dataset.theme = preference;

  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, preference);
    } catch {
      // The preference remains active for this session.
    }
  }
}

export function getThemePreference(): ThemePreference {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    if (stored === "light" || stored === "dark" || stored === "system") {
      return stored;
    }
  } catch {
    // Fall through to system preference.
  }
  return "system";
}

export function initializeThemePreference(): void {
  applyThemePreference(getThemePreference(), false);
}
