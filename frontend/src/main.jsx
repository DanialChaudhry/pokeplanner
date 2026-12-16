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
import "./styles.css";

// Manage navigation, the editable run and its last saved revision.
export function App() {
  const [tab, setTab] = useState("home"),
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

  // Load the reference catalog and first library page together on startup or retry.
  async function load() {
    setBusy(true);
    setError(null);
    try {
      const [m, r] = await Promise.all([get("metadata"), get("runs?limit=25")]);
      setMetadata(m);
      setRuns(r.items);
      setCursor(r.next_after);
      setReady(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  // Start editing a saved snapshot and keep a separate copy for change detection.
  function adopt(r) {
    setRun(r);
    setSaved(structuredClone(r));
    setConflict(null);
    setTab("roster");
    setNotice(`Opened ${r.id}, revision ${r.revision}.`);
  }

  // Confirm any discarded edits before fetching the latest revision.
  async function open(id) {
    if (
      dirty &&
      !window.confirm("Discard unsaved roster edits and open this run?")
    )
      return;

    setBusy(true);
    try {
      adopt(await get(`runs/${encodeURIComponent(id)}`));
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

    setRun(blankRun());
    setSaved(null);
    setConflict(null);
    setTab("roster");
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
          onClick={() => setTab("home")}
          aria-label="PokePlanner dashboard"
        >
          <span className="brand-mark" aria-hidden="true">
            ◎
          </span>
          <span>
            <b>PokePlanner</b>
            <small>Pokémon Platinum</small>
          </span>
        </button>
        <nav aria-label="Main navigation">
          {[
            ["home", "Dashboard"],
            ["practice", "Demos"],
            ["roster", "Roster"],
            ["import", "Save review"],
            ["battle", "Battle"],
            ["planning", "Planning"],
          ].map(([id, label]) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              aria-current={tab === id ? "page" : undefined}
              onClick={() => {
                setTab(id);
                setError(null);
                setNotice("");
              }}
            >
              {label}
            </button>
          ))}
        </nav>
        <button
          className="quiet new-run"
          onClick={newRun}
          disabled={busy || !metadata}
        >
          ＋ New run
        </button>
      </header>
      <main id="main">
        <Errors error={error} />
        {notice && (
          <div className="notice success" role="status">
            {notice}
          </div>
        )}
        {busy && (
          <p className="loading" role="status">
            Loading / saving…
          </p>
        )}
        {!ready ? (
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
              <button className="primary" onClick={load}>
                Retry connection
              </button>
            )}
          </section>
        ) : (
          <>
            {tab === "practice" && <Practice metadata={metadata} />}
            {tab === "home" && (
              <section className="hero">
                <div>
                  <p className="eyebrow">PLATINUM / NUZLOCKE</p>
                  <h1>
                    Plan your run
                    <br />
                    <em>battle by battle.</em>
                  </h1>
                  <p className="lede">
                    Track your party and encounters, compare leads and see how a
                    loss could affect your next five battles.
                  </p>
                  <p className="muted">
                    Try a demo or open a run to plan a matchup. PokePlanner
                    supports selected Platinum singles. Check the warnings
                    before relying on an estimate.
                  </p>
                  <div className="actions">
                    <button
                      className="primary"
                      onClick={() => setTab("practice")}
                    >
                      Try a demo
                    </button>
                    <button className="secondary" onClick={newRun}>
                      Create a run →
                    </button>
                    <button
                      className="secondary"
                      onClick={() => setTab("import")}
                    >
                      Import a save
                    </button>
                  </div>
                </div>
                <div className="library">
                  <div className="section-head">
                    <h2>Your run library</h2>
                    <span className="muted">Saved locally by your server</span>
                  </div>
                  {runs.length ? (
                    runs.map((r) => (
                      <button
                        className="run"
                        key={r.id}
                        onClick={() => open(r.id)}
                      >
                        <span>
                          <b>{r.id}</b>
                          <small>
                            Revision {r.revision} · {r.roster_counts.party}{" "}
                            party / {r.roster_counts.box} boxed /{" "}
                            {r.roster_counts.dead} dead
                          </small>
                        </span>
                        <span>Open →</span>
                      </button>
                    ))
                  ) : (
                    <Empty title="A clean slate">
                      Create a run manually or upload a save for explicit
                      review.
                    </Empty>
                  )}
                  {cursor && (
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
                </div>
                <div className="home-note">
                  <b>Understand the support boundary.</b>
                  <p>
                    The available catalog is a narrow verified subset.
                    Unsupported mechanics stop analysis. Confidence intervals
                    measure trial uncertainty, not cartridge accuracy.
                  </p>
                </div>
              </section>
            )}
            {tab === "import" && (
              <SaveImport
                metadata={metadata}
                onRun={(reviewed) => {
                  adopt(reviewed);
                  load();
                }}
              />
            )}
            {["roster", "battle", "planning"].includes(tab) && !run && (
              <section className="workspace">
                <Empty title="Choose a run first">
                  Open a saved run from the dashboard or create a roster.
                </Empty>
                <button className="primary" onClick={newRun}>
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
        <span>PokePlanner / local run planner</span>
        <span>
          Fan project · Gen IV singles · Support and assumptions stay visible
        </span>
      </footer>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
