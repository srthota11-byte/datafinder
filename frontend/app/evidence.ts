import type { DatasetDetail, ProfileStatus } from "./catalog";

export const licenseState: Record<DatasetDetail["file_license_status"], string> = {
  declared: "Mapped source declaration",
  unmapped: "Unmapped declaration",
  unknown: "No declaration",
  unresolved: "Unresolved evidence",
  non_comparable: "Non-comparable declarations",
  confirmed_contradiction: "Confirmed contradiction",
};

export const scopeName = { full: "Full file", prefix: "Prefix sample" } as const;

export const scopeStatus: Record<ProfileStatus, string> = {
  completed: "Profile recorded",
  missing: "No profile",
  file_unavailable: "Selected file unavailable",
  stale: "Stale profile",
  failed: "Profile failed",
  interrupted: "Profile interrupted",
  running: "Profile in progress",
};

export const observedCount = new Intl.NumberFormat("en-US");
