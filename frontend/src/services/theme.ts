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

export function initializeThemePreference(): void {
  let preference: ThemePreference = "system";

  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    if (stored === "light" || stored === "dark" || stored === "system") {
      preference = stored;
    }
  } catch {
    // Use the system preference.
  }

  applyThemePreference(preference, false);
}
