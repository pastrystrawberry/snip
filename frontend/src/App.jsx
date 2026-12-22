import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, authTokens, exportCsv, jsonBody, shortLink, startGoogleLogin } from "./api.js";

const icons = {
  home: "M3 10.5 12 3l9 7.5M5 9v11h14V9M9 20v-6h6v6",
  workspaces: "M3 7h8l2 2h8v11H3zM3 7V5h7l2 2",
  links: "M10 13a5 5 0 0 0 7.1 0l2-2a5 5 0 0 0-7.1-7.1l-1.1 1.1M14 11a5 5 0 0 0-7.1 0l-2 2a5 5 0 0 0 7.1 7.1l1.1-1.1",
  people: "M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M20 8v6M23 11h-6",
  plus: "M12 5v14M5 12h14",
  arrow: "M5 12h14M13 6l6 6-6 6",
  search: "m20 20-4.5-4.5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Z",
  copy: "M8 8V4h12v12h-4M4 8h12v12H4z",
  close: "m6 6 12 12M18 6 6 18",
  chart: "M3 3v18h18M8 15l4-4 4 4 5-7",
  logout: "M10 17l5-5-5-5M15 12H3M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7",
  globe: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20",
};

function Icon({ name, size = 18 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={icons[name]} />
    </svg>
  );
}

function ErrorMessage({ children }) {
  return children ? <div className="notice notice-error">{children}</div> : null;
}

function normalizeDomain(value) {
  const input = value.trim().toLowerCase().replace(/^@/, "");
  const emailDomain = input.match(/^[^@\s]+@([^@\s]+)$/);
  return emailDomain ? emailDomain[1] : input;
}

function AuthScreen({ onAuthenticated, googleRegistration, initialError }) {
  const resetTokenFromUrl = new URLSearchParams(window.location.search).get("reset_token") || "";
  const [mode, setMode] = useState(
    googleRegistration ? "google-register" : resetTokenFromUrl ? "reset" : "login",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [resetMethod, setResetMethod] = useState("otp");
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [googleRedirectUri, setGoogleRedirectUri] = useState("");
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    company_name: "",
    domain_name: "",
    reset_token: resetTokenFromUrl,
    new_password: "",
  });

  useEffect(() => {
    if (resetTokenFromUrl) {
      const url = new URL(window.location.href);
      url.searchParams.delete("reset_token");
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    }
  }, [resetTokenFromUrl]);

  useEffect(() => {
    let active = true;
    api("/auth/google/status")
      .then((status) => {
        if (active) {
          setGoogleEnabled(status.enabled);
          setGoogleRedirectUri(status.redirect_uri || "");
        }
      })
      .catch(() => {
        if (active) {
          setError("Can't connect to the Snip API. Start the backend on port 8000 and refresh this page.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!googleRegistration) return;
    const emailDomain = String(googleRegistration.email || "").split("@").pop() || "";
    setMode("google-register");
    setForm((current) => ({
      ...current,
      name: googleRegistration.name || "",
      email: googleRegistration.email || "",
      domain_name: emailDomain,
    }));
  }, [googleRegistration]);

  const change = (event) =>
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    const values = Object.fromEntries(new FormData(event.currentTarget).entries());
    try {
      if (mode === "google-register") {
        const result = await api(
          "/auth/google/complete-registration",
          {
            method: "POST",
            body: jsonBody({
              company_name: values.company_name,
              domain_name: normalizeDomain(String(values.domain_name || "")),
            }),
          },
          false,
        );
        authTokens.save(result);
        onAuthenticated();
      } else if (mode === "register") {
        const domain = normalizeDomain(String(values.domain_name || ""));
        const email = String(values.email || "").trim();
        const emailDomain = email.split("@").pop().toLowerCase();
        if (!domain || emailDomain !== domain) {
          setError(`Use a work email ending in @${domain || "your company domain"}.`);
          return;
        }
        await api(
          "/auth/register",
          {
            method: "POST",
            body: jsonBody({
              name: values.name,
              email,
              password: values.password,
              company_name: values.company_name,
              domain_name: domain,
            }),
          },
          false,
        );
        setMode("login");
        setNotice("Workspace created. Sign in with your new account.");
      } else if (mode === "forgot") {
        await api(
          "/auth/forgot-password",
          { method: "POST", body: jsonBody({ email: values.email, method: resetMethod }) },
          false,
        );
        if (resetMethod === "otp") {
          setMode("reset");
          setNotice("If the account exists, a reset code will be sent to your email.");
        } else {
          setMode("login");
          setNotice("If the account exists, password reset instructions will be sent.");
        }
      } else if (mode === "reset") {
        await api(
          "/auth/reset-password",
          {
            method: "POST",
            body: jsonBody({
              reset_token: values.reset_token,
              new_password: values.new_password,
            }),
          },
          false,
        );
        setMode("login");
        setNotice("Password reset. You can now sign in.");
      } else {
        const result = await api(
          "/auth/login",
          {
            method: "POST",
            body: jsonBody({
              email: String(values.email || "").trim(),
              password: values.password,
            }),
          },
          false,
        );
        authTokens.save(result);
        onAuthenticated();
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  };

  const isRegister = mode === "register";
  const isGoogleRegister = mode === "google-register";
  const heading =
    isGoogleRegister
      ? "Finish setting up your workspace"
      : mode === "register"
      ? "Create your workspace"
      : mode === "forgot"
        ? "Reset your password"
        : mode === "reset"
          ? "Choose a new password"
          : "Sign in to Snip";

  return (
    <main className="auth-page">
      <section className="auth-story">
        <Brand />
        <div className="auth-story-copy">
          <span className="eyebrow">A clearer way to share</span>
          <h1>Short links that work as hard as your team.</h1>
          <p>
            Create, organize, and understand every link in one simple workspace.
          </p>
          <div className="story-stat">
            <div className="story-stat-icon"><Icon name="chart" size={20} /></div>
            <div><strong>Every click, in context</strong><span>Insights for the links your team shares.</span></div>
          </div>
        </div>
        <div className="auth-story-footer">Thoughtful links. Better work.</div>
      </section>
      <section className="auth-form-wrap">
        <form className="auth-card" onSubmit={submit}>
          <div className="auth-mobile-brand"><Brand /></div>
          <span className="eyebrow">{isRegister || isGoogleRegister ? "Get started" : "Welcome back"}</span>
          <h2>{heading}</h2>
          <p className="muted">
            {isGoogleRegister
              ? "Add your company details to finish creating your Google-connected account."
              : isRegister
              ? "Set up Snip for your team. You’ll be the first admin."
              : mode === "login"
                ? "Use your work email to find your workspace."
                : mode === "forgot"
                  ? "Choose how you would like to receive reset instructions."
                  : form.reset_token.length > 6
                    ? "Choose a new password for your account."
                    : "Enter the six-digit code sent to your email."}
          </p>
          <ErrorMessage>{error || initialError}</ErrorMessage>
          {notice && <div className="notice notice-success">{notice}</div>}
          {isGoogleRegister && (
            <div className="notice notice-success">
              Signed in with Google as {googleRegistration?.email}.
            </div>
          )}
          {(isRegister || isGoogleRegister) && (
            <>
              {isRegister && <Field label="Your full name" name="name" value={form.name} onChange={change} autoComplete="name" required minLength={2} />}
              <Field label="Workspace name" name="company_name" value={form.company_name} onChange={change} required minLength={2} />
              <Field
                label="Company email domain"
                name="domain_name"
                value={form.domain_name}
                onChange={change}
                onBlur={() => setForm((current) => ({
                  ...current,
                  domain_name: normalizeDomain(current.domain_name),
                }))}
                placeholder="company.com or you@company.com"
                helper="Enter your domain only, or an email address and we’ll use its domain."
                required
                minLength={3}
              />
            </>
          )}
          {mode !== "reset" && !isGoogleRegister && (
            <Field label="Work email" name="email" type="email" value={form.email} onChange={change} autoComplete="email" required />
          )}
          {(mode === "login" || isRegister) && (
            <Field label="Password" name="password" type="password" value={form.password} onChange={change} autoComplete={isRegister ? "new-password" : "current-password"} required minLength={isRegister ? 8 : undefined} />
          )}
          {mode === "reset" && (
            <>
              {form.reset_token.length > 6
                ? <input type="hidden" name="reset_token" value={form.reset_token} />
                : <Field label="6-digit reset code" name="reset_token" value={form.reset_token} onChange={change} inputMode="numeric" maxLength={6} pattern="[0-9]{6}" required />}
              <Field label="New password" name="new_password" type="password" value={form.new_password} onChange={change} autoComplete="new-password" minLength={8} required />
            </>
          )}
          {mode === "forgot" && (
            <fieldset className="reset-method">
              <legend>Reset method</legend>
              <label>
                <input type="radio" name="reset_method" value="otp" checked={resetMethod === "otp"} onChange={() => setResetMethod("otp")} />
                Email me a one-time code
              </label>
              <label>
                <input type="radio" name="reset_method" value="link" checked={resetMethod === "link"} onChange={() => setResetMethod("link")} />
                Email me a reset link
              </label>
            </fieldset>
          )}
          {mode === "login" && googleEnabled && (
            <>
              <div className="auth-divider"><span>or</span></div>
              <button type="button" className="button button-secondary button-wide google-button" onClick={startGoogleLogin}>
                <span className="google-mark" aria-hidden="true">G</span>
                Continue with Google
              </button>
              {googleRedirectUri && (
                <p className="oauth-redirect-hint">
                  Google Console authorized redirect URI: <code>{googleRedirectUri}</code>
                </p>
              )}
            </>
          )}
          <button className="button button-primary button-wide" disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : isRegister ? "Create workspace" : isGoogleRegister ? "Complete registration" : mode === "forgot" ? resetMethod === "otp" ? "Send reset code" : "Send reset link" : "Save new password"}
            {mode === "login" && <Icon name="arrow" size={16} />}
          </button>
          {mode === "login" && (
            <button type="button" className="text-button auth-forgot" onClick={() => { setError(""); setMode("forgot"); }}>
              Forgot password?
            </button>
          )}
          <div className="auth-switch">
            {mode === "login" ? (
              <>New to Snip? <button type="button" className="text-button" onClick={() => { setError(""); setNotice(""); setMode("register"); }}>Create a workspace</button></>
            ) : (
              <button type="button" className="text-button" onClick={() => { setError(""); setNotice(""); setMode("login"); }}>Back to sign in</button>
            )}
          </div>
        </form>
      </section>
    </main>
  );
}

function Field({ label, helper, ...props }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input {...props} />
      {helper && <small className="field-hint">{helper}</small>}
    </label>
  );
}

function Brand() {
  return (
    <div className="brand-lockup">
      <span className="brand-mark">s/</span>
      <span>snip</span>
    </div>
  );
}

function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    const closeOnEscape = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div className="modal-heading">
          <div><span className="eyebrow">Snip workspace</span><h2 id="modal-title">{title}</h2></div>
          <button className="icon-button" aria-label="Close dialog" onClick={onClose}><Icon name="close" /></button>
        </div>
        {children}
      </section>
    </div>
  );
}

async function loadAllUrls() {
  const firstPage = await api("/urls/?page=1&limit=100");
  const pages = [firstPage.urls];
  const pageCount = Math.ceil(firstPage.total / firstPage.limit);

  for (let firstPageNumber = 2; firstPageNumber <= pageCount; firstPageNumber += 5) {
    const batch = Array.from(
      { length: Math.min(5, pageCount - firstPageNumber + 1) },
      (_, index) =>
        api(`/urls/?page=${firstPageNumber + index}&limit=100`),
    );
    pages.push(...(await Promise.all(batch)).map((page) => page.urls));
  }

  return pages.flat();
}

function App() {
  const [user, setUser] = useState(null);
  const [tenant, setTenant] = useState(null);
  const [workspaces, setWorkspaces] = useState([]);
  const [urls, setUrls] = useState([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [page, setPage] = useState("home");
  const [authLoading, setAuthLoading] = useState(
    Boolean(authTokens.access) || new URLSearchParams(window.location.search).has("reset_token") ||
      new URLSearchParams(window.location.search).has("oauth"),
  );
  const oauthHandled = useRef(false);
  const [googleRegistration, setGoogleRegistration] = useState(null);
  const [authError, setAuthError] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [search, setSearch] = useState("");
  const [modal, setModal] = useState("");
  const [editingUrl, setEditingUrl] = useState(null);
  const [analyticsUrl, setAnalyticsUrl] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [members, setMembers] = useState([]);
  const [tenantUsers, setTenantUsers] = useState([]);
  const [membersBusy, setMembersBusy] = useState(false);

  const canManageWorkspaces = ["admin", "coordinator"].includes(user?.role);
  const activeWorkspace = workspaces.find((item) => String(item.id) === String(workspaceId));
  const activeUrls = useMemo(
    () => urls.filter((item) => !workspaceId || String(item.workspace_id) === String(workspaceId)),
    [urls, workspaceId],
  );
  const filteredUrls = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return activeUrls;
    return activeUrls.filter((url) =>
      `${url.uid} ${url.original_url} ${url.id}`.toLowerCase().includes(needle),
    );
  }, [activeUrls, search]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [currentUser, currentTenant, currentWorkspaces, allUrls] = await Promise.all([
        api("/auth/me"),
        api("/tenants/"),
        api("/workspaces"),
        loadAllUrls(),
      ]);
      setUser(currentUser);
      setTenant(currentTenant);
      setWorkspaces(currentWorkspaces);
      setUrls(allUrls);
      setWorkspaceId((current) =>
        current && currentWorkspaces.some((item) => String(item.id) === String(current))
          ? current
          : currentWorkspaces[0] ? String(currentWorkspaces[0].id) : "",
      );
    } catch (requestError) {
      setError(requestError.message);
      if (!authTokens.access) setUser(null);
    } finally {
      setLoading(false);
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    if (oauthHandled.current) return;
    const url = new URL(window.location.href);
    const oauthStatus = url.searchParams.get("oauth");
    if (oauthStatus) {
      oauthHandled.current = true;
      url.searchParams.delete("oauth");
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    }

    if (oauthStatus === "complete") {
      setAuthLoading(true);
      api("/auth/google/session", { method: "POST" }, false)
        .then((tokens) => {
          authTokens.save(tokens);
          return loadData();
        })
        .catch((requestError) => {
          setAuthError(requestError.message);
          setAuthLoading(false);
        });
    } else if (oauthStatus === "register") {
      setAuthLoading(true);
      api("/auth/google/registration-session", {}, false)
        .then((registration) => {
          setGoogleRegistration(registration);
          setAuthLoading(false);
        })
        .catch((requestError) => {
          setAuthError(requestError.message);
          setAuthLoading(false);
        });
    } else if (oauthStatus === "error") {
      setAuthError("Google sign-in could not be completed. Please try again or sign in with your email.");
      setAuthLoading(false);
    } else if (url.searchParams.has("reset_token")) {
      authTokens.clear();
      setAuthLoading(false);
    } else if (authTokens.access) {
      void loadData();
    } else {
      setAuthLoading(false);
    }
  }, [loadData]);

  useEffect(() => {
    if (!toast) return undefined;
    const timeout = window.setTimeout(() => setToast(""), 3200);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  const reload = async () => {
    await loadData();
  };

  const openMembers = async (workspace) => {
    setWorkspaceId(String(workspace.id));
    setPage("people");
    setModal("");
    setMembersBusy(true);
    try {
      const [result, users] = await Promise.all([
        api(`/workspaces/${workspace.id}/members`),
        canManageWorkspaces ? api("/users/") : Promise.resolve([]),
      ]);
      setMembers(result);
      setTenantUsers(users);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMembersBusy(false);
    }
  };

  const loadMembers = async () => {
    if (!workspaceId) return;
    setMembersBusy(true);
    try {
      const [result, users] = await Promise.all([
        api(`/workspaces/${workspaceId}/members`),
        canManageWorkspaces ? api("/users/") : Promise.resolve([]),
      ]);
      setMembers(result);
      setTenantUsers(users);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMembersBusy(false);
    }
  };

  const signOut = async () => {
    try {
      if (authTokens.refresh) {
        await api("/auth/logout", {
          method: "POST",
          body: jsonBody({ refresh_token: authTokens.refresh }),
        });
      }
    } catch {
      // The local session is cleared even if the server session already expired.
    } finally {
      authTokens.clear();
      setUser(null);
      setTenant(null);
      setWorkspaces([]);
      setUrls([]);
      setMembers([]);
      setTenantUsers([]);
      setPage("home");
      setError("");
    }
  };

  const handleModalClose = () => {
    setModal("");
    setEditingUrl(null);
  };

  const showError = (requestError) => setError(requestError.message);

  if (authLoading) {
    return <div className="loading-screen"><Brand /><span className="spinner" />Loading your workspace…</div>;
  }
  if (!user) {
    return (
      <>
        <AuthScreen
          onAuthenticated={() => { setAuthLoading(true); void loadData(); }}
          googleRegistration={googleRegistration}
          initialError={authError}
        />
      </>
    );
  }

  const nav = [
    { id: "home", label: "Home", icon: "home" },
    { id: "workspaces", label: "Workspaces", icon: "workspaces" },
    { id: "links", label: "Links", icon: "links" },
    ...(activeWorkspace ? [{ id: "people", label: "People", icon: "people" }] : []),
  ];

  const title = page === "people" ? `People in ${activeWorkspace?.name || "workspace"}` :
    page === "links" ? "Links" :
      page === "workspaces" ? "Workspaces" : "Home";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-top">
          <Brand />
          {tenant && <div className="tenant-caption">{tenant.company_name} <span>·</span> @{tenant.domain_name}</div>}
        </div>
        <nav className="side-nav" aria-label="Main navigation">
          {nav.map((item) => (
            <button
              className={`nav-item ${page === item.id ? "active" : ""}`}
              key={item.id}
              onClick={() => { setPage(item.id); setError(""); setSearch(""); }}
            >
              <Icon name={item.icon} size={18} /><span>{item.label}</span>
              {item.id === "links" && <span className="nav-count">{urls.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="profile">
            <div className="avatar">{(user.name || user.email).slice(0, 1).toUpperCase()}</div>
            <div className="profile-info"><strong>{user.name}</strong><span className="role-pill">{user.role}</span></div>
          </div>
          <button className="nav-item signout-button" onClick={signOut}><Icon name="logout" /><span>Sign out</span></button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="mobile-brand"><Brand /></div>
          <div className="crumb">{tenant?.company_name} <span>·</span> {user.role}</div>
          <div className="topbar-right">
            {activeWorkspace && (
              <label className="workspace-picker">
                <span className="workspace-picker-label">WORKSPACE</span>
                <select value={workspaceId} onChange={(event) => { setWorkspaceId(event.target.value); setError(""); }}>
                  {workspaces.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                </select>
              </label>
            )}
          </div>
        </header>
        <nav className="mobile-nav" aria-label="Main navigation">
          {nav.map((item) => (
            <button
              className={`mobile-nav-item ${page === item.id ? "active" : ""}`}
              key={item.id}
              onClick={() => { setPage(item.id); setError(""); setSearch(""); }}
            >
              <Icon name={item.icon} size={16} /><span>{item.label}</span>
            </button>
          ))}
          <button className="mobile-nav-item" onClick={signOut}><Icon name="logout" size={16} /><span>Sign out</span></button>
        </nav>

        <div className="page-content">
          {error && <div className="page-error"><ErrorMessage>{error}</ErrorMessage><button className="icon-button" aria-label="Dismiss error" onClick={() => setError("")}><Icon name="close" size={16} /></button></div>}
          {loading && <div className="inline-loading"><span className="spinner" /> Syncing your workspace…</div>}
          {page === "home" && (
            <HomePage
              user={user}
              tenant={tenant}
              workspaces={workspaces}
              urls={urls}
              onCreateWorkspace={() => setModal("workspace")}
              onCreateLink={() => { setEditingUrl(null); setModal("link"); }}
              onOpenLinks={() => setPage("links")}
              onOpenWorkspaces={() => setPage("workspaces")}
              onAnalytics={(url) => { setAnalyticsUrl(url); setPage("analytics"); void fetchAnalytics(url); }}
              canManageWorkspaces={canManageWorkspaces}
              workspaceId={workspaceId}
              onWorkspaceChange={setWorkspaceId}
              onReload={reload}
            />
          )}
          {page === "workspaces" && (
            <WorkspacesPage
              workspaces={workspaces}
              urls={urls}
              canManage={canManageWorkspaces}
              onCreate={() => setModal("workspace")}
              onSelect={(id) => { setWorkspaceId(String(id)); setPage("links"); }}
              onPeople={openMembers}
              onEdit={(workspace) => { setWorkspaceId(String(workspace.id)); setModal(`edit-workspace:${workspace.id}`); }}
              onDelete={async (workspace) => {
                if (!window.confirm(`Permanently delete "${workspace.name}" and its associated data?`)) return;
                try {
                  await api(`/workspaces/${workspace.id}`, { method: "DELETE" });
                  setToast("Workspace deleted.");
                  await reload();
                } catch (requestError) { showError(requestError); }
              }}
            />
          )}
          {page === "links" && (
            <LinksPage
              urls={filteredUrls}
              allUrls={urls}
              workspaces={workspaces}
              workspaceId={workspaceId}
              search={search}
              onSearch={setSearch}
              onCreate={() => { setEditingUrl(null); setModal("link"); }}
              onEdit={(url) => { setEditingUrl(url); setModal("link"); }}
              onDeactivate={async (url) => {
                if (!window.confirm(`Deactivate ${shortLink(url.uid)}? It will stop redirecting.`)) return;
                try {
                  await api(`/urls/${encodeURIComponent(url.uid)}`, { method: "DELETE" });
                  setToast("Link deactivated.");
                  await reload();
                } catch (requestError) { showError(requestError); }
              }}
              onActivate={async (url) => {
                try {
                  await api(`/urls/${encodeURIComponent(url.uid)}`, {
                    method: "PATCH",
                    body: jsonBody({ is_active: true }),
                  });
                  setToast("Link reactivated.");
                  await reload();
                } catch (requestError) { showError(requestError); }
              }}
              onAnalytics={(url) => { setAnalyticsUrl(url); setPage("analytics"); void fetchAnalytics(url); }}
              onExport={() => exportCsv(filteredUrls, "snip-links.csv")}
              user={user}
            />
          )}
          {page === "people" && activeWorkspace && (
            <PeoplePage
              workspace={activeWorkspace}
              tenant={tenant}
              members={members}
              tenantUsers={tenantUsers}
              busy={membersBusy}
              user={user}
              onReload={loadMembers}
              onNotice={setToast}
              onError={setError}
              onCreateUser={async (data) => {
                const result = await api("/users/", { method: "POST", body: jsonBody(data) });
                let added = false;
                try {
                  await api(`/workspaces/${workspaceId}/members?user_id=${result.user_id}`, { method: "POST" });
                  added = true;
                } catch (requestError) { showError(requestError); }
                setToast(added ? "User created and added to the workspace." : "User created. Workspace access still needs to be added.");
                await loadMembers();
                return { ...result, added };
              }}
              onAddMember={async (id) => {
                try {
                  await api(`/workspaces/${workspaceId}/members?user_id=${encodeURIComponent(id)}`, { method: "POST" });
                  setToast("Person added to the workspace.");
                  await loadMembers();
                  return true;
                } catch (requestError) { showError(requestError); }
              }}
              onRemoveMember={async (member) => {
                if (member.id === user.id) return;
                if (!window.confirm(`Remove ${member.name} from this workspace?`)) return;
                try {
                  await api(`/workspaces/${workspaceId}/members/${member.id}`, { method: "DELETE" });
                  setToast("Person removed from the workspace.");
                  await loadMembers();
                } catch (requestError) { showError(requestError); }
              }}
            />
          )}
          {page === "analytics" && analyticsUrl && (
            <AnalyticsPage
              url={analyticsUrl}
              data={analytics}
              onBack={() => setPage("links")}
              onReload={() => fetchAnalytics(analyticsUrl)}
            />
          )}
        </div>
      </main>
      {modal === "workspace" && (
        <WorkspaceModal
          onClose={handleModalClose}
          onSave={async (data) => {
            try {
              await api("/workspaces", { method: "POST", body: jsonBody(data) });
              handleModalClose();
              setToast("Workspace created.");
              await reload();
            } catch (requestError) { showError(requestError); }
          }}
        />
      )}
      {modal.startsWith("edit-workspace:") && (
        <WorkspaceModal
          workspace={workspaces.find((item) => String(item.id) === modal.split(":")[1])}
          onClose={handleModalClose}
          onSave={async (data) => {
            const id = modal.split(":")[1];
            try {
              await api(`/workspaces/${id}`, { method: "PUT", body: jsonBody(data) });
              handleModalClose();
              setToast("Workspace updated.");
              await reload();
            } catch (requestError) { showError(requestError); }
          }}
        />
      )}
      {modal === "link" && (
        <LinkModal
          url={editingUrl}
          workspaces={workspaces}
          workspaceId={workspaceId}
          onClose={handleModalClose}
          onSave={async (data) => {
            try {
              if (editingUrl) {
                await api(`/urls/${encodeURIComponent(editingUrl.uid)}`, { method: "PATCH", body: jsonBody(data) });
                setToast("Link updated.");
              } else {
                const created = await api("/urls/", { method: "POST", body: jsonBody(data) });
                setToast(`Link created: ${shortLink(created.uid)}`);
              }
              handleModalClose();
              await reload();
            } catch (requestError) { showError(requestError); }
          }}
        />
      )}
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );

  async function fetchAnalytics(url) {
    setAnalytics(null);
    try {
      setAnalytics(await api(`/analytics/${url.id}`));
    } catch (requestError) {
      showError(requestError);
    }
  }
}

function PageHeading({ eyebrow, title, description, actions }) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        {description && <p className="muted">{description}</p>}
      </div>
      {actions && <div className="heading-actions">{actions}</div>}
    </div>
  );
}

function HomePage({ user, tenant, workspaces, urls, onCreateWorkspace, onCreateLink, onOpenLinks, onOpenWorkspaces, onAnalytics, canManageWorkspaces, workspaceId, onWorkspaceChange }) {
  const totalClicks = urls.reduce((sum, url) => sum + (url.clicks_count || 0), 0);
  const activeCount = urls.filter((url) => url.is_active).length;
  const recentUrls = [...urls].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)).slice(0, 5);
  const canCreateLinks = user.role !== "viewer";

  return (
    <>
      <PageHeading
        eyebrow={tenant?.company_name}
        title={`Welcome back, ${user.name?.split(" ")[0] || "there"}`}
        description={`Your team has ${workspaces.length} ${workspaces.length === 1 ? "workspace" : "workspaces"} and ${urls.length} links ready to share.`}
        actions={canManageWorkspaces && <button className="button button-primary" onClick={onCreateWorkspace}><Icon name="plus" /> New workspace</button>}
      />
      <section className="stat-grid">
        <StatCard label="Total links" value={urls.length} caption="Across your workspaces" icon="links" />
        <StatCard label="Active links" value={activeCount} caption="Currently sending visitors" icon="globe" />
        <StatCard label="Total clicks" value={totalClicks.toLocaleString()} caption="All-time tracked visits" icon="chart" />
        <StatCard label="Workspaces" value={workspaces.length} caption="Teams and campaigns" icon="workspaces" />
      </section>
      {workspaces.length === 0 ? (
        <EmptyState
          icon="workspaces"
          title="Start with a workspace"
          text={canManageWorkspaces ? "A workspace keeps links and teammates organized by team or campaign." : "Ask an admin or coordinator to add you to a workspace."}
          action={canManageWorkspaces && <button className="button button-primary" onClick={onCreateWorkspace}><Icon name="plus" /> Create workspace</button>}
        />
      ) : (
        <section className="content-grid home-grid">
          <div className="panel recent-panel">
            <div className="panel-heading">
              <div><h2>Recent links</h2><p className="muted">The latest links created by your team.</p></div>
              <button className="text-button" onClick={onOpenLinks}>All links <Icon name="arrow" size={15} /></button>
            </div>
            {recentUrls.length ? (
              <div className="recent-list">
                {recentUrls.map((url) => (
                  <button className="recent-row" key={url.id} onClick={() => onAnalytics(url)}>
                    <span className="short-code">{shortLink(url.uid)}</span>
                    <span className="recent-destination">{url.original_url}</span>
                    <span className="recent-clicks">{(url.clicks_count || 0).toLocaleString()} clicks</span>
                  </button>
                ))}
              </div>
            ) : (
              <EmptyState compact title="No links yet" text="Create a short link to see it here." action={<button className="text-button" onClick={onCreateLink}>Create your first link <Icon name="arrow" size={15} /></button>} />
            )}
          </div>
          <div className="panel workspace-panel">
            <div className="panel-heading"><div><h2>Your workspaces</h2><p className="muted">Jump into a team or campaign.</p></div><button className="text-button" onClick={onOpenWorkspaces}>View all <Icon name="arrow" size={15} /></button></div>
            <div className="workspace-mini-list">
              {workspaces.slice(0, 4).map((workspace) => {
                const count = urls.filter((url) => url.workspace_id === workspace.id).length;
                return (
                  <label className={`workspace-mini ${String(workspaceId) === String(workspace.id) ? "selected" : ""}`} key={workspace.id}>
                    <span className="workspace-dot" />
                    <span className="workspace-mini-name"><strong>{workspace.name}</strong><small>{count} {count === 1 ? "link" : "links"}</small></span>
                    <input type="radio" name="home-workspace" checked={String(workspaceId) === String(workspace.id)} onChange={() => onWorkspaceChange(String(workspace.id))} aria-label={`Select ${workspace.name}`} />
                  </label>
                );
              })}
            </div>
            {canCreateLinks && <button className="button button-secondary button-wide quick-create" onClick={onCreateLink} disabled={!workspaceId}><Icon name="plus" /> Shorten a link</button>}
          </div>
        </section>
      )}
    </>
  );
}

function StatCard({ label, value, caption, icon }) {
  return (
    <article className="stat-card">
      <div className="stat-top"><span>{label}</span><span className="stat-icon"><Icon name={icon} size={18} /></span></div>
      <strong className="stat-value">{value}</strong>
      <span className="stat-caption">{caption}</span>
    </article>
  );
}

function WorkspacesPage({ workspaces, urls, canManage, onCreate, onSelect, onPeople, onEdit, onDelete }) {
  return (
    <>
      <PageHeading
        eyebrow="Organize your work"
        title="Workspaces"
        description={canManage ? `You see every workspace in your organization. ${workspaces.length} total.` : `Workspaces you’ve been added to · ${workspaces.length} total.`}
        actions={canManage && <button className="button button-primary" onClick={onCreate}><Icon name="plus" /> New workspace</button>}
      />
      {workspaces.length === 0 ? (
        <EmptyState icon="workspaces" title="No workspaces yet" text={canManage ? "Create a workspace for a team or campaign." : "An admin or coordinator needs to add you to a workspace."} action={canManage && <button className="button button-primary" onClick={onCreate}><Icon name="plus" /> New workspace</button>} />
      ) : (
        <div className="workspace-grid">
          {workspaces.map((workspace, index) => {
            const count = urls.filter((url) => url.workspace_id === workspace.id).length;
            return (
              <article className="workspace-card" key={workspace.id}>
                <div className="workspace-card-top">
                  <div className={`workspace-illustration illustration-${index % 4}`}><Icon name="workspaces" size={22} /></div>
                  {canManage && (
                    <div className="inline-actions">
                      <button className="icon-button" onClick={() => onEdit(workspace)} title="Edit workspace" aria-label={`Edit ${workspace.name}`}><span className="pencil-icon">✎</span></button>
                      <button className="icon-button danger-hover" onClick={() => onDelete(workspace)} title="Delete workspace" aria-label={`Delete ${workspace.name}`}><Icon name="close" size={17} /></button>
                    </div>
                  )}
                </div>
                <button className="workspace-card-title" onClick={() => onSelect(workspace.id)}>{workspace.name}</button>
                <p>{workspace.description || "A focused place for links and collaboration."}</p>
                <div className="workspace-card-meta"><span><strong>{count}</strong> {count === 1 ? "link" : "links"}</span><span>Workspace #{workspace.id}</span></div>
                <div className="workspace-card-actions">
                  <button className="text-button" onClick={() => onSelect(workspace.id)}>Open links <Icon name="arrow" size={15} /></button>
                  <button className="text-button" onClick={() => onPeople(workspace)}>Manage people <Icon name="arrow" size={15} /></button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </>
  );
}

function LinksPage({ urls, allUrls, workspaces, workspaceId, search, onSearch, onCreate, onEdit, onDeactivate, onActivate, onAnalytics, onExport, user }) {
  const workspace = workspaces.find((item) => String(item.id) === String(workspaceId));
  const canEdit = (url) => user.role !== "viewer" && (url.user_id === user.id || ["admin", "coordinator"].includes(user.role));
  const canCreate = user.role !== "viewer";
  return (
    <>
      <PageHeading
        eyebrow={workspace?.name || "All workspaces"}
        title="Links"
        description={`Browse, manage, and measure your team’s short links.${workspace ? ` ${workspace.name} · ${allUrls.filter((url) => !workspaceId || String(url.workspace_id) === String(workspaceId)).length} links` : ""}`}
        actions={<><button className="button button-secondary" onClick={onExport} disabled={!urls.length}>Export CSV</button>{canCreate && <button className="button button-primary" onClick={onCreate} disabled={!workspaceId}><Icon name="plus" /> Create link</button>}</>}
      />
      <div className="table-toolbar">
        <label className="search-field"><Icon name="search" size={17} /><input placeholder="Search short links or destinations…" value={search} onChange={(event) => onSearch(event.target.value)} /></label>
        <span className="result-count">{urls.length} {urls.length === 1 ? "link" : "links"}</span>
      </div>
      {urls.length === 0 ? (
        <EmptyState icon="links" title={search ? "No links match that search" : "No links in this workspace yet"} text={search ? "Try another short code or destination URL." : "Create your first short link and start tracking clicks."} action={!search && <button className="button button-primary" onClick={onCreate}><Icon name="plus" /> Create link</button>} />
      ) : (
        <div className="table-panel">
          <div className="table-scroll">
            <table>
              <thead><tr><th>Short link</th><th>Destination URL</th><th>Clicks</th><th>Status</th><th>Created</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {urls.map((url) => (
                  <tr key={url.id}>
                    <td><button className="short-link-cell" onClick={() => onAnalytics(url)}>{shortLink(url.uid)}</button><small className="link-id">ID {url.id}</small></td>
                    <td><span className="destination-cell" title={url.original_url}>{url.original_url}</span></td>
                    <td className="click-cell">{(url.clicks_count || 0).toLocaleString()}</td>
                    <td><span className={`status-pill ${url.is_active ? "status-active" : "status-inactive"}`}><i />{url.is_active ? "Active" : "Inactive"}</span></td>
                    <td className="date-cell">{new Date(url.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}</td>
                    <td>
                      <div className="row-actions">
                        <button className="icon-button" title="View analytics" aria-label={`View analytics for ${url.uid}`} onClick={() => onAnalytics(url)}><Icon name="chart" size={17} /></button>
                        {canEdit(url) && url.is_active && <button className="icon-button" title="Edit link" aria-label={`Edit ${url.uid}`} onClick={() => onEdit(url)}><span className="pencil-icon">✎</span></button>}
                        {canEdit(url) && url.is_active && <button className="icon-button danger-hover" title="Deactivate link" aria-label={`Deactivate ${url.uid}`} onClick={() => onDeactivate(url)}><Icon name="close" size={17} /></button>}
                        {canEdit(url) && !url.is_active && <button className="icon-button" title="Reactivate link" aria-label={`Reactivate ${url.uid}`} onClick={() => onActivate(url)}><span className="reactivate-icon">↻</span></button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-footnote">Showing {urls.length} of {allUrls.length} links available to you</div>
        </div>
      )}
    </>
  );
}

function PeoplePage({ workspace, tenant, members, tenantUsers, busy, user, onReload, onNotice, onError, onCreateUser, onAddMember, onRemoveMember }) {
  const [memberId, setMemberId] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [newUser, setNewUser] = useState({ name: "", email: "", role: "member" });
  const [formError, setFormError] = useState("");
  const [createdCredentials, setCreatedCredentials] = useState(null);
  const isAdmin = user.role === "admin";
  const canManage = ["admin", "coordinator"].includes(user.role);
  const availableUsers = tenantUsers.filter((candidate) =>
    candidate.is_active && !members.some((member) => member.id === candidate.id),
  );
  const submitAdd = async (event) => {
    event.preventDefault();
    setFormError("");
    if (!memberId) return;
    if (await onAddMember(memberId.trim())) setMemberId("");
  };
  const submitCreate = async (event) => {
    event.preventDefault();
    setFormError("");
    const emailDomain = newUser.email.trim().split("@").pop().toLowerCase();
    if (emailDomain !== tenant.domain_name.toLowerCase()) {
      setFormError(`Use an email address ending in @${tenant.domain_name}.`);
      return;
    }
    try {
      const result = await onCreateUser(newUser);
      if (!result) return;
      setCreatedCredentials(result);
      setNewUser({ name: "", email: "", role: "member" });
      setShowCreate(false);
    } catch (requestError) {
      setFormError(requestError.message);
    }
  };

  return (
    <>
      <PageHeading
        eyebrow={workspace.name}
        title="People"
        description="Manage who can access links in this workspace."
        actions={<button className="button button-secondary" onClick={onReload}><span className={busy ? "spin-icon" : ""}>↻</span> Refresh</button>}
      />
      <div className="notice notice-info role-notice"><strong>Workspace roles</strong><span>People with access can view workspace links. Coordinators and admins can manage all links; members can manage their own.</span></div>
      <div className="people-layout">
        <section className="panel people-panel">
          <div className="panel-heading">
            <div><h2>Workspace access</h2><p className="muted">{members.length} {members.length === 1 ? "person" : "people"} can access {workspace.name}.</p></div>
            <span className="count-badge">{members.length}</span>
          </div>
          {busy ? <div className="inline-loading"><span className="spinner" /> Loading people…</div> : members.length ? (
            <div className="people-list">
              {members.map((member) => (
                <div className="person-row" key={member.id}>
                  <div className="avatar">{(member.name || member.email).slice(0, 1).toUpperCase()}</div>
                  <div className="person-info"><strong>{member.name}{member.id === user.id && <span className="you-label">you</span>}</strong><span>{member.email}</span></div>
                  <span className="member-role"><span className={`role-pill role-${member.role}`}>{member.role}</span><small>ID {member.id}</small></span>
                  {canManage && member.id !== user.id && <button className="text-button danger-text" onClick={() => onRemoveMember(member)}>Remove</button>}
                </div>
              ))}
            </div>
          ) : <EmptyState compact title="No people found" text="Refresh this workspace access list." />}
          {createdCredentials && (
            <div className="credential-reveal">
              <strong>{createdCredentials.email} {createdCredentials.added ? "was added" : "was created"}</strong>
              <span>This temporary password is shown only once. Copy it before leaving this page.</span>
              <code>{createdCredentials.temporary_password}</code>
              <button
                className="button button-secondary"
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(
                      `${createdCredentials.email}\n${createdCredentials.temporary_password}`,
                    );
                    onNotice("Sign-in email and temporary password copied.");
                  } catch {
                    onError("Could not copy sign-in details. Select and copy the email and password manually.");
                  }
                }}
              >
                <Icon name="copy" size={16} /> Copy sign-in details
              </button>
            </div>
          )}
        </section>
        {canManage ? <aside className="panel add-people-panel">
          <div className="panel-heading"><div><h2>Add someone</h2><p className="muted">Choose an active person in your organization.</p></div><span className="add-icon"><Icon name="people" /></span></div>
          <form onSubmit={submitAdd} className="stack-form">
            <label className="field"><span>Person</span><select name="member_id" value={memberId} onChange={(event) => setMemberId(event.target.value)} required disabled={!availableUsers.length}><option value="">{availableUsers.length ? "Select a person" : "No available people"}</option>{availableUsers.map((candidate) => <option value={candidate.id} key={candidate.id}>{candidate.name} · {candidate.email} · {candidate.role}</option>)}</select></label>
            {formError && <ErrorMessage>{formError}</ErrorMessage>}
            <button className="button button-primary button-wide" disabled={!availableUsers.length}><Icon name="plus" /> Add to workspace</button>
          </form>
          {isAdmin && (
            <div className="create-user-block">
              <div className="divider-label"><span>or</span></div>
              {!showCreate ? (
                <button className="button button-secondary button-wide" onClick={() => setShowCreate(true)}>Create a new user</button>
              ) : (
                <form onSubmit={submitCreate} className="stack-form">
                  <Field label="Full name" name="name" value={newUser.name} onChange={(event) => setNewUser({ ...newUser, name: event.target.value })} minLength={2} required />
                  <Field label="Work email" name="email" type="email" value={newUser.email} onChange={(event) => setNewUser({ ...newUser, email: event.target.value })} required />
                  <label className="field"><span>Role</span><select value={newUser.role} onChange={(event) => setNewUser({ ...newUser, role: event.target.value })}><option value="coordinator">Coordinator</option><option value="member">Member</option><option value="viewer">Viewer</option></select></label>
                  <p className="muted small-copy">A temporary password is created and shown once after saving.</p>
                  <div className="form-actions"><button type="button" className="button button-secondary" onClick={() => setShowCreate(false)}>Cancel</button><button className="button button-primary">Create &amp; add</button></div>
                </form>
              )}
            </div>
          )}
        </aside> : <aside className="panel add-people-panel read-only-note"><div className="panel-heading"><div><h2>Workspace access</h2><p className="muted">Only admins and coordinators can change workspace access.</p></div></div></aside>}
      </div>
    </>
  );
}

function AnalyticsPage({ url, data, onBack, onReload }) {
  const clicks = data?.clicks || [];
  const referrers = clicks.reduce((counts, click) => {
    if (!click.referrer) return counts;
    let source = click.referrer;
    try {
      source = new URL(source).hostname;
    } catch {
      // Keep the original value when a referrer is not a valid URL.
    }
    counts[source] = (counts[source] || 0) + 1;
    return counts;
  }, {});
  const firstReferrer = Object.entries(referrers).sort((a, b) => b[1] - a[1])[0]?.[0];
  let topSource = "—";
  if (firstReferrer) {
    try {
      topSource = new URL(firstReferrer).hostname;
    } catch {
      topSource = firstReferrer;
    }
  }
  const grouped = clicks.reduce((days, click) => {
    const key = new Date(click.clicked_at).toLocaleDateString(undefined, { month: "short", day: "numeric" });
    days[key] = (days[key] || 0) + 1;
    return days;
  }, {});
  const daily = Object.entries(grouped).slice(0, 14).reverse();
  const peak = Math.max(1, ...daily.map(([, value]) => value));

  return (
    <>
      <button className="back-link" onClick={onBack}>← Back to links</button>
      <PageHeading
        eyebrow="Link analytics"
        title={url.original_url}
        description={<span><span className="short-code">{shortLink(url.uid)}</span> <span className="muted">· Created {new Date(url.created_at).toLocaleDateString()}</span></span>}
        actions={<button className="button button-secondary" onClick={onReload}>Refresh analytics</button>}
      />
      <section className="analytics-summary">
        <StatCard label="Total clicks" value={(data?.total_clicks ?? url.clicks_count ?? 0).toLocaleString()} caption="Tracked redirects" icon="chart" />
        <StatCard label="Unique visitors" value="—" caption="Not provided by the API" icon="people" />
        <StatCard label="Top source" value={topSource} caption="Based on available referrers" icon="globe" />
      </section>
      <div className="content-grid analytics-grid">
        <section className="panel chart-panel">
          <div className="panel-heading"><div><h2>Clicks over time</h2><p className="muted">Daily click activity for this link.</p></div></div>
          {data ? daily.length ? (
            <div className="bar-chart" role="img" aria-label="Daily clicks bar chart">
              {daily.map(([day, count]) => <div className="bar-column" key={day}><span className="bar-value">{count}</span><div className="bar-track"><i style={{ height: `${Math.max(4, (count / peak) * 100)}%` }} /></div><span className="bar-label">{day}</span></div>)}
            </div>
          ) : <EmptyState compact title="No click data yet" text="When someone uses this short link, activity will appear here." />
            : <div className="inline-loading"><span className="spinner" /> Loading analytics…</div>}
        </section>
        <section className="panel link-info-panel">
          <div className="panel-heading"><div><h2>Link details</h2><p className="muted">A snapshot of this short link.</p></div></div>
          <dl className="detail-list">
            <div><dt>Short link</dt><dd className="short-code">{shortLink(url.uid)}</dd></div>
            <div><dt>Destination</dt><dd className="break-word">{url.original_url}</dd></div>
            <div><dt>Status</dt><dd><span className={`status-pill ${url.is_active ? "status-active" : "status-inactive"}`}><i />{url.is_active ? "Active" : "Inactive"}</span></dd></div>
            <div><dt>Total clicks</dt><dd>{(data?.total_clicks ?? url.clicks_count ?? 0).toLocaleString()}</dd></div>
          </dl>
          <QrCode uid={url.uid} />
        </section>
      </div>
    </>
  );
}

function QrCode({ uid }) {
  const [image, setImage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    let objectUrl = "";
    api(`/urls/${encodeURIComponent(uid)}/qr`)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImage(objectUrl);
      })
      .catch((requestError) => active && setError(requestError.message));
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [uid]);
  return (
    <div className="qr-block">
      <span className="eyebrow">QR code</span>
      {image ? <img src={image} alt={`QR code for ${shortLink(uid)}`} /> : error ? <span className="muted small-copy">{error}</span> : <span className="spinner" />}
      {image && <a className="text-button" href={image} download={`${uid}-qr.svg`}>Download SVG</a>}
    </div>
  );
}

function WorkspaceModal({ workspace, onClose, onSave }) {
  const [name, setName] = useState(workspace?.name || "");
  const [description, setDescription] = useState(workspace?.description || "");
  const [busy, setBusy] = useState(false);
  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    await onSave({ name, description: description || null });
    setBusy(false);
  };
  return (
    <Modal title={workspace ? "Edit workspace" : "New workspace"} onClose={onClose}>
      <p className="muted modal-intro">A workspace groups links for one team or campaign.</p>
      <form className="stack-form" onSubmit={submit}>
        <Field label="Workspace name" name="workspace_name" value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={255} placeholder="e.g. Diwali Campaign" required autoFocus />
        <label className="field"><span>Description <em>Optional</em></span><textarea rows="3" maxLength={1000} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="What is this workspace for?" /></label>
        <div className="form-actions"><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={busy}>{busy ? "Saving…" : workspace ? "Save changes" : "Create workspace"}</button></div>
      </form>
    </Modal>
  );
}

function LinkModal({ url, workspaces, workspaceId, onClose, onSave }) {
  const [originalUrl, setOriginalUrl] = useState(url?.original_url || "");
  const [customAlias, setCustomAlias] = useState(url?.is_custom_alias ? url.uid : "");
  const [selectedWorkspace, setSelectedWorkspace] = useState(String(url?.workspace_id || workspaceId || ""));
  const [expiresAt, setExpiresAt] = useState(url?.expires_at ? new Date(url.expires_at).toISOString().slice(0, 16) : "");
  const [rateLimitEnabled, setRateLimitEnabled] = useState(false);
  const [maxRequests, setMaxRequests] = useState("10");
  const [rateLimitWindow, setRateLimitWindow] = useState("60");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setFormError("");
    try {
      const destination = new URL(originalUrl);
      if (!["http:", "https:"].includes(destination.protocol)) {
        setFormError("Destination URLs must use http:// or https://.");
        return;
      }
    } catch {
      setFormError("Enter a complete destination URL, including https://.");
      return;
    }
    setBusy(true);
    const payload = url
      ? { original_url: originalUrl }
      : {
          original_url: originalUrl,
          workspace_id: Number(selectedWorkspace),
          ...(customAlias.trim() ? { custom_alias: customAlias.trim() } : {}),
          ...(expiresAt ? { expires_at: new Date(expiresAt).toISOString() } : {}),
          rate_limit_enabled: rateLimitEnabled,
          max_requests: Number(maxRequests),
          rate_limit_window: Number(rateLimitWindow),
        };
    await onSave(payload);
    setBusy(false);
  };

  return (
    <Modal title={url ? "Edit link" : "Create a short link"} onClose={onClose}>
      <p className="muted modal-intro">{url ? "Update where this short link sends visitors." : "Shorten a destination and keep it organized in a workspace."}</p>
      <form className="stack-form" onSubmit={submit}>
        <Field label="Destination URL" name="original_url" type="url" value={originalUrl} onChange={(event) => setOriginalUrl(event.target.value)} placeholder="https://example.com/your-page" required autoFocus />
        {!url && (
          <>
            <label className="field"><span>Workspace</span><select value={selectedWorkspace} onChange={(event) => setSelectedWorkspace(event.target.value)} required>{workspaces.map((workspace) => <option value={workspace.id} key={workspace.id}>{workspace.name}</option>)}</select></label>
            <Field label="Custom alias" name="custom_alias" value={customAlias} onChange={(event) => setCustomAlias(event.target.value)} minLength={3} maxLength={50} pattern="[a-zA-Z0-9_-]+" placeholder="Optional · letters, numbers, _ or -" />
            <Field label="Expiration date" name="expires_at" type="datetime-local" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} />
            <section className="rate-limit-setting" aria-labelledby="rate-limit-heading">
              <label className="rate-limit-toggle">
                <input
                  type="checkbox"
                  checked={rateLimitEnabled}
                  onChange={(event) => setRateLimitEnabled(event.target.checked)}
                />
                <span>
                  <strong id="rate-limit-heading">Limit link visits</strong>
                  <small>Cap requests from each visitor using a sliding window.</small>
                </span>
              </label>
              {rateLimitEnabled && (
                <div className="rate-limit-fields">
                  <Field
                    label="Maximum requests"
                    name="max_requests"
                    type="number"
                    min="1"
                    max="10000"
                    value={maxRequests}
                    onChange={(event) => setMaxRequests(event.target.value)}
                    required
                  />
                  <Field
                    label="Window (seconds)"
                    name="rate_limit_window"
                    type="number"
                    min="1"
                    max="86400"
                    value={rateLimitWindow}
                    onChange={(event) => setRateLimitWindow(event.target.value)}
                    required
                  />
                </div>
              )}
            </section>
          </>
        )}
        {formError && <ErrorMessage>{formError}</ErrorMessage>}
        <div className="form-actions"><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={busy || !selectedWorkspace}>{busy ? "Saving…" : url ? "Save changes" : "Create link"}</button></div>
      </form>
    </Modal>
  );
}

function EmptyState({ icon, title, text, action, compact = false }) {
  return (
    <div className={`empty-state ${compact ? "empty-compact" : ""}`}>
      {!compact && <div className="empty-icon"><Icon name={icon || "links"} size={22} /></div>}
      <strong>{title}</strong>
      {text && <p>{text}</p>}
      {action}
    </div>
  );
}

export default App;
