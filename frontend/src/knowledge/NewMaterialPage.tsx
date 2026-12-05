import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { useTicket } from "../tickets/queries";

import { MaterialForm } from "./MaterialForm";
import { useCreateMaterial } from "./queries";

export function NewMaterialPage() {
  const navigate = useNavigate();
  const create = useCreateMaterial();
  // From a ticket's Research: created for that ticket, and deleted with it.
  const [params] = useSearchParams();
  const ticketId = params.get("ticket");
  const ticket = useTicket(ticketId ?? undefined);

  return (
    <div className="page material-page">
      {ticketId ? (
        <Link to={`/tickets/${ticketId}`}>← {ticket.data?.title ?? "Ticket"}</Link>
      ) : (
        <Link to="/knowledge">← Materials</Link>
      )}
      {ticketId ? (
        <p className="muted" role="note">
          For “{ticket.data?.title ?? "this ticket"}”: linked to it, and deleted with it unless you
          use it elsewhere.
        </p>
      ) : null}
      <MaterialForm
        heading="New material"
        isPending={create.isPending}
        error={create.error}
        onSubmit={(input) =>
          create.mutate(
            { ...input, ticket_ids: ticketId ? [ticketId] : [] },
            {
              onSuccess: (m) => navigate(ticketId ? `/tickets/${ticketId}` : `/knowledge/${m.id}`),
            },
          )
        }
        onCancel={() => navigate(ticketId ? `/tickets/${ticketId}` : "/knowledge")}
      />
    </div>
  );
}
