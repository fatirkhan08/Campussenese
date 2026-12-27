import React from "react";
import "./login-preview.css";

export default function LoginPreview() {
  return <main className="preview-shell">
    <section className="preview-art" aria-label="CampusSense illustration">
      <div className="preview-brand"><span className="preview-mark">C</span> CampusSense</div>
      <div className="art-content">
        <p className="preview-kicker">SMART CAMPUS</p>
        <h1>Classroom insights,<br />at a glance.</h1>
        <p>Explore occupancy, device activity and energy estimates in one workspace.</p>
        <svg className="campus-art" viewBox="0 0 440 240" role="img" aria-label="Illustration of a campus building">
          <defs><pattern id="windows" width="35" height="34" patternUnits="userSpaceOnUse">
            <rect x="7" y="7" width="19" height="19" rx="3" fill="#68c6b4" opacity=".7" />
          </pattern></defs>
          <circle cx="344" cy="47" r="30" fill="#9ce1c9" opacity=".8" />
          <path d="M20 214H420" stroke="#8ed7c3" strokeWidth="3" />
          <rect x="56" y="98" width="115" height="115" rx="5" fill="#21645f" />
          <rect x="56" y="98" width="115" height="115" rx="5" fill="url(#windows)" />
          <rect x="269" y="98" width="115" height="115" rx="5" fill="#21645f" />
          <rect x="269" y="98" width="115" height="115" rx="5" fill="url(#windows)" />
          <path d="M155 77L220 37L285 77Z" fill="#a4e2cc" />
          <rect x="166" y="77" width="108" height="136" rx="4" fill="#3a8679" />
          <rect x="174" y="84" width="92" height="80" fill="url(#windows)" />
          <path d="M207 213V177Q220 164 233 177V213Z" fill="#a4e2cc" />
          <path d="M36 213V181M401 213V176" stroke="#8ed7c3" strokeWidth="4" />
          <circle cx="36" cy="176" r="13" fill="#4da994" /><circle cx="401" cy="171" r="16" fill="#4da994" />
        </svg>
      </div>
      <small>CampusSense · Dashboard preview</small>
    </section>
    <section className="preview-form-area">
      <div className="preview-card">
        <p className="preview-kicker">WORKSPACE ACCESS</p>
        <h2>Welcome back</h2>
        <p className="preview-description">Sign in to your CampusSense workspace.</p>
        <div className="preview-fields" aria-label="Visual preview of sign-in fields">
          <label>Email address<input disabled placeholder="you@campus.edu" /></label>
          <label>Password<input disabled type="password" placeholder="••••••••" /></label>
          <button disabled>Sign in</button>
        </div>
        <p className="preview-disclaimer">Visual preview only. Sign-in is not connected.</p>
        <a className="preview-back" href="/">← Back to dashboard</a>
      </div>
    </section>
  </main>;
}
