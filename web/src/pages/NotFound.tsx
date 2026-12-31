import { PageTitle } from "../components/Layout";
import { ButtonLink } from "../components/ui";

export function NotFound() {
  return (
    <>
      <PageTitle title="This page does not exist" />
      <p className="mb-7 max-w-prose">The address may be mistyped, or the interview was deleted.</p>
      <ButtonLink to="/">Go to the front page</ButtonLink>
    </>
  );
}
