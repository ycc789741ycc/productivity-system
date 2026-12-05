import { Link, useNavigate } from "react-router-dom";

import { MaterialForm } from "./MaterialForm";
import { useCreateMaterial } from "./queries";

export function NewMaterialPage() {
  const navigate = useNavigate();
  const create = useCreateMaterial();

  return (
    <div className="page material-page">
      <Link to="/knowledge">← Materials</Link>
      <MaterialForm
        heading="New material"
        isPending={create.isPending}
        error={create.error}
        onSubmit={(input) =>
          create.mutate(input, { onSuccess: (m) => navigate(`/knowledge/${m.id}`) })
        }
        onCancel={() => navigate("/knowledge")}
      />
    </div>
  );
}
