import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { get, saveRun } from "./api";
import { blankRun, cleanLines } from "./model";
import { Errors, Empty } from "./components";
import Practice from "./Practice";
import RunDesk from "./RunDesk";
import SaveImport from "./SaveImport";
import BattleDesk from "./BattleDesk";
import Planning from "./Planning";
import Dashboard from "./Dashboard";
import "./styles.css";
import "./layout.css";
import "./appearance.css";

const themeKey = "pokeplanner:theme";

// Restore the appearance even when opening a deep link directly.
function readTheme() {
  try {
    return localStorage.getItem(themeKey) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

const pages = [
  ["home", "", "Dashboard"],
  ["practice", "demos", "Demos"],
  ["roster", "roster", "Roster"],
  ["import", "saves", "Save review"],
  ["battle", "battle", "Battle"],
  ["planning", "planning", "Planning"],
];
const basePath = new URL(import.meta.env.BASE_URL, location.origin).pathname;
const activeRunKey = "pokeplanner:active-run:" + basePath;

// Resolve direct links and history entries relative to the Vite deployment path.
function currentTab() {
  const path = location.pathname.slice(basePath.length).replace(/\/$/, "");
  return pages.find(([, slug]) => slug === path)?.[0] ?? "home";
}

// Keep the selected run private to this tab. The server owns the saved roster.
function rememberRun(id) {
  try {
    if (id) sessionStorage.setItem(activeRunKey, id);
    else sessionStorage.removeItem(activeRunKey);
  } catch {
    // Navigation still shares the in-memory roster when storage is disabled.
  }
}

// Read the last saved selection only when initializing the run library.
function rememberedRun() {
  try {
    return sessionStorage.getItem(activeRunKey);
  } catch {
    return null;
  }
}

// Manage navigation, the editable run and its last saved revision.
export function App() {
  const [theme, setTheme] = useState(readTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(themeKey, theme);
    } catch {
      // The current session can still switch themes without storage.
    }
  }, [theme]);

  const [tab, setTab] = useState(currentTab),
    [metadata, setMetadata] = useState(null),
    [run, setRun] = useState(null),
    [saved, setSaved] = useState(null),
    [runs, setRuns] = useState([]),
    [cursor, setCursor] = useState(null),
    [error, setError] = useState(null),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(""),
    [conflict, setConflict] = useState(null),
    [ready, setReady] = useState(false);
  const dirty = !!run && JSON.stringify(run) !== JSON.stringify(saved);

  // Explicit navigation creates an entry. Back and Forward only read the URL.
  function navigate(next, demoId) {
    const [, slug] = pages.find(([id]) => id === next);
    const query = demoId != null ? "?team=" + encodeURIComponent(demoId) : "";
    if (next !== currentTab())
      history.pushState(null, "", basePath + slug + query);
    window.scrollTo(0, 0);
    setTab(next);
    setError(null);
    setNotice("");
  }

  useEffect(() => {
    function restorePage() {
      setTab(currentTab());
      setNotice("");
      setError(null);
    }
    window.addEventListener("popstate", restorePage);
    return () => window.removeEventListener("popstate", restorePage);
  }, []);

  // Load the reference catalog and first library page together on startup or retry.
  async function load(restore = true) {
    setBusy(true);
    setError(null);
    try {
      // The dashboard and demo catalog can render before storage opens.
      const [, r] = await Promise.all([
        get("metadata").then(setMetadata),
        get("runs?limit=25"),
      ]);
      setRuns(r.items);
      setCursor(r.next_after);
      const id = restore && rememberedRun();
      if (id) {
        try {
          const snapshot = await get("runs/" + encodeURIComponent(id));
          setRun(snapshot);
          setSaved(structuredClone(snapshot));
        } catch (e) {
          if (e.status !== 404) throw e;
          rememberRun(null);
        }
      }
      setReady(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // A direct demo visit needs only the practice API and species metadata.
  const needsLibrary = tab !== "practice";
  useEffect(() => {
    if (needsLibrary && !ready && !busy && !error) load(!run);
  }, [needsLibrary, ready, busy, error]);

  useEffect(() => {
    if (needsLibrary || metadata) return;
    let active = true;
    get("metadata")
      .then((data) => {
        if (active) setMetadata(data);
      })
      .catch(() => {
        // The demo teams also carry species IDs for fallback labels.
      });
    return () => {
      active = false;
    };
  }, [needsLibrary, metadata]);

  // Start editing a saved snapshot and keep a separate copy for change detection.
  function adopt(r, destination = "roster") {
    rememberRun(r.id);
    setRun(r);
    setSaved(structuredClone(r));
    setConflict(null);
    navigate(destination);
    setNotice(`Opened ${r.id}, revision ${r.revision}.`);
  }

  // Confirm any discarded edits before fetching the latest revision.
  async function open(id, destination = "roster") {
    if (
      dirty &&
      !window.confirm("Discard unsaved roster edits and open this run?")
    )
      return;

    setBusy(true);
    try {
      adopt(await get(`runs/${encodeURIComponent(id)}`), destination);
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // Start a roster draft that will become revision one on its first save.
  function newRun() {
    if (
      dirty &&
      !window.confirm("Discard unsaved roster edits and start a new run?")
    )
      return;

    rememberRun(null);
    setRun(blankRun());
    setSaved(null);
    setConflict(null);
    navigate("roster");
    setError(null);
    setNotice("Enter a run ID and add your observed roster.");
  }

  // Submit the next revision and fetch the latest snapshot if another editor saved
  // first.
  async function persist() {
    setBusy(true);
    setError(null);
    setNotice("");

    try {
      if (!/^[A-Za-z0-9_.:-]{1,80}$/.test(run.id))
        throw Error("Enter a valid run ID before saving.");
      const data = await saveRun({
        ...run,
        consumed_encounters: cleanLines(run.consumed_encounters),
        completed_trainers: cleanLines(run.completed_trainers),
        revision: (saved?.revision || 0) + 1,
      });

      rememberRun(data.id);
      setRun(data);
      setSaved(structuredClone(data));
      setConflict(null);
      setNotice(`Saved ${data.id}, revision ${data.revision}.`);

      const page = await get("runs?limit=25");
      setRuns(page.items);
      setCursor(page.next_after);
    } catch (e) {
      setError(e);
      if (e.status === 409) {
        try {
          setConflict(await get(`runs/${encodeURIComponent(run.id)}`));
        } catch (readError) {
          setError(readError);
        }
      }
    } finally {
      setBusy(false);
    }
  }

  // Reapply local roster edits to the latest revision for review before saving.
  function rebase() {
    // Keep local edits for review, but honor deaths recorded by another editor.
    // The next save must build on the revision that reported the conflict.
    const permanent = conflict.roster.filter((p) => p.location === "dead");
    const deadIds = new Set(permanent.map((p) => p.id));

    setRun({
      ...run,
      revision: conflict.revision,
      roster: [...run.roster.filter((p) => !deadIds.has(p.id)), ...permanent],
    });
    setSaved(structuredClone(conflict));
    setConflict(null);
    setError(null);
    setNotice(
      "Edits retained on the latest revision. Review and save to commit.",
    );
  }

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to main content
      </a>
      <header>
        <button
          className="brand"
          onClick={() => navigate("home")}
          aria-label="PokePlanner dashboard"
        >
          <b>PokePlanner</b>
        </button>
        <nav aria-label="Main navigation">
          {pages.map(([id, slug, label]) => (
            <a
              key={id}
              href={basePath + slug}
              className={tab === id ? "active" : ""}
              aria-current={tab === id ? "page" : undefined}
              onClick={(event) => {
                if (
                  event.button ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                )
                  return;
                event.preventDefault();
                navigate(id);
              }}
            >
              {label}
            </a>
          ))}
        </nav>
        <div className="theme-switch" role="group" aria-label="Appearance">
          <button
            type="button"
            aria-pressed={theme === "dark"}
            onClick={() => setTheme("dark")}
          >
            Dark
          </button>
          <button
            type="button"
            aria-pressed={theme === "light"}
            onClick={() => setTheme("light")}
          >
            Light
          </button>
        </div>
        {(tab !== "home" || run) && (
          <button
            className="quiet new-run"
            onClick={newRun}
            disabled={busy || !metadata}
          >
            ＋ New run
          </button>
        )}
      </header>
      <main id="main">
        {(ready || tab !== "home") && <Errors error={error} />}
        {notice && (
          <div className="notice success" role="status">
            {notice}
          </div>
        )}
        {busy && ready && (
          <p className="loading" role="status">
            Loading / saving…
          </p>
        )}
        {tab === "practice" ? (
          <Practice metadata={metadata} />
        ) : !ready && tab !== "home" ? (
          <section className="workspace">
            <Empty
              title={
                error
                  ? "Cannot reach your local server"
                  : "Connecting to your planning desk"
              }
            >
              {error
                ? "Start the API and retry. Your saved runs remain on the server."
                : "Loading your run library and verified catalog…"}
            </Empty>
            {error && (
              <button className="primary" onClick={() => load()}>
                Retry connection
              </button>
            )}
          </section>
        ) : (
          <>
            {tab === "home" && (
              <Dashboard
                {...{ run, metadata, navigate, dirty, newRun }}
                busy={busy || !ready}
              >
                {!ready ? (
                  error ? (
                    <>
                      <Errors error={error} />
                      <button className="secondary" onClick={() => load()}>
                        Retry saved runs
                      </button>
                    </>
                  ) : (
                    <p className="muted" role="status">
                      Loading saved runs…
                    </p>
                  )
                ) : runs.length ? (
                  runs.map((r) => (
                    <button
                      className="run"
                      key={r.id}
                      onClick={() => open(r.id)}
                    >
                      <span>
                        <b>{r.id}</b>
                        <small>
                          Revision {r.revision} · {r.roster_counts.party} party
                          / {r.roster_counts.box} boxed / {r.roster_counts.dead}{" "}
                          dead
                        </small>
                      </span>
                      <span>Open roster →</span>
                    </button>
                  ))
                ) : (
                  <Empty title="No saved runs">
                    Create a run manually or upload a save for explicit review.
                  </Empty>
                )}
                {ready && cursor && (
                  <button
                    className="secondary"
                    onClick={async () => {
                      setBusy(true);
                      try {
                        const p = await get(
                          `runs?limit=25&after=${encodeURIComponent(cursor)}`,
                        );
                        setRuns([...runs, ...p.items]);
                        setCursor(p.next_after);
                      } catch (e) {
                        setError(e);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    Load more runs
                  </button>
                )}
              </Dashboard>
            )}
            {tab === "import" && (
              <SaveImport
                metadata={metadata}
                onRun={(reviewed) => {
                  adopt(reviewed);
                  load(false);
                }}
              />
            )}
            {["roster", "battle", "planning"].includes(tab) && !run && (
              <section className="workspace">
                <Empty title="Choose a run first">
                  Open a saved run from the dashboard or create a roster.
                </Empty>
                {runs.map((item) => (
                  <button
                    key={item.id}
                    className="run"
                    disabled={busy}
                    onClick={() => open(item.id, tab)}
                  >
                    Open {item.id}
                  </button>
                ))}
                <button className="primary" onClick={newRun} disabled={busy}>
                  Create a run
                </button>
              </section>
            )}
            {tab === "roster" && run && (
              <RunDesk
                run={run}
                setRun={setRun}
                metadata={metadata}
                save={persist}
                busy={busy}
                savedRevision={saved?.revision || 0}
                conflict={conflict}
                onReload={() => adopt(conflict)}
                onRebase={rebase}
              />
            )}
            {tab === "battle" && run && (
              <BattleDesk
                key={run.id}
                run={run}
                metadata={metadata}
                dirty={dirty}
              />
            )}
            {tab === "planning" && run && (
              <Planning
                key={run.id}
                run={run}
                metadata={metadata}
                dirty={dirty}
              />
            )}
          </>
        )}
      </main>
      <footer>
        <span>PokePlanner · Local run planner</span>
        <span>Pokémon Platinum · Singles</span>
      </footer>
    </div>
  );
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
