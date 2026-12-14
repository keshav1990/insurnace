import { useCallback, useState } from "react";

const KEY = "undercover.handler";

/** The handler using the dashboard, remembered in the browser until sign-in comes. */
export function useHandlerId(): [string, (handlerId: string) => void] {
  const [handlerId, setHandlerId] = useState(
    () => localStorage.getItem(KEY) ?? "",
  );
  const choose = useCallback((next: string) => {
    localStorage.setItem(KEY, next);
    setHandlerId(next);
  }, []);
  return [handlerId, choose];
}
