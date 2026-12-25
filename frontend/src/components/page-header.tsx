export function PageHeader({ title, description, actions }: {
  title: string; description?: string; actions?: React.ReactNode;
}) {
  return (
    <div className="gw-title mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="font-display text-[1.625rem] font-semibold leading-[1.05] tracking-[-0.03em] text-ube-900 sm:text-4xl">{title}</h1>
        {description && <p className="mt-2 text-lg text-stone-700">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
