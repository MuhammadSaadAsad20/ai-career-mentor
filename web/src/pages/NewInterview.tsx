import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, type Difficulty, api } from "../api";
import { PageTitle, RoomWindow } from "../components/Layout";
import { Button, ErrorNotice, Field } from "../components/ui";
import { useInterviewChange, useProgress } from "../queries";
import { Room } from "../room/Room";

const ROLES = ["Backend engineer", "Frontend engineer", "Data analyst", "DevOps engineer", "QA engineer"];
const DARK = [null, null, null, null, null];
const DIFFICULTIES: { value: Difficulty | ""; name: string; text: string }[] = [
  { value: "", name: "Match my experience", text: "We pick the usual difficulty for your years of experience." },
  { value: "Basic", name: "Basic", text: "Core ideas and definitions." },
  { value: "Medium", name: "Medium", text: "Applying them to everyday work." },
  { value: "Hard", name: "Hard", text: "Trade-offs, design and unusual cases." },
];

/** Counts 0 to 4 again and again, to pass a light from ring to ring. */
function useTurn(running: boolean): number | null {
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setTurn((value) => (value + 1) % 5), 1100);
    return () => clearInterval(timer);
  }, [running]);
  return running ? turn : null;
}

export function NewInterview() {
  const navigate = useNavigate();
  const create = useInterviewChange(api.createInterview);
  const { data: progress } = useProgress();
  const [difficulty, setDifficulty] = useState<Difficulty | "">("");
  const form = useRef<HTMLFormElement>(null);
  const turn = useTurn(create.isPending);
  const errors = create.error instanceof ApiError ? create.error.fields : {};
  return (
    <div className="wrap grid gap-x-16 pb-16 lg:grid-cols-[3fr_2fr]">
      <div>
        <PageTitle title="Start an interview" />
        <form
          ref={form}
          className="grid gap-8"
          onSubmit={(event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            create.mutate(
              { role: String(values.get("role")), experience: Number(values.get("experience")), difficulty: difficulty || null },
              { onSuccess: (interview) => navigate(`/interviews/${interview.id}`, { replace: true }) },
            );
          }}
        >
          <fieldset disabled={create.isPending} className="grid gap-8">
            <div>
              <Field
                label="Which role are you preparing for?"
                name="role"
                maxLength={100}
                autoComplete="off"
                placeholder="Backend engineer, data analyst…"
                error={errors.role}
              />
              <ul aria-label="Examples of roles" className="mt-3 flex flex-wrap gap-2">
                {ROLES.map((name) => (
                  <li key={name}>
                    <button
                      type="button"
                      className="min-h-9 rounded-full px-3.5 text-sm font-medium ring-1 ring-line ring-inset transition-colors duration-200 hover:bg-ink/8 hover:ring-control"
                      onClick={() => {
                        const input = form.current!.elements.namedItem("role") as HTMLInputElement;
                        input.value = name;
                        input.focus();
                      }}
                    >
                      {name}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
            <div className="max-w-56">
              <Field
                label="Years of experience"
                name="experience"
                type="number"
                inputMode="numeric"
                min={0}
                max={50}
                step={1}
                autoComplete="off"
                hint="Enter 0 if you are starting out."
                error={errors.experience}
              />
            </div>
            <fieldset>
              <legend className="mb-2.5 font-semibold">Difficulty</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {DIFFICULTIES.map(({ value, name, text }) => (
                  <label
                    key={name}
                    className="flex cursor-pointer gap-3 rounded-panel bg-surface p-4 ring-1 ring-line ring-inset transition-shadow duration-200 hover:ring-control has-checked:ring-2 has-checked:ring-ink"
                  >
                    <input
                      type="radio"
                      name="difficulty"
                      checked={difficulty === value}
                      onChange={() => setDifficulty(value)}
                      className="mt-1 size-4 shrink-0 accent-action"
                    />
                    <span>
                      <span className="block font-semibold">{name}</span>
                      <span className="text-sm text-soft">{text}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          </fieldset>
          <ErrorNotice error={Object.keys(errors).length ? null : create.error} />
          <div className="flex flex-wrap items-center gap-4">
            <Button type="submit" busy={create.isPending}>
              {create.isPending ? "Writing your questions…" : "Start interview"}
            </Button>
            <p role="status" className="text-soft">
              {create.isPending ? "This can take up to a minute." : progress ? leftToday(progress.interviews_left_today) : ""}
            </p>
          </div>
        </form>
      </div>
      <RoomWindow className="mt-10 flex min-h-96 items-end p-6 lg:sticky lg:top-6 lg:h-[calc(100dvh-8rem)] lg:p-8">
        <Room view="seat" scores={DARK} waiting={turn} />
        <div className="shade-ends absolute inset-0" />
        <div className="relative max-w-sm">
          <h2 className="wide text-2xl">Five questions, five rings of light</h2>
          <p className="mt-3 text-soft">
            Each answer turns on its ring, and a better score makes it brighter. Take as long as you need, and stop
            whenever you like: your progress is saved. An answer is final once you submit it.
          </p>
        </div>
      </RoomWindow>
    </div>
  );
}

export function leftToday(count: number): string {
  if (count === 0) return "You can start your next interview tomorrow.";
  return `You can start ${count} more ${count === 1 ? "interview" : "interviews"} today.`;
}
