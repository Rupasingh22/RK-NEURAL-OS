import { apiRequest } from "./apiClient";
import type { UserPreferences, UserProfile } from "../types/platform";

export interface UpdateUserProfilePayload {
  full_name?: string;
  organization?: string | null;
  preferences?: Partial<Omit<UserPreferences, "workspace_name">>;
}

export async function updateUserProfile(
  payload: UpdateUserProfilePayload
): Promise<UserProfile> {
  return apiRequest<UserProfile>("/users/me", {
    method: "PATCH",
    body: payload,
  });
}

export async function deleteUserAccount(): Promise<void> {
  return apiRequest<void>("/users/me", { method: "DELETE" });
}
