"use client";

import { useState } from "react";

/**
 * Avatar with a graceful fallback: if there is no URL or the image fails to
 * load (xmedi/qovia avatars are often hotlink-protected or expired), render the
 * account's first character instead of a broken-image icon.
 */
export function AccountAvatar({
  avatarUrl,
  name,
}: {
  avatarUrl?: string | null;
  name: string;
}) {
  const initial = (name || "").trim().slice(0, 1) || "号";
  const [broken, setBroken] = useState(false);

  if (!avatarUrl || broken) {
    return <span>{initial}</span>;
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={avatarUrl} alt="" onError={() => setBroken(true)} />
  );
}
