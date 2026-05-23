import { apiRequest } from "./client";
import type { DashboardSummary } from "./types";

export function getDashboardSummary() {
  return apiRequest<DashboardSummary>("/admin/api/dashboard/summary");
}
