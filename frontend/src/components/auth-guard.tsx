"use client";

import { useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api, tokens } from "@/lib/api";
import type { Role, User } from "@/lib/types";

const UserContext = createContext<User | null>(null);

export function useUser(): User {
  const user = useContext(UserContext);
  if (!user) throw new Error("useUser must be used inside <AuthGuard>");
  return user;
}

/** Shows `children` only to a signed-in user with one of `roles`. Anyone signed out goes to `signIn`, which is
 *  told (as `?next=`) which page they were opening, so it can bring them back there. */
export function AuthGuard({ roles, signIn = "/login", children }: { roles: Role[]; signIn?: string; children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const roleKey = roles.join(",");

  useEffect(() => {
    const allowed = roleKey.split(",");
    const toSignIn = () => {
      const here = window.location.pathname;
      router.replace(signIn === "/login" ? signIn : `${signIn}?next=${encodeURIComponent(here)}`);
    };
    if (!tokens.access) {
      toSignIn();
      return;
    }
    api<User>("/auth/me")
      .then((me) => {
        if (!allowed.includes(me.role)) {
          router.replace(me.role === "customer" ? "/portal" : "/admin");
          return;
        }
        setUser(me);
      })
      .catch(() => {
        tokens.clear();
        toSignIn();
      });
  }, [router, roleKey, signIn]);

  if (!user) {
    return (
      <div className="grid min-h-dvh place-items-center text-sm text-stone-500">
        <span className="size-5 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" aria-label="Loading" />
      </div>
    );
  }
  return <UserContext.Provider value={user}>{children}</UserContext.Provider>;
}
