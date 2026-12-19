import { createLounge, fetchLounge } from "../api/endpoints";

export async function runItBack(loungeId: string): Promise<string> {
  const before = await fetchLounge(loungeId);
  const created = await createLounge({
    seedTrackId: before.seedTrackId,
    vibeProfile: before.vibeProfile,
    maxParticipants: before.maxParticipants,
    bpmTolerancePct: before.bpmTolerancePct,
    soundclashEnabled: before.soundclashEnabled,
    aiVerbosity: before.aiVerbosity,
    segueApprovalRequired: before.segueApprovalRequired,
  });
  return created.loungeId;
}
