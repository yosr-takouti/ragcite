import { Fragment, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

const CITATION = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

/** Affiche la réponse en transformant chaque citation [1] ou [2, 3] en lien vers la source correspondante. */
export function AnswerText({ text }: { text: string }) {
  const { t } = useTranslation();
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(CITATION)) {
    const index = match.index ?? 0;
    parts.push(text.slice(last, index));
    const numbers = match[1].split(",").map((s) => s.trim());
    parts.push(
      <sup key={index}>
        [
        {numbers.map((n, i) => (
          <Fragment key={n}>
            {i > 0 && ", "}
            <a href={`#source-${n}`} aria-label={t("sourceLink", { n })}>
              {n}
            </a>
          </Fragment>
        ))}
        ]
      </sup>,
    );
    last = index + match[0].length;
  }
  parts.push(text.slice(last));
  return <p className="answer-text">{parts}</p>;
}
