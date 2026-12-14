import { type SubmitEvent, useState } from "react";
import { postForm, problem } from "./api";
import { words } from "./format";

const CLAIM_TYPES = [
  "trip_delay",
  "trip_cancellation",
  "trip_interruption",
  "baggage",
  "baggage_delay",
  "emergency_medical",
  "passport",
];

const CATEGORIES = [
  "accommodation",
  "meals",
  "transport",
  "rebooking",
  "trip_cost",
  "medical",
  "luggage",
  "clothing",
  "toiletries",
  "electronics",
  "personal_item",
  "document_fees",
  "other",
];

const FIELDS = [
  { name: "policy_id", label: "Policy number", type: "text" },
  { name: "email", label: "Email on the policy", type: "email" },
  { name: "incident_date", label: "Date it happened", type: "date" },
  { name: "incident_location", label: "Where it happened", type: "text" },
  { name: "summary", label: "In one line, what happened", type: "text" },
];

interface ItemRow {
  key: number;
  description: string;
  category: string;
  amount: string;
}

function emptyItem(key: number): ItemRow {
  return { key, description: "", category: "other", amount: "" };
}

function ItemFields({
  items,
  onChange,
}: Readonly<{ items: ItemRow[]; onChange: (items: ItemRow[]) => void }>) {
  const update = (index: number, change: Partial<ItemRow>) => {
    onChange(
      items.map((item, i) => (i === index ? { ...item, ...change } : item)),
    );
  };
  return (
    <fieldset className="items">
      <legend>What you&apos;re claiming</legend>
      {items.map((item, index) => (
        <div className="item-row" key={item.key}>
          <label>
            Item
            <input
              required
              value={item.description}
              onChange={(event) => {
                update(index, { description: event.target.value });
              }}
            />
          </label>
          <label>
            Category
            <select
              value={item.category}
              onChange={(event) => {
                update(index, { category: event.target.value });
              }}
            >
              {CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {words(category)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Amount in US dollars
            <input
              required
              type="number"
              min="0.01"
              step="0.01"
              value={item.amount}
              onChange={(event) => {
                update(index, { amount: event.target.value });
              }}
            />
          </label>
          {items.length > 1 && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                onChange(items.filter((_, i) => i !== index));
              }}
            >
              Remove
            </button>
          )}
        </div>
      ))}
      <button
        type="button"
        className="link-button"
        onClick={() => {
          onChange([
            ...items,
            emptyItem(Math.max(...items.map((i) => i.key)) + 1),
          ]);
        }}
      >
        Add an item
      </button>
    </fieldset>
  );
}

function Filed({ claimId }: Readonly<{ claimId: string }>) {
  return (
    <section className="panel" aria-labelledby="filed-heading">
      <h1 id="filed-heading">Thank you</h1>
      <p>
        Your claim code is <strong className="mono">{claimId}</strong>.
        We&apos;ve emailed it to you. Keep it to check your claim.
      </p>
      <p>
        <a href={`#/my-claim/${claimId}`}>Check your claim</a>
      </p>
    </section>
  );
}

export function FileClaimPage() {
  const [items, setItems] = useState<ItemRow[]>([emptyItem(0)]);
  const [claimId, setClaimId] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [files, setFiles] = useState<File[]>([]);

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    form.set(
      "items",
      JSON.stringify(
        items.map(({ description, category, amount }) => ({
          description,
          category,
          amount: Number(amount),
        })),
      ),
    );
    form.delete("files");
    for (const file of files) form.append("files", file);
    setBusy(true);
    setError(undefined);
    postForm<{ claim_id: string }>("/api/portal/claims", form).then(
      (filed) => {
        setClaimId(filed.claim_id);
      },
      (failure: unknown) => {
        setError(problem(failure));
        setBusy(false);
      },
    );
  };

  if (claimId) return <Filed claimId={claimId} />;
  return (
    <form
      className="panel form"
      aria-labelledby="file-heading"
      onSubmit={submit}
    >
      <h1 id="file-heading">File a claim</h1>
      {FIELDS.map((field) => (
        <label key={field.name}>
          {field.label}
          <input required name={field.name} type={field.type} />
        </label>
      ))}
      <label>
        Type of claim
        <select name="claim_type" defaultValue="trip_delay">
          {CLAIM_TYPES.map((type) => (
            <option key={type} value={type}>
              {words(type)}
            </option>
          ))}
        </select>
      </label>
      <label>
        What happened
        <textarea required name="story" rows={5} />
      </label>
      <ItemFields items={items} onChange={setItems} />
      <label>
        Receipts and documents (PDF, JPG or PNG, up to 5 files of 5 MB each)
        <input
          required
          multiple
          type="file"
          accept=".pdf,.jpg,.jpeg,.png"
          onChange={(event) => {
            setFiles(Array.from(event.target.files ?? []));
          }}
        />
      </label>
      <button type="submit" disabled={busy}>
        Send the claim
      </button>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </form>
  );
}
