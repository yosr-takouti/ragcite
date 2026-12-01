import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";
import i18n from "./i18n";
import en from "./locales/en.json";
import fr from "./locales/fr.json";

const RESPONSE = {
  answer: "Un stage dure quatre ou six mois [1, 2].",
  sources: [
    { n: 1, title: "Mitacs Accélération", source: "04-mitacs-acceleration.md", score: 0.03, rerank_score: null },
    { n: 2, title: "Mitacs Accélération", source: "04-mitacs-acceleration.md", score: 0.02, rerank_score: null },
  ],
  cited: [1, 2],
  timings_ms: { retrieval: 25, generation: 4000 },
  generation: "llm",
};

beforeEach(async () => {
  await i18n.changeLanguage("fr");
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(RESPONSE), { status: 200 })));
});
afterEach(() => vi.unstubAllGlobals());

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

test("les deux langues ont exactement les mêmes textes à traduire", () => {
  expect(keys(en).sort()).toEqual(keys(fr).sort());
});

test("pose une question et affiche la réponse avec des citations cliquables", async () => {
  render(<App />);
  await userEvent.type(screen.getByLabelText("Votre question"), "Combien dure un stage Mitacs?");
  await userEvent.click(screen.getByRole("button", { name: "Poser la question" }));

  expect(await screen.findByRole("heading", { name: "Réponse" })).toHaveFocus();
  expect(screen.getByRole("link", { name: "Aller à la source 2" })).toHaveAttribute("href", "#source-2");
  expect(screen.getByText(/appuyée sur les sources/)).toBeInTheDocument();
  expect(fetch).toHaveBeenCalledWith("/ask", expect.objectContaining({ method: "POST" }));
});

test("passe en anglais et met à jour la langue de la page", async () => {
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByLabelText("Your question")).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("en");
});

test("refuse une question trop courte sans appeler l'API", async () => {
  render(<App />);
  await userEvent.type(screen.getByLabelText("Votre question"), "ab");
  await userEvent.click(screen.getByRole("button", { name: "Poser la question" }));
  expect(screen.getByRole("alert")).toHaveTextContent("au moins 3 caractères");
  expect(fetch).not.toHaveBeenCalled();
});

test("affiche un message clair si l'API ne répond pas", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 500 })));
  render(<App />);
  await userEvent.type(screen.getByLabelText("Votre question"), "Combien dure un stage?");
  await userEvent.click(screen.getByRole("button", { name: "Poser la question" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("port 8000");
});
