/* Forage galley — client for the editorial review app.
   No build step, no dependencies: this ships as-is to the host. */

const state = {
  session: { role: "public", can_write: false, can_admin: false, label: "",
             severities: [], kinds: [], statuses: [] },
  book: null,          // { book_id, title, author, chapters: [...] }
  media: null,
  selectionKey: null,
  chapter: null,       // rendered chapter view + comments
  evidenceParagraphs: null, // normalized current text, indexed without changing stored IDs
  filters: { unsupported: false, compressed: false, diagnostic: false, commented: false, query: "" },
  current: null,       // draft_para index the keyboard is on
  composerFor: null,   // draft_para the composer is open on
  scopeComposer: null, // "book" or "chapter"
  composerQuote: "",
};

const el = {
  main: document.getElementById("main"),
  rail: document.getElementById("rail"),
  layout: document.getElementById("layout"),
  topbarBook: document.getElementById("topbar-book"),
  bookTitle: document.getElementById("book-title"),
  bookAuthor: document.getElementById("book-author"),
  sessionBtn: document.getElementById("session-btn"),
  usersBtn: document.getElementById("users-btn"),
  themeBtn: document.getElementById("theme-btn"),
  helpBtn: document.getElementById("help-btn"),
  toasts: document.getElementById("toasts"),
  tip: document.getElementById("selection-tip"),
  tipBtn: document.getElementById("selection-comment"),
  signin: document.getElementById("signin-dialog"),
  signinForm: document.getElementById("signin-form"),
  signinUsername: document.getElementById("signin-username"),
  signinPassword: document.getElementById("signin-password"),
  signinError: document.getElementById("signin-error"),
  help: document.getElementById("help-dialog"),
};

/* ------------------------------------------------------------------ util */

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { detail = (await res.json()).detail || detail; } catch { /* keep status */ }
    const error = new Error(detail);
    error.status = res.status;
    throw error;
  }
  return res.status === 204 ? null : res.json();
}

function contributionNotice() {
  return h("p", {class: "contribution-notice"},
    "Your contributions are shared under CC BY 4.0 and must follow our ",
    h("a", {href: "/terms#contributions", target: "_blank", rel: "noopener"}, "Terms of Use and acceptable use policy"), ".");
}

let pendingTerms = null;
async function ensureContributionTerms() {
  if (state.session?.contribution_terms?.accepted) return;
  if (pendingTerms) return pendingTerms;
  pendingTerms = (async () => {
    // Read the current version and account before showing an agreement.
    await loadSession();
    if (!state.session.can_write) throw new Error('Sign in before submitting a review.');
    const terms = state.session.contribution_terms;
    if (terms.accepted) return;
    await new Promise((resolve, reject) => {
      let accepted = false;
      const dialog = h('dialog', {class: 'sheet terms-sheet', 'aria-labelledby': 'terms-heading'});
      const checkbox = h('input', {type: 'checkbox', required: true});
      const error = h('p', {class: 'sheet-error', role: 'alert'});
      const submit = h('button', {class: 'btn primary', type: 'submit'}, 'Agree and continue');
      const form = h('form', {onsubmit: async event => {
        event.preventDefault();
        if (!checkbox.checked || submit.disabled) return;
        submit.disabled = true;
        try {
          state.session.contribution_terms = await api('/api/account/contribution-terms', {
            method: 'POST', body: {version: terms.version, accepted: true}
          });
          accepted = true;
          dialog.close();
        } catch (err) { error.textContent = err.message; submit.disabled = false; }
      }},
      h('h2', {id: 'terms-heading'}, 'Before you contribute'),
      h('p', {}, 'You retain your copyright and expressly license your new review contributions to Abridged Too Far and everyone else under CC BY 4.0, allowing sharing, adaptation and commercial use with attribution. This license is irrevocable while its conditions are met.'),
      h('p', {}, 'Contribute only material you have authority to share. Follow the acceptable use policy: no harassment, infringement, private information, spam or attacks on the site.'),
      h('p', {}, h('a', {href: terms.url, target: '_blank', rel: 'noopener'}, 'Read the full Terms of Use'),
        ` (version ${terms.version}). `,
        h('a', {href: 'https://creativecommons.org/licenses/by/4.0/', target: '_blank', rel: 'noopener'}, 'Read CC BY 4.0')),
      h('label', {class: 'terms-check'}, checkbox,
        'I agree to the Terms of Use, expressly grant the CC BY 4.0 copyright license for my contributions, and agree to the acceptable use policy.'),
      error, h('menu', {}, h('button', {class: 'btn ghost', type: 'button', onclick: () => dialog.close()}, 'Cancel'), submit));
      dialog.append(form);
      dialog.addEventListener('close', () => {
        dialog.remove();
        if (accepted) resolve();
        else reject(new Error('Contribution cancelled. Your draft is still available.'));
      }, {once: true});
      document.body.append(dialog);
      dialog.showModal();
    });
  })();
  try { await pendingTerms; } finally { pendingTerms = null; }
}

async function contributionApi(path, options) {
  await ensureContributionTerms();
  try { return await api(path, options); }
  catch (err) {
    if (err.status !== 428) throw err;
    // A newly deployed terms version can invalidate a previously accepted tab.
    await loadSession();
    await ensureContributionTerms();
    return api(path, options);
  }
}

function toast(message, kind = "") {
  const node = h("div", { class: `toast ${kind}` }, message);
  el.toasts.append(node);
  setTimeout(() => node.remove(), 4200);
}

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

function labelize(value) { return String(value || "").replace(/[-_]/g, " "); }

function relTime(seconds) {
  const delta = Date.now() / 1000 - seconds;
  if (delta < 90) return "just now";
  if (delta < 3600) return `${Math.round(delta / 60)}m ago`;
  if (delta < 86400) return `${Math.round(delta / 3600)}h ago`;
  return `${Math.round(delta / 86400)}d ago`;
}

function displayTime(value) {
  if (value === null || value === undefined || value === "") return "";
  const numeric = Number(value);
  if (Number.isFinite(numeric) && numeric > 0) return relTime(numeric);
  const parsed = Date.parse(value);
  if (Number.isFinite(parsed)) return relTime(parsed / 1000);
  return String(value);
}

/* --------------------------------------------------------------- routing */

function route() {
  const match = location.pathname.match(/^\/(?:b|release)\/([^/]+)/);
  const params = new URLSearchParams(location.search);
  const para = params.get("p");
  const source = params.get("s");
  return {
    bookId: match ? decodeURIComponent(match[1]) : null,
    segmentId: params.get("c"),
    channel: location.pathname.startsWith("/release/") ? "release" : "review",
    revision: params.get("revision"),
    view: params.get("view"),
    // URL indices stay zero-based for existing links; visible numbers start at 1.
    draftPara: para === null || para === "" ? null : Number(para),
    sourcePara: source === null || source === "" ? null : Number(source),
  };
}

function selectionQuery() {
  const current = route();
  const query = new URLSearchParams();
  if (current.channel === "release") query.set("channel", "release");
  const revision = state.book?.publication_revision || current.revision;
  if (revision) query.set("revision", revision);
  return `?${query}`;
}

function bookRoute(extra = {}) {
  const current = route();
  const query = new URLSearchParams(extra);
  const revision = state.book?.publication_revision || current.revision;
  if (revision) query.set("revision", revision);
  return `/${current.channel === "release" ? "release" : "b"}/${encodeURIComponent(current.bookId)}?${query}`;
}

function publicationNav() {
  const book = state.book;
  const readingQuery = new URLSearchParams();
  if (book.publication_revision) readingQuery.set('revision', book.publication_revision);
  const edition = book.publication_channel === "release" ? "Public release"
    : book.publication_channel === "revision" ? "Published revision" : "Review edition";
  return h("section", { class: "publication-nav" },
    h("div", {class: "publication-primary"},
      h("a", { class: "btn small", href: `/read/${encodeURIComponent(book.book_id)}?${readingQuery}` }, "Reading view"),
      h("a", { class: "btn small", href: bookRoute(), "data-route": true }, "Review text")),
    h("details", {class: "edition-tools"}, h("summary", {}, "Editions & downloads"),
      h("div", {class: "edition-options"},
        h("p", { class: "revision-label" }, `${edition} · ${book.publication_revision ? book.publication_revision.slice(0, 12) : "local artifacts"}`),
        h("a", { class: "btn small", href: bookRoute({ view: "media" }), "data-route": true }, "Audio & graphic novel"),
        h("a", { class: "btn small", href: `/release/${encodeURIComponent(book.book_id)}`, "data-route": true }, "Current public release"),
        h("a", { class: "btn small", href: `/b/${encodeURIComponent(book.book_id)}`, "data-route": true }, "Current review edition"),
        (book.downloads || []).map(item => h("a", { class: "download-link", href: item.url, download: true }, `Download ${item.path}`)))));
}

function go(path, replace = false) {
  history[replace ? "replaceState" : "pushState"]({}, "", path);
  render();
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-route]");
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  go(link.getAttribute("href"));
});
window.addEventListener("popstate", render);

/* --------------------------------------------------------------- session */

let sessionVersion = 0;
let sessionChangePending = false;
let returningSession = null;

function renderSessionControls() {
  const who = state.session.label ? ` · ${state.session.label}` : "";
  el.sessionBtn.textContent = state.session.can_admin
    ? `Admin${who}`
    : state.session.can_write ? `Reviewer${who}` : "Sign in to comment";
  el.sessionBtn.title = state.session.can_write ? "Your account" : "Sign in to comment";
  el.sessionBtn.setAttribute("aria-label", el.sessionBtn.textContent + (state.session.can_write ? ", your account" : ""));
  el.sessionBtn.disabled = sessionChangePending;
  el.usersBtn.hidden = !state.session.can_admin;
}

function setSession(session) {
  // A late read must never overwrite a more recent sign-in or sign-out.
  sessionVersion++;
  state.session = session;
  renderSessionControls();
}

async function loadSession() {
  if (sessionChangePending) return;
  const version = ++sessionVersion;
  const session = await api("/api/session", {cache: "no-store"});
  if (version === sessionVersion) setSession(session);
}

async function changeSession(method, body) {
  sessionChangePending = true;
  sessionVersion++;
  renderSessionControls();
  try {
    // Both mutation endpoints return the complete session. No second request
    // is needed before the header and review controls can reflect the change.
    setSession(await api("/api/session", {method, body}));
  } finally {
    sessionChangePending = false;
    renderSessionControls();
  }
}

function sessionIdentity() {
  return `${state.session.user_id || ""}:${state.session.role}`;
}

async function refreshReturningSession() {
  if (document.visibilityState === "hidden" || sessionChangePending || returningSession) return;
  returningSession = (async () => {
    const before = sessionIdentity();
    try { await loadSession(); }
    catch { return; } // A temporary network failure does not mean signed out.
    if (before === sessionIdentity()) return;
    document.querySelectorAll(".account-sheet[open]").forEach(dialog => dialog.close());
    if (state.session.can_write && el.signin.open) el.signin.close();
    // Returning from another tab must not discard an unfinished contribution.
    if (document.querySelector("dialog[open], .composer, .scope-composer, .media-composer textarea")) {
      toast("Your sign-in changed. Your unsent text is still here.");
      return;
    }
    await render();
  })();
  try { await returningSession; } finally { returningSession = null; }
}

window.addEventListener("focus", refreshReturningSession);
document.addEventListener("visibilitychange", refreshReturningSession);
window.addEventListener("pageshow", event => { if (event.persisted) refreshReturningSession(); });

el.sessionBtn.addEventListener("click", async () => {
  if (state.session.can_write) {
    showAccount();
    return;
  }
  el.signinError.hidden = true;
  el.signinPassword.value = "";
  el.signin.showModal();
  el.signinUsername.focus();
});

el.signinForm.addEventListener("submit", async (event) => {
  if (event.submitter && event.submitter.value === "cancel") return;
  event.preventDefault();
  if (sessionChangePending) return;
  const submit = document.getElementById("signin-submit");
  submit.disabled = true;
  el.signinError.hidden = true;
  try {
    await changeSession("POST", {
      username: el.signinUsername.value, password: el.signinPassword.value,
    });
    el.signin.close();
    toast("Signed in. Comments are open.");
    await render();
  } catch (err) {
    el.signinError.textContent = err.message;
    el.signinError.hidden = false;
  } finally { submit.disabled = false; }
});

el.signin.addEventListener("close", () => { el.signinPassword.value = ""; });

function accountDialog(title) {
  const dialog = h("dialog", {class: "sheet account-sheet", "aria-label": title}, h("h2", {}, title));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  return dialog;
}

function showAccount() {
  const dialog = accountDialog("Your account");
  const error = h("p", {class: "sheet-error", role: "alert"});
  const signout = h("button", {class: "btn", type: "button", onclick: async () => {
    if (sessionChangePending) return;
    signout.disabled = true;
    error.textContent = "";
    try {
      await changeSession("DELETE");
      dialog.close(); toast("Signed out."); await render();
    } catch (err) { error.textContent = err.message; }
    finally { signout.disabled = false; }
  }}, "Sign out");
  dialog.append(
    h("div", {class: "account-identity"},
      h("strong", {}, state.session.label || state.session.username),
      h("p", {}, `${state.session.username} · ${state.session.can_admin ? "Administrator" : "Reviewer"}`)),
    h("div", {class: "account-actions"},
      h("button", {class: "btn", type: "button", onclick: () => {
        if (sessionChangePending) return;
        dialog.close(); showChangePassword();
      }}, "Change password"), signout), error,
    h("menu", {}, h("button", {class: "btn ghost", type: "button", onclick: () => dialog.close()}, "Close")));
  dialog.showModal();
}

function showChangePassword() {
  const dialog = accountDialog("Change password");
  const current = h("input", {type: "password", autocomplete: "current-password", required: true, maxlength: 128});
  const password = h("input", {type: "password", autocomplete: "new-password", required: true, minlength: 15, maxlength: 128});
  const confirm = h("input", {type: "password", autocomplete: "new-password", required: true, maxlength: 128});
  const error = h("p", {class: "sheet-error", role: "alert"});
  const save = h("button", {class: "btn primary", type: "submit"}, "Change password");
  const form = h("form", {class: "password-form"},
    h("label", {}, "Current password", current), h("label", {}, "New password", password),
    h("p", {class: "sheet-note"}, "Use 15–128 characters. A phrase works well."),
    h("label", {}, "Confirm new password", confirm), error,
    h("menu", {}, h("button", {class: "btn ghost", type: "button", onclick: () => dialog.close()}, "Cancel"), save));
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (save.disabled) return;
    error.textContent = "";
    if (password.value !== confirm.value) { error.textContent = "Passwords do not match."; return; }
    save.disabled = true;
    try {
      await api("/api/account/password", {method: "PUT", body: {current_password: current.value, new_password: password.value}});
      dialog.close(); toast("Password changed. Other sessions have been signed out.");
    } catch (err) { error.textContent = err.message; }
    finally { save.disabled = false; }
  });
  dialog.append(form);
  dialog.showModal();
  current.focus();
}

el.usersBtn.addEventListener("click", showUsers);

async function showUsers() {
  const dialog = accountDialog("Manage users");
  const list = h("div", {class: "user-list", "aria-live": "polite"});
  const error = h("p", {class: "sheet-error", role: "alert"});
  const username = h("input", {required: true, minlength: 3, maxlength: 64, autocomplete: "off", autocapitalize: "none", spellcheck: "false"});
  const name = h("input", {maxlength: 64, autocomplete: "off"});
  const password = h("input", {type: "password", required: true, minlength: 15, maxlength: 128, autocomplete: "new-password"});
  const role = h("select", {}, h("option", {value: "reviewer"}, "Reviewer"), h("option", {value: "admin"}, "Administrator"));
  const create = h("button", {class: "btn primary", type: "submit"}, "Create account");
  async function refresh() {
    const result = await api("/api/users");
    list.replaceChildren(...result.users.map(user => {
      const own = user.id === state.session.user_id;
      const remove = h("button", {class: "btn small", type: "button", disabled: own,
        "aria-label": `Remove ${user.username}`, title: own ? "You cannot remove your own account" : "Remove account",
        onclick: async () => {
          if (!window.confirm(`Remove ${user.username}? They will be signed out immediately. Their review notes will remain.`)) return;
          remove.disabled = true; error.textContent = "";
          try { await api(`/api/users/${encodeURIComponent(user.id)}`, {method: "DELETE"}); await refresh(); toast("Account removed."); }
          catch (err) { error.textContent = err.message; remove.disabled = false; }
        }}, "Remove");
      return h("div", {class: "user-row"}, h("div", {}, h("strong", {}, user.display_name),
        h("div", {class: "sheet-note"}, `${user.username} · ${user.role === "admin" ? "Administrator" : "Reviewer"}${own ? " · You" : ""}`)), remove);
    }));
  }
  const form = h("form", {class: "create-user"}, h("h3", {}, "Create account"),
    h("label", {}, "Username", username), h("label", {}, "Display name (optional)", name),
    h("label", {}, "Password", password), h("p", {class: "sheet-note"}, "Use 15–128 characters. Share the account details with this person directly."),
    h("label", {}, "Role", role), create);
  form.addEventListener("submit", async event => {
    event.preventDefault(); create.disabled = true; error.textContent = "";
    try {
      await api("/api/users", {method: "POST", body: {username: username.value, display_name: name.value, password: password.value, role: role.value}});
      form.reset(); await refresh(); toast("Account created."); username.focus();
    } catch (err) { error.textContent = err.message; }
    finally { create.disabled = false; }
  });
  dialog.append(list, error, form, h("menu", {}, h("button", {class: "btn ghost", type: "button", onclick: () => dialog.close()}, "Close")));
  dialog.showModal();
  try { await refresh(); } catch (err) { error.textContent = err.message; }
}

el.helpBtn.addEventListener("click", () => el.help.showModal());

/* ----------------------------------------------------------------- theme */

function applyTheme(theme) {
  if (theme) document.documentElement.setAttribute("data-theme", theme);
  else document.documentElement.removeAttribute("data-theme");
}
try { applyTheme(localStorage.getItem("forage-theme")); } catch { /* System theme when storage is unavailable. */ }
el.themeBtn.addEventListener("click", () => {
  const now = document.documentElement.getAttribute("data-theme");
  const dark = now ? now === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const next = dark ? "light" : "dark";
  try { localStorage.setItem("forage-theme", next); } catch { /* Keep the choice for this page. */ }
  applyTheme(next);
});

/* ------------------------------------------------------------ book index */

async function renderIndex() {
  el.topbarBook.hidden = true;
  el.rail.innerHTML = "";
  el.rail.hidden = true;
  el.layout.classList.add("no-rail");
  el.main.replaceChildren(h("div", { class: "loading" }, "Loading books…"));

  const { books } = await api("/api/books");
  const head = h("div", { class: "index-head" },
    h("p", {class: "eyebrow"}, "Abridged Too Far · The editorial desk"),
    h("h1", {}, "Editorial review"),
    h("p", {}, "Compare each abridged passage with its source, and leave notes to help shape the next edition.",
      state.session.can_write ? "" : " Sign in when you’re ready to contribute."));

  if (!books.length) {
    el.main.replaceChildren(head, h("p", { class: "empty" },
      "No alignments yet. Run forage proofread <book> to produce them."));
    return;
  }

  const grid = h("div", { class: "book-grid" }, books.map((book, index) => {
    const total = Object.values(book.counts).reduce((a, b) => a + b, 0) || 1;
    const mix = h("div", { class: "mix", title: mixTitle(book.counts) },
      ["verbatim", "paraphrased", "compressed", "unsupported"].map((key) =>
        book.counts[key] ? h("span", {
          class: key, style: `width:${(book.counts[key] / total) * 100}%`,
        }) : null));
    return h("a", { class: "book-card", href: `/b/${encodeURIComponent(book.book_id)}`, "data-route": true },
      h("span", {class: "book-mark", "aria-hidden": "true"}, String(index + 1).padStart(2, '0')),
      h("h2", {}, book.title),
      book.author ? h("div", { class: "byline" }, book.author) : null,
      mix,
      h("div", { class: "card-meta" },
        h("span", {}, plural(book.chapters, "chapter", "chapters")),
        book.counts.unsupported ? h("span", {}, `${book.counts.unsupported} unsupported`) : null,
        book.diagnostics?.total ? h("span", {}, `${book.diagnostics.total} flags`) : null,
        h("span", {}, plural(book.comments.total || 0, "note", "notes"))));
  }));

  el.main.replaceChildren(head, grid);
  document.title = "Abridged Too Far — editorial review";
}

function mixTitle(counts) {
  return Object.entries(counts).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join(" · ");
}

/* ---------------------------------------------------------------- rail */

function renderRail(activeSegment) {
  const book = state.book;
  const list = h("div", { class: "chapter-list" }, book.chapters.map((ch) => {
    const unsupported = ch.counts.unsupported || 0;
    const diagnostics = (ch.diagnostics && ch.diagnostics.total) || 0;
    const notes = (ch.comments && ch.comments.total) || 0;
    return h("a", {
      class: "chapter-link",
      href: bookRoute({ c: ch.segment_id }),
      "data-route": true,
      "aria-current": ch.segment_id === activeSegment ? "true" : null,
      title: `${ch.title || ch.segment_id} — ${mixTitle(ch.counts)}`,
    },
      h("span", { class: "num" }, ch.segment_id),
      h("span", { class: "name" }, ch.title || "—"),
      h("span", { class: "flags" },
        unsupported ? h("span", { class: "flag-unsupported" }, `!${unsupported}`) : null,
        diagnostics ? h("span", { class: "flag-diagnostics" }, `?${diagnostics}`) : null,
        notes ? h("span", { class: "flag-comments" }, `¶${notes}`) : null));
  }));

  const chip = (key, label) => h("button", {
    class: "filter-chip", type: "button",
    "aria-pressed": state.filters[key] ? "true" : "false",
    onclick: () => { state.filters[key] = !state.filters[key]; renderChapterBody(); renderRail(activeSegment); },
  }, label);

  el.rail.hidden = false;
  el.layout.classList.remove("no-rail");
  el.rail.replaceChildren(
    h("a", { class: "rail-back", href: "/", "data-route": true }, "← All books"),
    publicationNav(),
    h("h2", {class: "chapter-list-heading"}, "Chapters"),
    list,
    h("label", {class: "mobile-chapters"}, h("span", {id: "review-chapter-label"}, "Chapter"),
      h("select", {id: "review-chapter", "aria-labelledby": "review-chapter-label", onchange: event => go(bookRoute({c: event.target.value}))},
        book.chapters.map(ch => h("option", {value: ch.segment_id, selected: ch.segment_id === activeSegment},
          `${ch.segment_id} · ${ch.title || 'Untitled chapter'}`)))),
    h("div", { class: "rail-tools" },
      h("input", {
        type: "search", id: "chapter-search", placeholder: "Search this chapter",
        value: state.filters.query,
        oninput: (e) => { state.filters.query = e.target.value; renderChapterBody(); },
      }),
      h("div", { class: "filter-group" },
        chip("unsupported", "Unsupported"),
        chip("compressed", "Compressed"),
        chip("diagnostic", "Flags"),
        chip("commented", "Has notes")),
      state.session.can_admin
        ? h("button", { class: "btn small", type: "button", onclick: publish }, "Export feedback")
        : null,
      h("button", { class: "btn small", type: "button", onclick: () => openScopeComposer("book") },
        "Book note"),
      h("a", {
        class: "btn small", href: `/api/books/${encodeURIComponent(book.book_id)}/edits.json`,
        style: "text-align:center;text-decoration:none",
      }, "Download notes")));
}

async function publish() {
  try {
    const result = await api(`/api/books/${encodeURIComponent(state.book.book_id)}/publish`, { method: "POST" });
    toast(`Wrote ${result.comment_count} notes to ${result.path}` +
      (result.stale_count ? ` (${result.stale_count} stale)` : ""));
  } catch (err) {
    toast(err.message, "error");
  }
}

/* -------------------------------------------------------------- chapter */

async function renderChapter(bookId, segmentId, draftPara) {
  const currentRoute = route();
  const key = `${bookId}:${currentRoute.channel}:${currentRoute.revision || "current"}`;
  if (!state.book || state.selectionKey !== key) {
    el.main.replaceChildren(h("div", { class: "loading" }, "Loading…"));
    const query = new URLSearchParams();
    if (currentRoute.channel === "release") query.set("channel", "release");
    if (currentRoute.revision) query.set("revision", currentRoute.revision);
    state.book = await api(`/api/books/${encodeURIComponent(bookId)}/chapters?${query}`);
    state.selectionKey = key;
  }
  const book = state.book;
  if (currentRoute.view === "media") { await renderMedia(); return; }
  state.media = null;
  if (!book.chapters.length) {
    el.main.replaceChildren(h("p", { class: "empty" }, "This book has no aligned chapters."));
    return;
  }
  const target = book.chapters.some((c) => c.segment_id === segmentId)
    ? segmentId : book.chapters[0].segment_id;
  if (target !== segmentId) {
    go(bookRoute({ c: target }), true);
    return;
  }

  el.topbarBook.hidden = false;
  el.bookTitle.textContent = book.title;
  el.bookAuthor.textContent = book.author || "";
  document.title = `${book.title} — chapter ${target}`;

  state.chapter = await api(
    `/api/books/${encodeURIComponent(bookId)}/chapters/${encodeURIComponent(target)}${selectionQuery()}`);
  const sources = new Map(state.chapter.unused.map(p => [p.index, p.text]));
  for (const block of state.chapter.blocks) {
    for (const source of block.sources) sources.set(source.index, source.text);
  }
  state.evidenceParagraphs = {
    source: [...sources].map(([index, text]) => ({index, text: evidenceText(text)})),
    revision: state.chapter.blocks.map(b => ({index: b.draft_para, text: evidenceText(b.draft)})),
  };
  const sourcePara = currentRoute.sourcePara;
  const sourceTarget = Number.isInteger(sourcePara) && sources.has(sourcePara);
  state.current = Number.isInteger(draftPara) ? draftPara : null;
  if (sourceTarget) state.current = null;
  if (sourceTarget || state.chapter.blocks.some(b => b.draft_para === state.current)) {
    // A shared citation must remain reachable even when earlier filters hid it.
    state.filters = {unsupported: false, compressed: false, diagnostic: false, commented: false, query: ""};
  }
  state.composerFor = null;
  state.scopeComposer = null;
  renderRail(target);
  renderChapterBody();
  const passage = sourceTarget
    ? document.querySelector(`[data-source-para="${sourcePara}"]`)
    : document.getElementById(`p-${state.current}`);
  if (passage) {
    const collapsed = passage.closest("details");
    if (collapsed) collapsed.open = true;
    passage.focus({preventScroll: true});
    passage.scrollIntoView({block: "center"});
  }
}

function matchesFilters(block) {
  const f = state.filters;
  if (f.unsupported && block.note_key !== "unsupported") return false;
  if (f.compressed && block.note_key !== "compressed") return false;
  if (f.diagnostic && !(block.diagnostics || []).length) return false;
  if (f.commented && !commentsFor(block.draft_para).length) return false;
  if (f.query) {
    const needle = f.query.toLowerCase();
    const hay = [
      block.draft,
      ...block.sources.map((s) => s.text),
      ...(block.diagnostics || []).flatMap((d) =>
        [d.class, d.draft_passage, d.source_has, d.reason]),
    ].join(" ").toLowerCase();
    if (!hay.includes(needle)) return false;
  }
  return true;
}

function commentsFor(draftPara) {
  return (state.chapter.comments || []).filter((c) => c.scope === "paragraph" && c.current_draft_para === draftPara);
}

function renderChapterBody() {
  const chapter = state.chapter;
  const meta = state.book.chapters.find((c) => c.segment_id === chapter.segment_id) || {};
  const counts = chapter.counts;

  const head = h("div", { class: "chapter-head" },
    h("h1", {}, chapter.title ? `Chapter ${chapter.segment_id} — ${chapter.title}` : `Chapter ${chapter.segment_id}`),
    h("div", { class: "stats" },
      ["verbatim", "paraphrased", "compressed", "unsupported"].map((key) =>
        counts[key] ? h("span", {},
          h("span", { class: `stat-dot ${key}` }), `${counts[key]} ${key}`) : null),
      (chapter.diagnostic_counts?.total || 0) ? h("span", {},
        h("span", { class: "stat-dot diagnostic" }), `${chapter.diagnostic_counts.total} flags`) : null,
      h("span", {}, `${meta.draft_paragraphs || chapter.blocks.length} draft ¶ from ${meta.source_paragraphs || "?"} source ¶`)),
    h("div", { class: "chapter-actions" },
      h("button", { class: "btn small", type: "button", onclick: () => openScopeComposer("chapter") },
        "Chapter note")));

  const visible = chapter.blocks.filter(matchesFilters);
  const blocks = h("div", { class: "blocks" },
    visible.length
      ? visible.map(renderBlock)
      : h("p", { class: "empty" }, "No paragraphs match these filters."));

  const unplaced = (chapter.diagnostics_unmatched || []).length
    ? h("details", { class: "unplaced-diagnostics", open: true },
      h("summary", {}, `${chapter.diagnostics_unmatched.length} unplaced review flags`),
      h("p", { class: "unplaced-note" },
        "These came from current draft checks but could not be matched to a draft paragraph."),
      chapter.diagnostics_unmatched.map((d) => renderDiagnostic(d, null)))
    : null;

  // Whole-paragraph cuts normally appear in the neighboring source comparison.
  // Keep an open fallback for chapters with no draft blocks (or older servers).
  const compared = new Set(chapter.blocks.flatMap(b => b.sources.map(s => s.index)));
  const unplacedSources = chapter.unused.filter(p => !compared.has(p.index));
  const unused = unplacedSources.length
    ? h("details", { class: "unused", open: true },
      h("summary", {}, `${unplacedSources.length} removed source paragraphs`),
      unplacedSources.map((p) => h("p", {class: "src-para", "data-source-para": p.index, tabindex: "-1"},
        h("span", { class: "para-id" }, `Source paragraph ${p.index + 1}`), h("del", {}, p.text))))
    : null;

  const bookNotes = renderScopeNotes("Book notes", chapter.book_comments || [], "book");
  const chapterNotes = renderScopeNotes("Chapter notes",
    (chapter.comments || []).filter((c) => !c.pipeline_review && (c.scope === "chapter" || (!c.scope && c.draft_para === null))),
    "chapter");
  const review = renderPipelineReviews((chapter.comments || []).filter(c => c.pipeline_review),
    [renderChapterNotes(chapter.chapter_notes), unplaced].filter(Boolean));
  const jumpTo = (section) => {
    if (section.tagName === "DETAILS") section.open = true;
    section.focus({preventScroll: true});
    section.scrollIntoView({block: "start"});
  };
  head.querySelector(".chapter-actions").append(...[
    review.issues ? h("button", {class: "btn small", type: "button", onclick: () => jumpTo(review.issues)},
      `Suggested issues (${review.count})`) : null,
    review.history ? h("button", {class: "btn small", type: "button", onclick: () => jumpTo(review.history)},
      "Review history") : null,
  ].filter(Boolean));

  const unattached = (chapter.comments || []).filter(c =>
    c.scope === "paragraph" && c.current_draft_para === null);
  const earlierNotes = unattached.length ? h("section", { class: "scope-notes" },
    h("h2", {}, "Notes awaiting a matching passage"),
    h("p", {}, "These notes refer to earlier text. Their current location could not be established."),
    ...unattached.map(renderNote)) : null;
  const diffLegend = h("p", {class: "diff-legend"},
    h("span", {}, "Source highlights:"), h("del", {}, "Removed from source"),
    h("ins", {}, "Added in abridgment"),
    h("span", {}, "Substantial rewrites may be shown without highlights."));
  el.main.replaceChildren(...[head, diffLegend, blocks, bookNotes, chapterNotes, earlierNotes,
    review.issues, review.history, unused].filter(Boolean));
}

function evidenceText(text) {
  return text.replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/\s+/g, " ").trim();
}

function evidenceTarget(evidence, reference) {
  if (!reference || reference[1] !== state.chapter.segment_id) return null;
  const quote = evidenceText(evidence.quote);
  if (!quote) return null;
  // Recorded numbers may describe an older draft. Only link a unique quote
  // match in the selected edition; an earlier draft is never a current target.
  const matches = (state.evidenceParagraphs[reference[2]] || []).filter(p => p.text.includes(quote));
  return matches.length === 1 ? {index: matches[0].index, source: reference[2] === "source"} : null;
}

function renderEvidence(evidence) {
  const names = {source: "Original source", initial: "Earlier draft", revision: "Reviewed draft"};
  return h("div", {class: "pipeline-evidence"}, evidence.map(e => {
    const match = e.document.match(/^([A-Za-z0-9_-]+)\.(source|initial|revision)$/);
    const label = match ? `${names[match[2]]} · chapter ${match[1]}` : e.document;
    const target = evidenceTarget(e, match);
    const jump = target ? h("a", {
      class: "evidence-link", "data-route": true,
      href: bookRoute({c: state.chapter.segment_id, [target.source ? "s" : "p"]: target.index}),
    }, `Show ${target.source ? "source" : "abridged"} paragraph ${target.index + 1}`) : null;
    return h("blockquote", {}, h("p", {}, e.quote),
      h("small", {}, `${label} · paragraph ${e.paragraph} in the recorded review`), jump,
      !target && match && match[1] === state.chapter.segment_id && match[2] !== "initial"
        ? h("small", {class: "evidence-unmatched"}, "No unique passage match in this edition.") : null);
  }));
}

function renderPipelineReviews(notes, records) {
  const expanded = new Map([...document.querySelectorAll('.pipeline-card')]
    .map(card => [card.dataset.reviewId, card.open]));
  const order = {must_fix: 0, should_improve: 1, tradeoff: 2, review: 3};
  notes = [...notes].sort((a, b) => order[a.pipeline_review.priority] - order[b.pipeline_review.priority]);
  const outstanding = note => note.pipeline_review.kind === "finding"
    && note.revision_review?.state !== "accepted" && note.revision_review?.current !== false;
  const suggestions = notes.filter(outstanding);
  const previous = notes.filter(note => !outstanding(note));
  const issues = suggestions.length ? h("section", {
    id: "suggested-issues", class: "scope-notes suggested-issues", tabindex: "-1"},
    h("h2", {}, "Suggested issues"),
    h("p", {class: "sheet-note"},
      "Possible issues identified by automated review. Use your judgment; you can read and annotate the chapter without deciding every suggestion."),
    !state.session.can_write ? h("p", {class: "sheet-note"}, "Sign in to dismiss a suggestion or request a change.") : null,
    ...suggestions.map(note => renderPipelineCard(note, expanded))) : null;

  const context = `${state.book.book_id}/${state.chapter.segment_id}/${state.chapter.publication_revision || ""}`;
  const oldHistory = document.getElementById("review-history");
  const history = notes.length || records.length ? h("details", {
    id: "review-history", class: "scope-notes review-history", tabindex: "-1", "data-context": context,
    open: oldHistory?.dataset.context === context && oldHistory.open},
    h("summary", {}, "Review history"),
    h("p", {class: "sheet-note"},
      "Changes already made, reviewed suggestions, and detailed automated records. Earlier edits may have been revised again; the chapter above is the current text."),
    ...previous.map(note => renderPipelineCard(note, expanded)),
    notes.some(note => note.pipeline_review.kind === "finding") ? h("details", {class: "critic-records"},
      h("summary", {}, "Detailed critic records"),
      ...notes.filter(note => note.pipeline_review.kind === "finding").map(note => h("details", {class: "pipeline-record"},
        h("summary", {}, note.pipeline_review.title),
        h("p", {class: "sheet-note"}, `Recorded priority: ${labelize(note.pipeline_review.priority)} · ${labelize(note.pipeline_review.review_label)}`),
        h("p", {class: "note-body"}, note.body),
        note.pipeline_review.finding?.counterevidence ? h("p", {}, `Other context: ${note.pipeline_review.finding.counterevidence}`) : null,
        renderEvidence(note.pipeline_review.evidence),
        (note.llm_responses || []).filter(r => r.source === "pipeline_finding").map(renderLlmResponse)))) : null,
    ...records) : null;
  return {issues, history, count: suggestions.length};
}

function renderPipelineCard(note, expanded) {
  const item = note.pipeline_review;
  const review = note.revision_review;
  const labels = {must_fix: "Needs attention", should_improve: "Suggestion", tradeoff: "Optional", review: "Already edited"};
  const status = review?.current === false ? "Earlier text" : review?.state === "accepted"
    ? (note.llm_responses?.at(-1)?.source === "pipeline_finding" ? "Dismissed" : "Accepted")
    : review?.state === "rejected" ? "Changes requested" : "Awaiting review";
  return h("details", {class: "pipeline-card", "data-review-id": note.id, open: expanded.get(note.id) || false},
    h("summary", {}, h("span", {class: "tag"}, labels[item.priority]), " ",
      item.kind === "repair" ? "Changes already made to this chapter" : item.title,
      h("span", {class: "pipeline-status"}, status)),
    h("p", {class: "note-body"}, note.body),
    (note.llm_responses || []).filter(r => !["pipeline_finding", "pipeline_repair"].includes(r.source)).map(renderLlmResponse),
    review ? renderRevisionReview(note) : null,
    item.evidence.length ? h("details", {}, h("summary", {}, "Compare source and draft"), renderEvidence(item.evidence)) : null,
    ...item.history.map((pass, index) => h("details", {class: "pipeline-pass"},
      h("summary", {}, `Editing pass ${index + 1} · ${plural(pass.replacements.length, "change", "changes")}`),
      ...pass.replacements.map(patch => h("div", {class: "pipeline-patch"},
        h("strong", {}, "Before"), h("p", {}, patch.old),
        h("strong", {}, "After"), h("p", {}, patch.new || "[Removed]"))),
      h("details", {}, h("summary", {}, "Why these changes were made"),
        h("p", {class: "sheet-note"}, `Recorded pass: ${labelize(pass.pass)}`),
        ...pass.adjudications.map(a => {
          const finding = pass.findings.find(f => f.id === a.id);
          return h("div", {class: "pipeline-adjudication"},
            h("strong", {}, `${finding?.title || a.id} · ${a.decision}`),
            finding?.claim ? h("p", {}, finding.claim) : null,
            h("p", {}, a.reason), renderEvidence(a.evidence || []));
        })))));
}

function formatDelta(value) {
  if (value === null || value === undefined || value === "") return "";
  const number = Number(value);
  if (!Number.isFinite(number)) return "";
  return `${number > 0 ? "+" : ""}${number}%`;
}

function renderChapterNotes(notes) {
  if (!notes || !Object.keys(notes).length) return null;
  const metrics = [
    notes.status ? ["status", notes.status] : null,
    notes.source_words !== undefined ? ["source", `${notes.source_words}w`] : null,
    notes.target_words !== undefined ? ["target", `${notes.target_words}w`] : null,
    notes.draft_words !== undefined ? ["draft", `${notes.draft_words}w`] : null,
    formatDelta(notes.word_count_delta_pct)
      ? ["delta", formatDelta(notes.word_count_delta_pct)] : null,
    notes.signatures_total !== undefined
      ? ["signatures", `${notes.signatures_matched || 0}/${notes.signatures_total}`] : null,
  ].filter(Boolean);

  const section = (title, items) => (items || []).length
    ? h("section", { class: "chapter-note-section" },
      h("h2", {}, title),
      h("ul", {}, items.map((item) => h("li", {}, item))))
    : null;

  const hasRich = !!notes.has_rich_notes;
  const hasRiskSignals = (notes.signature_misses || []).length || notes.parse_error;
  return h("details", {
    class: "chapter-notes",
    open: hasRich || hasRiskSignals ? true : null,
  },
    h("summary", {},
      h("span", {}, "Draft notes"),
      h("span", { class: "chapter-notes-state" },
        hasRich ? "LLM commentary" : "metrics only")),
    metrics.length
      ? h("div", { class: "chapter-note-metrics" },
        metrics.map(([label, value]) => h("span", {}, h("b", {}, label), value)))
      : null,
    notes.summary ? h("p", { class: "chapter-note-summary" }, notes.summary) : null,
    section("Why acceptable", notes.acceptable_changes),
    section("Risks", notes.risks),
    section("Review focus", notes.review_focus),
    section("Signature misses", notes.signature_misses),
    notes.parse_error
      ? h("p", { class: "chapter-note-error" },
        "The chapter note marker was present but could not be parsed.")
      : null,
    !hasRich
      ? h("p", { class: "chapter-note-empty" },
        "No detailed LLM commentary was captured for this chapter run.")
      : null);
}

function renderBlock(block) {
  const notes = commentsFor(block.draft_para);
  const diagnostics = block.diagnostics || [];
  const isCurrent = state.current === block.draft_para;

  const body = h("div", { class: "block-body" },
    h("div", { class: "block-meta" },
      h("span", { class: "verdict" }, block.note_key),
      h("span", { class: "para-id" }, `Abridged paragraph ${block.draft_para + 1}`),
      diagnostics.length
        ? h("span", { class: "diag-count" }, `${diagnostics.length} flags`)
        : null,
      block.note.includes("—")
        ? h("span", { class: "rationale" }, block.note.split("—").slice(1).join("—").trim())
        : null,
      h("span", { class: "block-actions" },
        h("button", {
          class: "btn small", type: "button",
          onclick: () => openComposer(block.draft_para, ""),
        }, "Comment"))),
    block.typography === "section-break"
      ? h("hr", {class: "text-section-break", "aria-label": "Section break", "data-para": block.draft_para})
      : h("p", { class: `draft selectable typography-${block.typography || "prose"}`, "data-para": block.draft_para }, block.draft),
    h("div", { class: "source" },
      h("div", { class: "source-label" }, "Source comparison",
        block.comparison_draft_paras?.length > 1
          ? ` · covers ${block.comparison_draft_paras.length} abridged paragraphs` : null),
      block.sources.map((s) => h("div", {class: "src-para", "data-source-para": s.index, tabindex: "-1"},
        s.comparison_note ? h("div", {class: "source-label"}, s.comparison_note) : null,
        h("span", { class: "para-id" }, `Source paragraph ${s.index + 1}`),
        s.diff_html !== undefined ? h("span", {class: "source-text", html: s.diff_html}) : s.text)),
      block.source_addition_html ? [h("p", {class: "source-label"}, "No matched source passage"),
        h("p", {class: "src-para source-text", html: block.source_addition_html})] : null),
    diagnostics.length
      ? h("div", { class: "diagnostics-inline" },
        diagnostics.map((d) => renderDiagnostic(d, block)))
      : null);

  const margin = h("div", { class: "margin" },
    notes.map(renderNote),
    state.composerFor === block.draft_para ? renderComposer(block) : null);

  return h("div", {
    class: `block ${block.note_key}${isCurrent ? " is-current" : ""}`,
    id: `p-${block.draft_para}`,
    tabindex: "-1",
    "data-para": block.draft_para,
  }, body, margin);
}

function renderDiagnostic(diagnostic, block) {
  const sourceLabel = diagnostic.source === "name-lint"
    ? "name lint"
    : diagnostic.source === "dialogue-lint" ? "dialogue lint" : "review flag";
  const title = labelize(diagnostic.class);
  const commentBody = diagnostic.reason || diagnostic.draft_passage || title;
  return h("div", { class: `diagnostic ${diagnostic.severity || "major"}` },
    h("div", { class: "diagnostic-head" },
      h("span", { class: "tag diag-source" }, sourceLabel),
      h("span", { class: "tag" }, title),
    diagnostic.alias ? h("span", { class: "tag" }, diagnostic.alias) : null),
    diagnostic.draft_passage ? h("p", { class: "diagnostic-quote" }, diagnostic.draft_passage) : null,
    diagnostic.reason ? h("p", { class: "diagnostic-body" }, diagnostic.reason) : null,
    diagnostic.source_has ? h("div", { class: "diagnostic-source" },
      h("div", { class: "diagnostic-label" }, "Source context"),
      h("p", {}, diagnostic.source_has)) : null,
    block && state.session.can_write
      ? h("button", {
        class: "btn small", type: "button",
        onclick: () => {
          state.composerFor = block.draft_para;
          state.composerQuote = diagnostic.draft_passage || "";
          renderChapterBody();
          const kind = document.getElementById("composer-kind");
          const severity = document.getElementById("composer-severity");
          const body = document.getElementById("composer-body");
          if (kind) kind.value = "continuity";
          if (severity) severity.value = diagnostic.severity || "major";
          if (body) {
            body.value = commentBody;
            body.focus();
          }
        },
      }, "Turn into note")
      : null);
}

function canManageNote(note) {
  return state.session.can_write && (state.session.can_admin
    || (!!state.session.user_id && note.author_user_id === state.session.user_id));
}

function renderNote(note) {
  const canWrite = canManageNote(note);
  const responses = note.llm_responses || [];
  return h("div", { class: `note ${note.severity} ${note.status}` },
    h("div", { class: "note-head" },
      h("span", { class: `tag sev-${note.severity}` }, note.severity),
      h("span", { class: "tag" }, note.kind),
      note.status !== "open" && !note.revision_review ? h("span", { class: "tag" }, note.status) : null,
      note.stale ? h("span", { class: "tag stale", title: "The reviewed content changed after this note was written" }, "stale") : null,
      note.orphaned ? h("span", { class: "tag stale", title: "The reviewed target is absent from this edition" }, "orphaned") : null,
      h("span", { class: "note-author" }, `${note.author || "anon"} · ${relTime(note.created_at)}`)),
    note.timestamp_seconds !== null && note.timestamp_seconds !== undefined ? h("p", { class: "note-time" }, `At ${note.timestamp_seconds.toFixed(2)} seconds in this chunk`) : null,
    note.quote ? h("p", { class: "note-quote" }, `“${note.quote}”`) : null,
    note.stale && note.original_text ? h("details", { class: "note-original" },
      h("summary", {}, "Originally reviewed passage"),
      h("p", { class: "note-quote" }, note.original_text)) : null,
    note.current_draft_paras?.length > 1 ? h("p", { class: "sheet-note" },
      `Revised passage: abridged paragraphs ${note.current_draft_paras.map(p => p + 1).join(", ")}`) : null,
    h("p", { class: "note-body" }, note.body),
    responses.length
      ? h("div", { class: "note-responses" }, responses.map(renderLlmResponse))
      : null,
    note.revision_review ? renderRevisionReview(note) : null,
    canWrite && !note.revision_review
      ? h("div", { class: "note-foot" },
        note.status === "open"
          ? h("button", { type: "button", onclick: () => setStatus(note, "accepted") }, "Accept comment")
          : null,
        note.status !== "resolved"
          ? h("button", { type: "button", onclick: () => setStatus(note, "resolved") }, "Resolve")
          : h("button", { type: "button", onclick: () => setStatus(note, "open") }, "Reopen"),
        note.status !== "wontfix"
          ? h("button", { type: "button", onclick: () => setStatus(note, "wontfix") }, "Won't fix")
          : null,
        h("button", { type: "button", onclick: () => editNote(note) }, "Edit"),
        h("button", { type: "button", onclick: () => removeNote(note) }, "Delete"))
      : null);
}

function renderRevisionReview(note) {
  const review = note.revision_review;
  const finding = note.llm_responses?.at(-1)?.source === "pipeline_finding";
  const labels = {pending: finding ? "Suggestion awaiting review" : "Awaiting revision review", accepted: finding ? "Suggestion dismissed" : "Revision accepted",
    rejected: "Changes requested", reopened: finding ? "Suggestion reopened" : "Revision reopened"};
  const history = note.revision_reviews || [];
  return h("section", {class: "revision-review", "aria-label": "Revision review"},
    h("strong", {class: `revision-state ${review.state}`}, labels[review.state]),
    review.state === "rejected" ? h("p", {class: "revision-request"}, review.request.body) : null,
    review.state === "rejected" ? h("p", {class: "sheet-note"},
      "Your feedback is saved. The next pipeline run is started separately outside this website.") : null,
    !review.current ? h("p", {class: "sheet-note"},
      "This response refers to earlier text. Review the current edition before deciding.") : null,
    (note.pipeline_review ? state.session.can_write : canManageNote(note)) && review.current ? h("div", {class: "revision-actions"},
      review.state === "accepted"
        ? h("button", {class: "btn small", type: "button", onclick: () => decideRevision(note, "reopened")}, finding ? "Reopen suggestion" : "Reopen revision")
        : [h("button", {class: "btn small", type: "button", onclick: () => decideRevision(note, "accepted")}, finding ? "Dismiss suggestion" : "Accept revision"),
           h("button", {class: "btn small", type: "button", onclick: () => rejectRevision(note)},
             review.state === "rejected" ? "Update revision request" : finding ? "Request change with comment" : "Reject with comment")]) : null,
    history.length ? h("details", {class: "revision-history"},
      h("summary", {}, `Review history (${history.length})`),
      ...history.map(event => h("div", {class: "revision-event"},
        h("p", {class: "sheet-note"}, `${labels[event.action]} · ${event.author || "Reviewer"} · ${displayTime(event.created_at)}`),
        event.body ? h("p", {class: "note-body"}, event.body) : null,
        h("details", {}, h("summary", {}, "Response reviewed"), h("p", {}, event.response.body))))) : null);
}

async function saveRevisionDecision(note, action, body = "") {
  const review = note.revision_review;
  const updated = await contributionApi(`/api/comments/${note.id}/revision-review`, {
    method: "POST", body: {action, body, response_id: review.response_id,
      version: review.version, chapter_anchor: review.chapter_anchor,
      publication_revision: review.publication_revision}
  });
  replaceComment(updated);
}

async function decideRevision(note, action) {
  try {
    await saveRevisionDecision(note, action);
    if (note.pipeline_review) {
      const card = document.querySelector(`.pipeline-card[data-review-id="${CSS.escape(note.id)}"]`);
      if (card) {
        const history = card.closest("#review-history");
        if (history) history.open = true;
        card.open = true;
        card.querySelector("summary").focus({preventScroll: true});
        card.scrollIntoView({block: "nearest"});
      }
    }
  }
  catch (err) { toast(err.message, "error"); }
}

function rejectRevision(note) {
  const finding = note.llm_responses?.at(-1)?.source === "pipeline_finding";
  const dialog = h("dialog", {class: "sheet"});
  const body = h("textarea", {rows: 6, "aria-label": "What should change?", required: true},
    note.revision_review.request?.body || "");
  const error = h("p", {class: "sheet-error", role: "alert"});
  const submit = h("button", {class: "btn primary", type: "button", onclick: async () => {
    if (!body.value.trim()) { error.textContent = "Describe what should change."; body.focus(); return; }
    submit.disabled = true;
    try { await saveRevisionDecision(note, "rejected", body.value.trim()); dialog.close(); }
    catch (err) { error.textContent = err.message; submit.disabled = false; }
  }}, "Save revision request");
  dialog.append(h("h2", {}, finding ? "Request a change" : "Reject revision with feedback"),
    h("p", {class: "sheet-note"}, "Explain what should change. Saving queues your feedback; the pipeline is run separately outside this website."),
    body, contributionNotice(), error, h("button", {class: "btn", type: "button", onclick: () => dialog.close()}, "Cancel"), submit);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog); dialog.showModal(); body.focus();
}

function renderLlmResponse(response) {
  const action = labelize(response.action || "processed");
  const changed = Array.isArray(response.changed_paragraphs)
    ? response.changed_paragraphs : [];
  const meta = [
    response.segment_id ? `chapter ${response.segment_id}` : null,
    displayTime(response.processed_at),
    response.draft_changed ? "draft changed" : "no draft change",
  ].filter(Boolean).join(" · ");
  return h("div", { class: `llm-response ${response.action || "processed"}` },
    h("div", { class: "llm-response-head" },
      h("span", { class: `tag llm-${response.action || "processed"}` },
        response.source === "pipeline_finding" ? "Critic finding" : response.source === "pipeline_repair" ? "Pipeline repairs" : `LLM ${action}`),
      meta ? h("span", { class: "llm-response-meta" }, meta) : null),
    h("p", { class: "llm-response-body" }, response.body),
    changed.length
      ? h("p", { class: "llm-response-changes" },
        `Changed abridged paragraphs ${changed.map(p => p + 1).join(", ")}`)
      : null);
}

async function setStatus(note, status) {
  try {
    const updated = await contributionApi(`/api/comments/${note.id}`, { method: "PATCH", body: { status } });
    replaceComment(updated);
  } catch (err) { toast(err.message, "error"); }
}

async function removeNote(note) {
  try {
    await api(`/api/comments/${note.id}`, { method: "DELETE" });
    removeLocalComment(note);
    if (state.media) renderMediaBody(); else renderChapterBody();
  } catch (err) { toast(err.message, "error"); }
}

function replaceComment(updated) {
  const list = localCommentList(updated);
  const at = list.findIndex((c) => c.id === updated.id);
  if (at >= 0) list[at] = updated; else list.push(updated);
  if (state.media) renderMediaBody(); else renderChapterBody();
}

function localCommentList(note) {
  if (state.media) return state.media.comments;
  if (note.scope === "book" || note.segment_id === "__book__") {
    state.chapter.book_comments = state.chapter.book_comments || [];
    return state.chapter.book_comments;
  }
  state.chapter.comments = state.chapter.comments || [];
  return state.chapter.comments;
}

function removeLocalComment(note) {
  if (state.media) { state.media.comments = state.media.comments.filter(c => c.id !== note.id); return; }
  if (note.scope === "book" || note.segment_id === "__book__") {
    state.chapter.book_comments = (state.chapter.book_comments || [])
      .filter((c) => c.id !== note.id);
    return;
  }
  state.chapter.comments = (state.chapter.comments || []).filter((c) => c.id !== note.id);
  bumpRailCount(-1);
}

function bumpRailCount(delta) {
  const ch = state.book.chapters.find((c) => c.segment_id === state.chapter.segment_id);
  if (!ch) return;
  ch.comments = ch.comments || { total: 0 };
  ch.comments.total = Math.max(0, (ch.comments.total || 0) + delta);
  renderRail(state.chapter.segment_id);
}

async function editNote(note) {
  const dialog = h("dialog", { class: "sheet" });
  const body = h("textarea", { rows: 6, "aria-label": "Edit note" }, note.body);
  const error = h("p", { class: "sheet-error" });
  dialog.append(h("h2", {}, "Edit note"), body, contributionNotice(), error,
    h("button", { class: "btn", onclick: () => dialog.close() }, "Cancel"),
    h("button", { class: "btn primary", onclick: async () => {
      try {
        const updated = await contributionApi(`/api/comments/${note.id}`, { method: "PATCH", body: { body: body.value } });
        dialog.close(); replaceComment(updated);
      } catch (err) { error.textContent = err.message; }
    } }, "Save"));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog); dialog.showModal(); body.focus();
}

async function renderMedia() {
  state.chapter = null;
  state.media = await api(`/api/books/${encodeURIComponent(state.book.book_id)}/media${selectionQuery()}`);
  el.topbarBook.hidden = false;
  el.bookTitle.textContent = state.book.title;
  el.bookAuthor.textContent = state.book.author || "";
  el.rail.hidden = false; el.layout.classList.remove("no-rail");
  el.rail.replaceChildren(h("a", { href: "/", "data-route": true }, "← All books"), publicationNav(),
    h("a", { class: "btn small", href: `/api/books/${encodeURIComponent(state.book.book_id)}/edits.json${selectionQuery()}` }, "Download notes"));
  renderMediaBody();
}

function renderMediaBody() {
  const media = state.media;
  const cards = media.targets.map(target => {
    const player = target.kind === "audio"
      ? h("audio", { controls: true, preload: "metadata", src: target.url, "aria-label": target.title })
      : h("img", { src: target.url, alt: target.title, loading: "lazy", class: "graphic-frame" });
    const notes = media.comments.filter(c => c.target_id === target.id);
    const composer = h("div", { class: "media-composer" });
    const add = h("button", { class: "btn small", onclick: () => {
      if (!state.session.can_write) { el.signin.showModal(); return; }
      const time = h("input", { type: "number", min: "0", step: "0.01", value: target.kind === "audio" ? player.currentTime.toFixed(2) : "0", "aria-label": "Seconds in audio chunk" });
      if (target.duration_seconds !== null && target.duration_seconds !== undefined) time.max = String(target.duration_seconds);
      const body = h("textarea", { placeholder: "Describe the issue or suggested improvement", "aria-label": "Media note" });
      composer.replaceChildren(...[target.kind === "audio" ? h("label", {}, "Seconds in this chunk", time) : null,
        body, contributionNotice(), h("button", { class: "btn primary", onclick: async () => {
          try {
            const row = await contributionApi(`/api/books/${encodeURIComponent(state.book.book_id)}/comments`, {
              method: "POST", body: { scope: target.kind, target_id: target.id, target_revision: target.revision,
                publication_revision: media.publication_revision, timestamp_seconds: target.kind === "audio" ? Number(time.value) : null,
                body: body.value, severity: "minor", kind: "other" } });
            media.comments.push(row); renderMediaBody(); toast("Media note added.");
          } catch (err) { toast(err.message, "error"); }
        } }, "Add note")].filter(Boolean));
      body.focus();
    } }, target.kind === "audio" ? "Comment at playback time" : "Comment on this frame");
    return h("section", { class: "media-card", id: target.id }, h("h2", {}, target.title),
      h("p", { class: "revision-label" }, `${target.kind} · ${target.id}`), player, add, composer,
      h("div", { class: "scope-note-list" }, notes.map(renderNote)));
  });
  const orphaned = media.comments.filter(c => !media.targets.some(t => t.id === c.target_id));
  el.main.replaceChildren(...[h("h1", {}, "Audio & graphic novel"),
    h("p", { class: "revision-label" }, `Edition ${media.publication_revision ? media.publication_revision.slice(0, 12) : "local artifacts"}`),
    ...cards, !cards.length ? h("p", {}, "No media was published for this edition.") : null,
    orphaned.length ? h("section", { class: "scope-notes" }, h("h2", {}, "Notes on removed targets"), ...orphaned.map(renderNote)) : null].filter(Boolean));
}

/* ------------------------------------------------------------- composer */

function openComposer(draftPara, quote) {
  if (!state.session.can_write) {
    el.signin.showModal();
    return;
  }
  state.composerFor = draftPara;
  state.scopeComposer = null;
  state.composerQuote = quote || "";
  state.current = draftPara;
  renderChapterBody();
  const box = document.querySelector(".composer textarea");
  if (box) {
    box.focus();
    document.getElementById(`p-${draftPara}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }
}

function closeComposer() {
  state.composerFor = null;
  state.scopeComposer = null;
  state.composerQuote = "";
  renderChapterBody();
}

function openScopeComposer(scope) {
  if (!state.session.can_write) {
    el.signin.showModal();
    return;
  }
  state.scopeComposer = scope;
  state.composerFor = null;
  state.composerQuote = "";
  renderChapterBody();
  document.querySelector(".scope-composer textarea")?.focus();
}

function renderScopeNotes(title, notes, scope) {
  const count = notes.length;
  if (!count && state.scopeComposer !== scope) return null;
  return h("section", { class: "scope-notes" },
    h("div", { class: "scope-notes-head" },
      h("h2", {}, title),
      count ? h("span", {}, plural(count, "note", "notes")) : null,
      h("button", { class: "btn small", type: "button", onclick: () => openScopeComposer(scope) },
        "Add")),
    state.scopeComposer === scope ? renderScopeComposer(scope) : null,
    count ? h("div", { class: "scope-note-list" }, notes.map(renderNote)) : null);
}

function renderScopeComposer(scope) {
  const severity = h("select", { id: `composer-severity-${scope}` },
    state.session.severities.map((s) =>
      h("option", { value: s, selected: s === "minor" }, s)));
  const kind = h("select", { id: `composer-kind-${scope}` },
    state.session.kinds.map((k) =>
      h("option", { value: k, selected: k === "continuity" }, k)));
  const body = h("textarea", {
    placeholder: scope === "book"
      ? "What should the fix pass understand about the whole book?"
      : "What should the fix pass understand about this chapter?",
    onkeydown: (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.preventDefault(); closeComposer(); }
    },
  });

  async function submit() {
    const text = body.value.trim();
    if (!text) { body.focus(); return; }
    try {
      const payload = {
        publication_revision: state.chapter.publication_revision,
        scope,
        severity: severity.value,
        kind: kind.value,
        body: text,
      };
      if (scope === "chapter") payload.segment_id = state.chapter.segment_id;
      const created = await contributionApi(
        `/api/books/${encodeURIComponent(state.book.book_id)}/comments`, {
          method: "POST",
          body: payload,
        });
      localCommentList(created).push(created);
      if (scope === "chapter") bumpRailCount(1);
      state.scopeComposer = null;
      renderChapterBody();
      toast("Note added to the queue.");
    } catch (err) { toast(err.message, "error"); }
  }

  return h("div", { class: "composer scope-composer" },
    body,
    contributionNotice(),
    h("div", { class: "row" }, severity, kind),
    h("div", { class: "actions" },
      h("span", { class: "hint" }, "⌘↵ to save"),
      h("button", { class: "btn small", type: "button", onclick: closeComposer }, "Cancel"),
      h("button", { class: "btn small primary", type: "button", onclick: submit }, "Add note")));
}

function renderComposer(block) {
  const severity = h("select", { id: "composer-severity" },
    state.session.severities.map((s) =>
      h("option", { value: s, selected: s === "minor" }, s)));
  const kind = h("select", { id: "composer-kind" },
    state.session.kinds.map((k) =>
      h("option", { value: k, selected: k === "fidelity" }, k)));
  const body = h("textarea", {
    id: "composer-body",
    placeholder: "What needs fixing here, and what should it become?",
    onkeydown: (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.preventDefault(); closeComposer(); }
    },
  });

  async function submit() {
    const text = body.value.trim();
    if (!text) { body.focus(); return; }
    try {
      const created = await contributionApi(
        `/api/books/${encodeURIComponent(state.book.book_id)}/comments`, {
          method: "POST",
          body: {
            publication_revision: state.chapter.publication_revision,
            segment_id: state.chapter.segment_id,
            draft_para: block.draft_para,
            quote: state.composerQuote,
            severity: severity.value,
            kind: kind.value,
            body: text,
          },
        });
      state.chapter.comments.push(created);
      state.composerFor = null;
      state.composerQuote = "";
      bumpRailCount(1);
      renderChapterBody();
      toast("Note added to the queue.");
    } catch (err) { toast(err.message, "error"); }
  }

  return h("div", { class: "composer" },
    state.composerQuote ? h("p", { class: "composer-quote" }, `“${state.composerQuote}”`) : null,
    body,
    contributionNotice(),
    h("div", { class: "row" }, severity, kind),
    h("div", { class: "actions" },
      h("span", { class: "hint" }, "⌘↵ to save"),
      h("button", { class: "btn small", type: "button", onclick: closeComposer }, "Cancel"),
      h("button", { class: "btn small primary", type: "button", onclick: submit }, "Add note")));
}

/* ------------------------------------------------------ text selection */

document.addEventListener("mouseup", () => {
  const selection = window.getSelection();
  const text = selection ? selection.toString().trim() : "";
  if (!text || !selection.rangeCount) { el.tip.hidden = true; return; }
  const paragraph = selection.anchorNode?.parentElement?.closest(".draft[data-para]");
  if (!paragraph) { el.tip.hidden = true; return; }
  const rect = selection.getRangeAt(0).getBoundingClientRect();
  el.tip.style.top = `${rect.bottom + window.scrollY + 6}px`;
  el.tip.style.left = `${rect.left + window.scrollX}px`;
  el.tip.hidden = false;
  el.tipBtn.onclick = () => {
    el.tip.hidden = true;
    openComposer(Number(paragraph.dataset.para), text.slice(0, 600));
  };
});

document.addEventListener("mousedown", (e) => {
  if (!el.tip.contains(e.target)) el.tip.hidden = true;
});

/* -------------------------------------------------------------- keyboard */

document.addEventListener("keydown", (event) => {
  if (document.querySelector('dialog[open]')) return;
  const tag = event.target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.metaKey || event.ctrlKey) {
    if (event.key === "Escape" && (state.composerFor !== null || state.scopeComposer !== null)) closeComposer();
    return;
  }
  if (!state.chapter) return;

  const visible = state.chapter.blocks.filter(matchesFilters);
  if (!visible.length) return;
  const at = visible.findIndex((b) => b.draft_para === state.current);

  switch (event.key) {
    case "j": moveTo(visible[Math.min(visible.length - 1, at + 1)] || visible[0]); break;
    case "k": moveTo(at <= 0 ? visible[0] : visible[at - 1]); break;
    case "u": {
      const next = visible.slice(at + 1).find((b) => b.note_key === "unsupported")
        || visible.find((b) => b.note_key === "unsupported");
      if (next) moveTo(next); else toast("No unsupported paragraphs in this chapter.");
      break;
    }
    case "c": if (state.current !== null) { event.preventDefault(); openComposer(state.current, ""); } break;
    case "[": stepChapter(-1); break;
    case "]": stepChapter(1); break;
    case "/": event.preventDefault(); document.getElementById("chapter-search")?.focus(); break;
    case "Escape": if (state.composerFor !== null || state.scopeComposer !== null) closeComposer(); break;
    default: return;
  }
});

function moveTo(block) {
  if (!block) return;
  state.current = block.draft_para;
  renderChapterBody();
  // Keep the address bar on the paragraph being read, so the URL is always
  // shareable without adding a history entry per keystroke.
  const url = new URL(location.href);
  url.searchParams.delete("s");
  url.searchParams.set("p", String(block.draft_para));
  history.replaceState({}, "", url);
  document.getElementById(`p-${block.draft_para}`)
    ?.scrollIntoView({ block: "center", behavior: "smooth" });
}

function stepChapter(delta) {
  const chapters = state.book.chapters;
  const at = chapters.findIndex((c) => c.segment_id === state.chapter.segment_id);
  const next = chapters[at + delta];
  if (next) go(bookRoute({ c: next.segment_id }));
}

/* ----------------------------------------------------------------- boot */

async function render() {
  const { bookId, segmentId, draftPara } = route();
  try {
    if (!bookId) { state.book = null; await renderIndex(); }
    else await renderChapter(bookId, segmentId, draftPara);
  } catch (err) {
    el.main.replaceChildren(h("p", { class: "empty" }, err.message));
  }
}

(async function boot() {
  try { await loadSession(); }
  catch { toast("Could not check your sign-in. Try signing in again.", "error"); }
  renderSessionControls();
  await render();
})();
