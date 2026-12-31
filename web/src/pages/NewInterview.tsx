import { useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, type Difficulty, api } from "../api";
import { PageTitle } from "../components/Layout";
import { Button, ErrorNotice, Field } from "../components/ui";
import { useInterviewChange } from "../queries";

const DIFFICULTIES: { value: Difficulty | ""; name: string; text: string }[] = [
  { value: "", name: "Match my experience", text: "We pick the usual difficulty for your years of experience." },
  { value: "Basic", name: "Basic", text: "Core ideas and definitions." },
  { value: "Medium", name: "Medium", text: "Applying them to everyday work." },
  { value: "Hard", name: "Hard", text: "Trade-offs, design and unusual cases." },
];

export function NewInterview() {
  const navigate = useNavigate();
  const create = useInterviewChange(api.createInterview);
  const [difficulty, setDifficulty] = useState<Difficulty | "">("");
  const errors = create.error instanceof ApiError ? create.error.fields : {};
  return (
    <div className="max-w-2xl">
      <PageTitle title="Start an interview" />
      <form
        className="grid gap-7"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          create.mutate(
            { role: String(form.get("role")), experience: Number(form.get("experience")), difficulty: difficulty || null },
            { onSuccess: (interview) => navigate(`/interviews/${interview.id}`, { replace: true }) },
          );
        }}
      >
        <fieldset disabled={create.isPending} className="grid gap-7">
          <Field
            label="Which role are you preparing for?"
            name="role"
            maxLength={100}
            autoComplete="off"
            placeholder="Backend engineer, data analyst…"
            error={errors.role}
          />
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
            <legend className="mb-2 font-semibold">Difficulty</legend>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {DIFFICULTIES.map(({ value, name, text }) => (
                <label
                  key={name}
                  className="flex cursor-pointer gap-3 rounded-lg bg-surface p-4 ring-1 ring-line ring-inset hover:ring-control has-checked:ring-2 has-checked:ring-plum"
                >
                  <input
                    type="radio"
                    name="difficulty"
                    checked={difficulty === value}
                    onChange={() => setDifficulty(value)}
                    className="mt-1 size-4 shrink-0 accent-plum"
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
        <p className="max-w-prose text-soft">
          You will get five questions. Take as long as you need, and stop whenever you like: your progress is saved. An
          answer is final once you submit it.
        </p>
        <ErrorNotice error={Object.keys(errors).length ? null : create.error} />
        <div className="flex flex-wrap items-center gap-4">
          <Button type="submit" busy={create.isPending}>
            {create.isPending ? "Writing your questions…" : "Start interview"}
          </Button>
          <p role="status" className="text-soft">
            {create.isPending ? "This can take up to a minute." : ""}
          </p>
        </div>
      </form>
    </div>
  );
}
