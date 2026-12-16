import React, { useId } from "react";

// Connect the control to its label and optional hint using a unique DOM ID.
export function Field({ label, children, hint }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {React.cloneElement(children, {
        id,
        "aria-describedby": hint ? id + "-hint" : undefined,
      })}
      {hint && <small id={id + "-hint"}>{hint}</small>}
    </div>
  );
}

// Show field-specific API problems or a single local error in an alert.
export function Errors({ error }) {
  return error ? (
    <div className="notice error" role="alert">
      {error.problems ? (
        <ul>
          {error.problems.map((p, i) => (
            <li key={i}>
              <b>{p.code}</b> {p.path && <span>{p.path}: </span>}
              {p.message}
            </li>
          ))}
        </ul>
      ) : (
        String(error.message || error)
      )}
    </div>
  ) : null;
}

// Pair an empty view with the next action available to the user.
export function Empty({ title, children }) {
  return (
    <div className="empty">
      <span className="empty-mark" aria-hidden="true">
        ◇
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

// Keep the original response available for inspection behind a disclosure.
export function Evidence({ title = "Technical evidence", data }) {
  return (
    <details className="evidence">
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
