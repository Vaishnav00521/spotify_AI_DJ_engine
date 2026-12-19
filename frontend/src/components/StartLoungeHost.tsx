import { useNavigate } from "react-router";

import { useStartLounge } from "../state/startLounge";
import CreateLoungeDialog from "./CreateLoungeDialog";

export function StartLoungeHost() {
  const isOpen = useStartLounge((s) => s.isOpen);
  const seedTrackId = useStartLounge((s) => s.seedTrackId);
  const close = useStartLounge((s) => s.close);
  const navigate = useNavigate();
  return (
    <CreateLoungeDialog
      open={isOpen}
      {...(seedTrackId ? { seedTrackId } : {})}
      onClose={close}
      onCreated={(loungeId) => {
        close();
        navigate(`/lounge/${loungeId}?new=1`);
      }}
    />
  );
}
