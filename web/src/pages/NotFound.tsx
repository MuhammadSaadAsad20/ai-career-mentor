import { RoomWindow, useDocumentTitle } from "../components/Layout";
import { ButtonLink } from "../components/ui";
import { Room } from "../room/Room";

const DARK = [null, null, null, null, null];

export function NotFound() {
  useDocumentTitle("This page does not exist");
  return (
    <div className="wrap py-6">
      <RoomWindow className="flex min-h-[70svh] items-end p-6 sm:p-10">
        <Room scores={DARK} />
        <div className="relative grid justify-items-start gap-5">
          <h1 className="wide max-w-[14ch] text-4xl sm:text-6xl">This page does not exist</h1>
          <p className="max-w-prose text-soft">The address may be mistyped, or the interview was deleted.</p>
          <ButtonLink to="/">Go to the front page</ButtonLink>
        </div>
      </RoomWindow>
    </div>
  );
}
