import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Check, Eye, EyeOff, KeyRound, LoaderCircle, Monitor, Moon, Sun, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { settingsApi, type ProviderKeysResponse, type ProviderCredential } from "../services/settings";
import { applyThemePreference, getThemePreference, type ThemePreference } from "../services/theme";
import "./AccountPages.css";

export default function SettingsPage() {
  const [theme, setTheme] = useState<ThemePreference>(getThemePreference());
  const [keys, setKeys] = useState<ProviderKeysResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [keyDrafts, setKeyDrafts] = useState<Record<ProviderCredential, string>>({ groq: "", openai: "" });
  const [showKeys, setShowKeys] = useState<Record<ProviderCredential, boolean>>({ groq: false, openai: false });
  const [busyProvider, setBusyProvider] = useState<ProviderCredential | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refreshKeys = async () => {
    setLoading(true);
    try {
      setKeys(await settingsApi.providerKeys());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load provider settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    settingsApi.providerKeys()
      .then((value) => { if (active) setKeys(value); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load provider settings.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function selectTheme(value: ThemePreference) {
    setTheme(value);
    applyThemePreference(value);
  }

  async function saveKey(event: FormEvent<HTMLFormElement>, provider: ProviderCredential) {
    event.preventDefault();
    const value = keyDrafts[provider].trim();
    if (!value) return;
    setBusyProvider(provider);
    setError("");
    setNotice("");
    try {
      await settingsApi.saveProviderKey(provider, value);
      setKeyDrafts((current) => ({ ...current, [provider]: "" }));
      await refreshKeys();
      setNotice(`${provider === "groq" ? "Groq" : "OpenAI"} API key saved. It will be used for your research jobs.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save API key.");
    } finally {
      setBusyProvider(null);
    }
  }

  async function removeKey(provider: ProviderCredential) {
    setBusyProvider(provider);
    setError("");
    setNotice("");
    try {
      await settingsApi.removeProviderKey(provider);
      await refreshKeys();
      setNotice(`${provider === "groq" ? "Groq" : "OpenAI"} key removed. You will need to add a personal key again before using this cloud provider.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to remove API key.");
    } finally {
      setBusyProvider(null);
    }
  }

  return (
    <main className="account-page">
      <header className="account-page-header">
        <Link to="/workspace" className="account-back"><ArrowLeft size={16} /> Back to workspace</Link>
        <span className="account-brand">MarketLens AI <small>SETTINGS</small></span>
      </header>
      <section className="account-page-content">
        <div className="account-page-eyebrow">PREFERENCES</div>
        <h1>Settings</h1>
        <p className="account-page-description">Configure your AI providers and personalize the workspace appearance.</p>

        <section className="account-card account-settings-section">
          <div className="account-section-heading"><span className="account-section-icon"><Sun size={18} /></span><div><h2>Appearance</h2><p>Choose how MarketLens AI looks on this device.</p></div></div>
          <div className="account-theme-options" role="group" aria-label="Theme preference">
            {([ ["light", "Light", Sun], ["dark", "Dark", Moon], ["system", "System", Monitor] ] as const).map(([value, label, Icon]) => (
              <button type="button" key={value} className={`account-theme-option ${theme === value ? "selected" : ""}`} onClick={() => selectTheme(value)} aria-pressed={theme === value}>
                <Icon size={18} /><strong>{label}</strong><span>{value === "system" ? "Follow device" : `${label} appearance`}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="account-card account-settings-section">
          <div className="account-section-heading"><span className="account-section-icon"><KeyRound size={18} /></span><div><h2>AI provider API keys</h2><p>Use your own provider account for research and model discovery.</p></div></div>
          <div className="account-security-note">Keys are encrypted before being saved. They are never returned to the browser in full. Groq and OpenAI require your own saved API key before their models can be loaded or used for research.</div>
          {loading && <div className="account-loading"><LoaderCircle className="account-spin" size={16} /> Loading provider settings...</div>}
          {(["groq", "openai"] as const).map((provider) => {
            const configured = keys?.[provider].configured ?? false;
            const label = provider === "groq" ? "Groq" : "OpenAI";
            return (
              <form className="account-provider-form" key={provider} onSubmit={(event) => void saveKey(event, provider)}>
                <div className="account-provider-heading"><div><strong>{label}</strong><span>{configured ? `Connected ${keys?.[provider].key_hint ?? ""}` : "Not configured"}</span></div><span className={`account-provider-status ${configured ? "configured" : ""}`}>{configured ? "Configured" : "Optional"}</span></div>
                <div className="account-key-input-row">
                  <input type={showKeys[provider] ? "text" : "password"} value={keyDrafts[provider]} onChange={(event) => setKeyDrafts((current) => ({ ...current, [provider]: event.target.value }))} placeholder={configured ? "Enter a new key to replace the saved key" : `Paste your ${label} API key`} autoComplete="off" spellCheck={false} />
                  <button type="button" className="account-icon-button" onClick={() => setShowKeys((current) => ({ ...current, [provider]: !current[provider] }))} aria-label={showKeys[provider] ? "Hide API key" : "Show API key"}>{showKeys[provider] ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                  <button type="submit" className="account-primary-button" disabled={busyProvider !== null || !keyDrafts[provider].trim()}>{busyProvider === provider ? <LoaderCircle className="account-spin" size={15} /> : <Check size={15} />} Save</button>
                  {configured && <button type="button" className="account-danger-button" onClick={() => void removeKey(provider)} disabled={busyProvider !== null} aria-label={`Remove ${label} API key`}><Trash2 size={15} /></button>}
                </div>
              </form>
            );
          })}
        </section>
        {error && <div className="account-alert error" role="alert">{error}</div>}
        {notice && <div className="account-alert success" role="status">{notice}</div>}
      </section>
    </main>
  );
}
