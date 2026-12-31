import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import { ApiError, type Interview } from "../api";
import { Dialog, Button, ButtonLink, ErrorNotice, LoadError, Loading } from "../components/ui";
import { InterviewResults } from "../components/Results";
import { LiveInterview } from "./LiveInterview";
import { NotFound } from "./NotFound";
import { useDeleteInterview, useInterview } from "../queries";

export function InterviewPage() {
  const id = Number(useParams().id);
  const { data: interview, error, refetch } = useInterview(id);
  // Stay on the last question's feedback until the candidate asks for the results.
  const [live, setLive] = useState(false);

  const finish = () => {
    setLive(false);
    window.scrollTo(0, 0); // The results open at the same address, so the router does not do this.
  };

  if (error && !interview) {
    // Not a number, or somebody else's: the server says the same about both.
    if (error instanceof ApiError && ["not_found", "invalid_request"].includes(error.code)) return <NotFound />;
    return <LoadError error={error} retry={refetch} />;
  }
  if (!interview) return <Loading />;
  if (interview.status === "in_progress" || live) {
    return <LiveInterview key={id} interview={interview} onAnswer={() => setLive(true)} onFinish={finish} />;
  }
  return <Finished interview={interview} />;
}

function Finished({ interview }: { interview: Interview }) {
  const [deleting, setDeleting] = useState(false);
  return (
    <>
      <InterviewResults
        interview={interview}
        title={interview.role}
        actions={
          <>
            <Button look="secondary" className="max-sm:hidden" onClick={() => print()}>
              Print or save as PDF
            </Button>
            <ButtonLink to="/interviews/new">New interview</ButtonLink>
          </>
        }
        danger={
          <Button look="danger" onClick={() => setDeleting(true)}>
            Delete interview
          </Button>
        }
      />
      {deleting ? <DeleteDialog interview={interview} onClose={() => setDeleting(false)} /> : null}
    </>
  );
}

export function DeleteDialog({ interview, onClose }: { interview: { id: number; role: string }; onClose: () => void }) {
  const navigate = useNavigate();
  const remove = useDeleteInterview();
  return (
    <Dialog title="Delete this interview?" onClose={onClose}>
      <p>
        This deletes the <span className="wrap-anywhere">“{interview.role}”</span> interview with its answers and
        feedback. You cannot undo it, and it still counts towards today’s limit.
      </p>
      <div className="mt-4 empty:hidden">
        <ErrorNotice error={remove.error} />
      </div>
      <div className="mt-6 flex flex-wrap justify-end gap-3">
        <Button look="secondary" onClick={onClose}>
          Keep it
        </Button>
        <Button
          look="danger"
          busy={remove.isPending}
          onClick={() => remove.mutate(interview.id, { onSuccess: () => navigate("/interviews", { replace: true }) })}
        >
          Delete interview
        </Button>
      </div>
    </Dialog>
  );
}
