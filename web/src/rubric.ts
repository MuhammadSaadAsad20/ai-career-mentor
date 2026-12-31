import type { Evaluation, Question } from "./api";
import rubrics from "./rubric.json"; // tests/test_web.py checks it against the server's rubric.

export type Category = keyof (typeof rubrics)["1"];
export type CategoryScores = Record<Category, number | null>;

export const CATEGORIES: { key: Category; name: string; asks: string }[] = [
  { key: "technical_correctness", name: "Technical correctness", asks: "Are the technical claims right?" },
  { key: "completeness", name: "Completeness", asks: "Does it cover what the question asks for?" },
  { key: "relevance", name: "Relevance", asks: "Does it answer this question, not a different one?" },
  { key: "depth", name: "Depth", asks: "Does it show understanding, including practical use?" },
  { key: "clarity", name: "Clarity", asks: "Is it well organised and easy to follow?" },
];

/** Null for interviews scored before the first rubric. */
export function weightsFor(version: number | null): Record<Category, number> | null {
  return version === null ? null : ((rubrics as Record<string, Record<Category, number>>)[version] ?? null);
}

export const CURRENT_WEIGHTS = rubrics["1"];

/** The same sum as the server's. Only for the examples, which never reach the server. */
export function scoreAnswer(scores: CategoryScores): number {
  return CATEGORIES.reduce((sum, { key }) => sum + CURRENT_WEIGHTS[key] * (scores[key] ?? 0), 0) / 100;
}

/** Average of each category over the evaluated questions, or null if none has it. */
export function averageScores(questions: Question[]): CategoryScores {
  const evaluations = questions.flatMap((question): Evaluation[] =>
    question.answer?.evaluation ? [question.answer.evaluation] : [],
  );
  const average = (key: Category) => {
    const scores = evaluations.flatMap((evaluation) => evaluation[key] ?? []);
    return scores.length ? scores.reduce((sum, score) => sum + score, 0) / scores.length : null;
  };
  return Object.fromEntries(CATEGORIES.map(({ key }) => [key, average(key)])) as CategoryScores;
}

const scoreFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
export const formatScore = (score: number) => scoreFormat.format(score);
