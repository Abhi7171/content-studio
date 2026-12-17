import type { Issue } from "@/lib/format";
export default function QaList({ title, issues }: { title: string; issues: Issue[] }) {
  return (
    <div>
      <div className="label">{title}</div>
      {issues.length === 0 ? <p className="text-sm text-emerald-700">All checks passed</p> : (
        <ul className="space-y-1 text-sm">
          {issues.map((i, n) => (
            <li key={n} className={i.level === "error" ? "text-red-700" : "text-amber-700"}>
              {i.level === "error" ? "✕" : "!"} {i.scene ? `[${i.scene}] ` : ""}{i.message}
            </li>))}
        </ul>)}
    </div>
  );
}
