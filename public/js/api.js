/** Talks to the Airwise server. */

import { isValidPlan } from "./plan.js";

export const REQUEST_TIMEOUT_MS = 120_000;

/** An error whose message is safe to show to the person using the page. */
export class ApiError extends Error {
  constructor(message) {
    super(message);
    this.name = "ApiError";
  }
}

/** POST the profile and return { plan, demo }. Aborts (AbortError) pass through unchanged. */
export async function requestPlan(profile, { signal, fetchImpl = fetch } = {}) {
  let response;
  try {
    response = await fetchImpl("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
      signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError("Could not reach the server.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(data.error || "Something went wrong. Try again.");
  if (!isValidPlan(data.plan)) throw new ApiError("The server sent a plan in an unexpected shape. Try again.");
  return { plan: data.plan, demo: Boolean(data.demo) };
}

/** The bundled example { profile, plan }. */
export async function loadExample(fetchImpl = fetch) {
  const response = await fetchImpl("/example.json");
  if (!response.ok) throw new ApiError("Could not load the example plan.");
  const data = await response.json();
  if (!isValidPlan(data.plan)) throw new ApiError("Could not load the example plan.");
  return data;
}
