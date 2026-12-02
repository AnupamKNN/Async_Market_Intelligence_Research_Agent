import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { ArrowLeft, Camera, Check, LoaderCircle, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import "./AccountPages.css";

function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "U";
}

async function resizeAvatar(file: File): Promise<string> {
  if (!file.type.startsWith("image/")) throw new Error("Choose an image file.");
  if (file.size > 8 * 1024 * 1024) throw new Error("Choose an image smaller than 8 MB.");
  const source = await createImageBitmap(file);
  const scale = Math.min(1, 512 / Math.max(source.width, source.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(source.width * scale));
  canvas.height = Math.max(1, Math.round(source.height * scale));
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Your browser could not process this image.");
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  source.close();
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((value) => value ? resolve(value) : reject(new Error("Unable to prepare image.")), "image/webp", 0.82),
  );
  if (blob.size > 512 * 1024) throw new Error("Image could not be compressed below 512 KB. Choose another image.");
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Unable to read selected image."));
    reader.readAsDataURL(blob);
  });
}

export default function ProfilePage() {
  const { user, updateProfile } = useAuth();
  const fileRef = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(user?.display_name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [avatar, setAvatar] = useState<string | null>(user?.avatar_data_url ?? null);
  const [avatarChanged, setAvatarChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function handleAvatarChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError("");
    try {
      setAvatar(await resizeAvatar(file));
      setAvatarChanged(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to process image.");
    }
    event.target.value = "";
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await updateProfile({
        display_name: name.trim(),
        email: email.trim(),
        ...(avatarChanged ? { avatar_data_url: avatar } : {}),
      });
      setAvatarChanged(false);
      setSuccess("Profile updated successfully.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update profile.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="account-page">
      <header className="account-page-header">
        <Link to="/workspace" className="account-back"><ArrowLeft size={16} /> Back to workspace</Link>
        <span className="account-brand">MarketLens AI <small>ACCOUNT</small></span>
      </header>
      <section className="account-page-content">
        <div className="account-page-eyebrow">YOUR ACCOUNT</div>
        <h1>Profile</h1>
        <p className="account-page-description">Manage the personal details displayed in your workspace.</p>

        <form className="account-card account-profile-form" onSubmit={(event) => void handleSubmit(event)}>
          <div className="account-avatar-editor">
            {avatar ? <img src={avatar} alt="Profile avatar" /> : <span>{initials(name)}</span>}
            <button type="button" className="account-avatar-edit" onClick={() => fileRef.current?.click()} aria-label="Change profile picture"><Camera size={15} /></button>
            <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(event) => void handleAvatarChange(event)} />
          </div>
          <div className="account-avatar-copy"><strong>Profile picture</strong><span>PNG, JPG or WebP · maximum 512 KB after resizing</span></div>
          <label className="account-field"><span>Full name</span><input value={name} onChange={(event) => setName(event.target.value)} maxLength={100} required autoComplete="name" /></label>
          <label className="account-field"><span>Email address</span><input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required autoComplete="email" /></label>
          <p className="account-field-note"><UserRound size={14} /> Changing your email updates the sign-in address for future sessions.</p>
          {error && <div className="account-alert error" role="alert">{error}</div>}
          {success && <div className="account-alert success" role="status">{success}</div>}
          <div className="account-form-actions"><button type="submit" className="account-primary-button" disabled={busy}>{busy ? <LoaderCircle className="account-spin" size={15} /> : <Check size={15} />} Save profile</button></div>
        </form>
      </section>
    </main>
  );
}
