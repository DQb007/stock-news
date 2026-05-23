import { apiRequest } from "./client";
import type { CurrentAdminUser } from "./types";

export interface LoginPayload {
  email: string;
  password: string;
}

export interface UpdateProfilePayload {
  email?: string;
  current_password: string;
  new_password?: string;
}

export function getCurrentUser() {
  return apiRequest<CurrentAdminUser>("/admin/api/auth/me");
}

export function login(payload: LoginPayload) {
  return apiRequest<CurrentAdminUser>("/admin/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 15_000
  });
}

export function logout() {
  return apiRequest<{ ok: boolean }>("/admin/api/auth/logout", {
    method: "POST"
  });
}

export function updateProfile(payload: UpdateProfilePayload) {
  return apiRequest<CurrentAdminUser>("/admin/api/auth/profile", {
    method: "PATCH",
    body: JSON.stringify(payload)
  });
}
