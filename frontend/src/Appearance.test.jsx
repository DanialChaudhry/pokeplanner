import React from "react";
import { expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { App } from "./main";

it("restores the saved palette, then keeps the new choice on another mount", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  const key = "pokeplanner:theme";
  localStorage.setItem(key, "light");
  const view = render(<App />);
  expect(document.documentElement).toHaveAttribute("data-theme", "light");
  expect(
    screen.getByRole("button", { name: "Light", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "Dark", exact: true }));
  expect(localStorage.getItem(key)).toBe("dark");
  view.unmount();
  render(<App />);
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  localStorage.removeItem(key);
});

it("shows practice battles while the run library is still loading", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path) =>
      path.endsWith("/demos")
        ? Promise.resolve(
            Response.json([
              {
                id: 0,
                size: 1,
                foes: 1,
                difficulty: "Easy",
                leads: ["Psyduck", "Ponyta"],
              },
            ]),
          )
        : new Promise(() => {}),
    ),
  );
  render(<App />);
  expect(screen.getByRole("heading", { name: /Plan your run/ })).toBeVisible();
  expect(screen.getByText("Loading saved runs…")).toBeVisible();
  expect(
    await screen.findByRole("button", { name: /Psyduck.*Ponyta/ }),
  ).toBeEnabled();
  expect(screen.queryByText("No saved runs")).not.toBeInTheDocument();
  vi.unstubAllGlobals();
});
