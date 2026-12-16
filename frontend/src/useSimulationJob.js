import { useEffect, useRef, useState } from "react";
import { get, post } from "./api";

// Store or clear the tab's job ID so a page reload can resume polling.
function remember(key, id) {
  try {
    if (id) sessionStorage.setItem(key, id);
    else sessionStorage.removeItem(key);
  } catch {
    // The current screen can keep polling from React state.
  }
}

// Track one run's background simulation across navigation, cancellation and retries.
export function useSimulationJob(runId, onComplete) {
  const key = `pokeplanner-job:${runId}`;
  const [job, setJob] = useState(() => {
      try {
        const id = sessionStorage.getItem(key);
        return id ? { id, status: "recovering" } : null;
      } catch {
        return null;
      }
    }),
    [error, setError] = useState(null),
    [submitting, setSubmitting] = useState(false),
    [retry, setRetry] = useState(0);

  // Use the latest callback without restarting the poll on each parent render.
  const complete = useRef(onComplete);
  complete.current = onComplete;

  useEffect(() => {
    if (!job?.id) return;
    let active = true,
      timer;

    // Read job progress and load the saved analysis once the worker succeeds.
    async function poll() {
      try {
        const snapshot = await get(`jobs/${encodeURIComponent(job.id)}`);
        if (!active) return;

        if (["cancelled", "failed"].includes(snapshot.status))
          remember(key, null);
        setJob(snapshot);
        setError(null);

        if (snapshot.status === "succeeded") {
          // Keep the job ID until the result loads. A failed fetch can then be
          // retried without running another simulation.
          const record = await get(`analyses/${snapshot.analysis_id}`);
          if (!active) return;
          remember(key, null);
          complete.current({
            ...record.result,
            analysis_id: snapshot.analysis_id,
            roster: record.request.player,
            trainer: record.request.trainer,
          });
        } else if (!["cancelled", "failed"].includes(snapshot.status)) {
          // Schedule the next poll after this response so slow requests never overlap.
          timer = setTimeout(poll, 500);
        }
      } catch (e) {
        if (!active) return;
        if (e.status === 404) {
          remember(key, null);
          setJob(null);
        }
        setError(e);
      }
    }

    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [job?.id, key, retry]);

  // Submit once and remember the returned handle before polling begins.
  async function start(request) {
    setSubmitting(true);
    setJob(null);
    setError(null);

    try {
      const snapshot = await post("jobs/simulations", request);
      remember(key, snapshot.id);
      setJob(snapshot);
    } catch (e) {
      setError(e);
    } finally {
      setSubmitting(false);
    }
  }

  // Request cancellation and refresh the status if this job is still selected.
  async function cancel() {
    try {
      const snapshot = await post(
        `jobs/${encodeURIComponent(job.id)}/cancel`,
        {},
      );
      setJob((current) => (current?.id === snapshot.id ? snapshot : current));
      setRetry((value) => value + 1);
      setError(null);
    } catch (e) {
      setError(e);
    }
  }

  const running =
    submitting ||
    (!!job && !["cancelled", "succeeded", "failed"].includes(job.status));
  return {
    job,
    error,
    running,
    start,
    cancel,
    retry: () => setRetry((x) => x + 1),
  };
}
