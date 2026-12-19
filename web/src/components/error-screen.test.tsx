import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { ErrorScreen } from "./error-screen";

it("says what happened in plain words and offers two ways out", async () => {
  const retry = vi.fn();
  render(<ErrorScreen error={new Error("boom")} retry={retry} />);
  expect(screen.getByRole("heading", { name: "Something went wrong" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Go to my tasks" })).toHaveAttribute("href", "/");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(retry).toHaveBeenCalledOnce();
  expect(screen.queryByText("boom")).not.toBeInTheDocument(); // never the raw error text
});

it("shows a short code from the server's digest when reports are off", () => {
  const error = Object.assign(new Error("hidden"), { digest: "2984712831abc" });
  render(<ErrorScreen error={error} retry={() => {}} />);
  expect(screen.getByTestId("error-code")).toHaveTextContent("29847128");
});

it("shows no code when there is nothing to look up", () => {
  render(<ErrorScreen error="a string was thrown" retry={() => {}} />);
  expect(screen.queryByTestId("error-code")).not.toBeInTheDocument();
});
