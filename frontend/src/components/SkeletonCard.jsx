export default function SkeletonCard() {
  return (
    <div className="glass-panel mesh-card min-h-[290px] rounded-[28px] p-5">
      <div className="mb-4 flex items-center gap-3">
        <div className="shimmer-block h-12 w-12 rounded-2xl" />
        <div className="flex-1 space-y-2">
          <div className="shimmer-block h-4 w-2/3 rounded-full" />
          <div className="shimmer-block h-3 w-1/3 rounded-full" />
        </div>
      </div>
      <div className="space-y-3">
        <div className="shimmer-block h-5 w-4/5 rounded-full" />
        <div className="shimmer-block h-3 w-full rounded-full" />
        <div className="shimmer-block h-3 w-11/12 rounded-full" />
        <div className="shimmer-block h-3 w-3/4 rounded-full" />
      </div>
      <div className="mt-8 flex gap-3">
        <div className="shimmer-block h-10 flex-1 rounded-2xl" />
        <div className="shimmer-block h-10 w-28 rounded-2xl" />
      </div>
    </div>
  );
}
