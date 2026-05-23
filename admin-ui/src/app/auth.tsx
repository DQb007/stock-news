import { createContext, useContext } from "react";
import type { CurrentAdminUser, Permission } from "../api/types";

export interface AuthContextValue {
  user: CurrentAdminUser;
  hasPermission: (permission: Permission) => boolean;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used under AuthContext.Provider");
  }
  return value;
}
