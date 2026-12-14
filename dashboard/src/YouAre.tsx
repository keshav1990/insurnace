import type { Handler } from "./types";
import { useApi } from "./useApi";

export function YouAre({
  handlerId,
  onChoose,
}: Readonly<{ handlerId: string; onChoose: (handlerId: string) => void }>) {
  const { data: handlers } = useApi<Handler[]>("/api/handlers", false);
  return (
    <label className="picker">
      You are
      <select
        value={handlerId}
        onChange={(event) => {
          onChoose(event.target.value);
        }}
      >
        <option value="">Choose your name</option>
        {handlers?.map((h) => (
          <option key={h.handler_id} value={h.handler_id}>
            {h.name}
          </option>
        ))}
      </select>
    </label>
  );
}
