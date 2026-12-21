export function ModuleStatusPage({
  title,
  stage,
  description
}: {
  title: string;
  stage: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-forge-border bg-forge-card p-6">
      <span className="inline-block rounded-full border border-blue-500/40 bg-blue-500/10 px-3 py-0.5 text-xs font-semibold text-blue-300">
        {stage}
      </span>
      <h1 className="mt-3 text-2xl font-bold text-white">{title}</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-400">{description}</p>
    </div>
  );
}
