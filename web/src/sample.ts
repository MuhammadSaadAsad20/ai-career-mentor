import type { Interview } from "./api";
import { type CategoryScores, scoreAnswer } from "./rubric";

/** Written by hand to show what an interview looks like. The pages that use it say so. */

function answered(number: number, question: string, answer: string, scores: Record<keyof CategoryScores, number>, strengths: string[], improvements: string[], better: string) {
  return {
    id: number,
    question_number: number,
    question_text: question,
    skipped: false,
    status: "evaluated" as const,
    answer: {
      answer_text: answer,
      evaluation: {
        ...scores,
        score: scoreAnswer(scores),
        evaluator_certainty: "high" as const,
        strengths,
        improvements,
        better_answer: better,
      },
    },
  };
}

const INDEX_QUESTION = "When would you add an index to a database table, and when would you not?";

const questions: Interview["questions"] = [
  answered(
    1,
    INDEX_QUESTION,
    "I’d add one when a query filters or sorts on a column and the table is big enough that scanning it is slow, like looking up orders by customer. I’d check with EXPLAIN that the index is used. I wouldn’t index everything, because each index has to be updated on every write.",
    { technical_correctness: 9, completeness: 7, relevance: 10, depth: 7, clarity: 9 },
    ["Ties the decision to real queries instead of a rule of thumb.", "Checks the result with EXPLAIN."],
    ["Mention columns with few distinct values, where an index rarely helps.", "Say how you would order the columns of a combined index."],
    "Add an index when a frequent query reads a small share of a large table: a lookup by customer, a join on a foreign key, or a sort with a limit. Confirm it with EXPLAIN ANALYZE before and after. Skip it on small tables, on columns with few distinct values such as a status, and on tables that are written far more than they are read, because every insert must update every index. For a filter on customer and date, one index on (customer_id, created_at) serves both.",
  ),
  answered(
    2,
    "Two requests try to buy the last item in stock at the same moment. How do you make sure only one succeeds?",
    "I would use a transaction. Read the stock, check it is more than zero, then subtract one and commit. The transaction makes it safe.",
    { technical_correctness: 4, completeness: 4, relevance: 9, depth: 3, clarity: 8 },
    ["Recognises that the check and the change belong together."],
    ["A transaction alone is not enough. At the default level, both requests can read a stock of one.", "Name a mechanism: a row lock, or a condition in the update."],
    "Put the check inside the change: UPDATE items SET stock = stock - 1 WHERE id = 7 AND stock > 0, then look at how many rows changed. Zero means that somebody else was first. The database locks the row during the update, so the second request waits and then sees the new stock. SELECT … FOR UPDATE also works, if there is more to check before the change.",
  ),
  answered(
    3,
    "What makes an HTTP endpoint idempotent, and why does it matter for retries?",
    "Idempotent means that sending the same request twice has the same effect as sending it once. PUT and DELETE should be, POST usually isn’t. It matters because a client that gets a timeout doesn’t know whether the first request worked. For payments you can send an idempotency key, and the server stores the result under that key and returns it again.",
    { technical_correctness: 9, completeness: 9, relevance: 10, depth: 8, clarity: 9 },
    ["Explains the timeout problem that makes this matter.", "Gives a practical fix for POST."],
    ["Say what happens when two requests with the same key arrive together."],
    "An endpoint is idempotent if repeating a request leaves the server in the same state as sending it once. After a timeout, the client cannot tell whether its request arrived, so it can only retry safely if a repeat does no harm. PUT and DELETE are idempotent by definition. For POST, accept a key chosen by the client, save it under a unique constraint in the same transaction as the work, and return the saved response for a repeat.",
  ),
  answered(
    4,
    "A page that loaded quickly last month now takes six seconds. How do you find out why?",
    "First I’d look at what changed, like recent deploys. Then I’d open the browser’s network tab to see if it’s the server or the front end. If it’s the server I’d check the logs and the slow queries.",
    { technical_correctness: 8, completeness: 6, relevance: 9, depth: 5, clarity: 8 },
    ["Starts by splitting the problem in two.", "Asks what changed."],
    ["Give an example of a cause, such as a query that got slow as its table grew.", "Say how you would prove that the fix worked."],
    "Measure before guessing. The network tab shows whether the time goes to the server, the download or the scripts. If it is the server, a trace or the slow query log shows which call dominates. Something that was fast last month often means data growth: a missing index, or one query per row. Compare with the deploy history, fix one thing, and measure the same page again.",
  ),
  {
    id: 5,
    question_number: 5,
    question_text: "How would you change a column’s type in a table with 200 million rows, without downtime?",
    skipped: true,
    status: "skipped",
    answer: null,
  },
];

const scores = questions.flatMap((question) => question.answer?.evaluation?.score ?? []);

export const SAMPLE: Interview = {
  id: 0,
  role: "Backend engineer",
  experience: 3,
  level: "Intermediate",
  difficulty: "Medium",
  status: "completed",
  rubric_version: 1,
  overall_score: Math.round((scores.reduce((sum, score) => sum + score, 0) / scores.length) * 100) / 100,
  legacy_score: null,
  question_scores: questions.map((question) => question.answer?.evaluation?.score ?? null),
  created_at: "2026-12-31T09:00:00Z",
  questions,
};

/** The two answers on the front page. */
export const DEMO = {
  question: INDEX_QUESTION,
  answers: [
    {
      name: "Vague answer",
      text: "Indexes make queries faster, so I would add them to the important columns. It depends on the situation, but most big applications use a lot of them. You shouldn’t add too many, though, because that can cause problems.",
      scores: { technical_correctness: 6, completeness: 4, relevance: 8, depth: 2, clarity: 7 },
    },
    {
      name: "Specific answer",
      text: questions[0]!.answer!.answer_text,
      scores: { technical_correctness: 9, completeness: 7, relevance: 10, depth: 7, clarity: 9 },
    },
  ],
};
