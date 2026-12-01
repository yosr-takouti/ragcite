import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { AnswerText } from "./Answer";
import { ask, type AskResponse } from "./api";
import { LANGUAGES } from "./i18n";

export default function App() {
  const { t, i18n } = useTranslation();
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const answerHeading = useRef<HTMLHeadingElement>(null);

  // Quand la réponse arrive, le focus passe au titre « Réponse » : le lecteur d'écran l'annonce.
  useEffect(() => {
    if (result) answerHeading.current?.focus();
  }, [result]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (question.trim().length < 3) {
      setError(t("tooShort"));
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await ask(question.trim()));
    } catch {
      setError(t("error"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <header className="header">
        <h1>{t("title")}</h1>
        <div role="group" aria-label={t("language")} className="lang-switch">
          {LANGUAGES.map((lng) => (
            <button
              key={lng}
              type="button"
              lang={lng}
              aria-pressed={i18n.language === lng}
              onClick={() => i18n.changeLanguage(lng)}
            >
              {lng === "fr" ? "Français" : "English"}
            </button>
          ))}
        </div>
      </header>

      <main>
        <p className="tagline">{t("tagline")}</p>

        <form onSubmit={onSubmit} noValidate>
          <label htmlFor="question">{t("questionLabel")}</label>
          <p id="question-hint" className="hint">
            {t("questionHint")}
          </p>
          <textarea
            id="question"
            rows={3}
            maxLength={1000}
            value={question}
            placeholder={t("placeholder")}
            aria-describedby="question-hint"
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button type="submit" disabled={loading} aria-busy={loading}>
            {t("submit")}
          </button>
        </form>

        <div role="status" aria-live="polite" className="status">
          {loading ? t("loading") : ""}
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}

        {result && (
          <section aria-labelledby="answer-heading" className="result">
            <h2 id="answer-heading" ref={answerHeading} tabIndex={-1}>
              {t("answer")}
            </h2>
            <p className={`badge badge-${result.generation}`}>{t(`modes.${result.generation}`)}</p>
            <AnswerText text={result.answer} />
            <p className="timing">{t("timing", result.timings_ms)}</p>

            <h2>{t("sources")}</h2>
            {result.sources.length === 0 ? (
              <p>{t("noSources")}</p>
            ) : (
              <ol className="sources">
                {result.sources.map((s) => (
                  <li key={s.n} id={`source-${s.n}`} tabIndex={-1}>
                    <span className="source-title">{s.title}</span>
                    {result.cited.includes(s.n) && <span className="cited">{t("cited")}</span>}
                    <span className="source-file">
                      {s.source} · {t("score")} {s.score}
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
