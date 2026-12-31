import { InterviewResults } from "../components/Results";
import { ButtonLink } from "../components/ui";
import { SAMPLE } from "../sample";

export function Sample() {
  return (
    <InterviewResults
      interview={SAMPLE}
      title="Sample interview"
      notice="We wrote this example by hand to show what a finished interview looks like. Its answers, scores and feedback did not come from the AI."
      actions={<ButtonLink to="/interviews/new">Start your own</ButtonLink>}
    />
  );
}
